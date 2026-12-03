"""APK inspection, import, integrity checks and installation."""
import hashlib
import os
import shutil
import zipfile
from dataclasses import dataclass, field

from androidbridge import core, installer
from splitmanager import BUNDLE_EXTENSIONS, classify, extract_bundle
from utils import app_data_dir, noprogress, subdir, human_size


@dataclass
class ApkReport:
    path: str
    package: str = ""
    label: str = ""
    version_name: str = ""
    version_code: int = 0
    permissions: list = field(default_factory=list)
    cert_sha256: str = ""
    integrity_ok: bool = False
    integrity_message: str = ""
    size: int = 0
    split_summary: str = "Single APK"

    def describe(self):
        perms = "\n".join("  " + p for p in self.permissions[:40]) or "  None declared"
        extra = f"\n  ... and {len(self.permissions) - 40} more" if len(self.permissions) > 40 else ""
        return (f"Application: {self.label}\nPackage: {self.package}\n"
                f"Version: {self.version_name} ({self.version_code})\nSize: {human_size(self.size)}\n"
                f"Layout: {self.split_summary}\nSigning Certificate (SHA-256):\n  {self.cert_sha256 or 'Unavailable'}\n"
                f"Integrity: {self.integrity_message}\nDeclared Permissions:\n{perms}{extra}")


def check_integrity(path):
    """Verify the zip structure and the presence of the manifest. Returns (ok, message)."""
    try:
        with zipfile.ZipFile(path) as archive:
            bad = archive.testzip()
            if bad:
                return False, f"Corrupted entry: {bad}"
            names = set(archive.namelist())
            if "AndroidManifest.xml" not in names:
                return False, "AndroidManifest.xml is missing."
            return True, "Archive structure is intact (signature blocks are verified by Android at install time)."
    except zipfile.BadZipFile:
        return False, "The file is not a valid APK archive."
    except OSError as exc:
        return False, str(exc)


def _cert_sha256(info):
    try:
        signing = info.signingInfo
        signers = signing.getApkContentsSigners() if signing is not None else None
        if signers:
            raw = bytes(b & 0xFF for b in signers[0].toByteArray())
            return hashlib.sha256(raw).hexdigest()
    except Exception:
        pass
    return ""


def inspect_apk(path):
    """Read package details from an APK file using PackageManager.getPackageArchiveInfo."""
    PackageManager = core.java("android.content.pm.PackageManager")
    pm = core.package_manager()
    flags = PackageManager.GET_PERMISSIONS | PackageManager.GET_SIGNING_CERTIFICATES
    info = pm.getPackageArchiveInfo(path, flags)
    report = ApkReport(path=path, size=os.path.getsize(path))
    report.integrity_ok, report.integrity_message = check_integrity(path)
    if info is None:
        report.integrity_ok = False
        report.integrity_message += " Android could not parse the package."
        return report
    app = info.applicationInfo
    if app is not None:
        app.sourceDir = path
        app.publicSourceDir = path
        report.label = str(pm.getApplicationLabel(app))
    report.package = str(info.packageName)
    report.version_name = str(info.versionName or "Unknown")
    report.version_code = int(info.getLongVersionCode())
    report.permissions = sorted(str(p) for p in (info.requestedPermissions or []))
    report.cert_sha256 = _cert_sha256(info)
    return report


def inspect_files(paths):
    """Inspect the base APK of a set of files and describe the split layout."""
    split_set = classify(paths)
    report = inspect_apk(split_set.base)
    report.split_summary = split_set.summary()
    report.size = sum(os.path.getsize(p) for p in split_set.all_paths)
    return report


def installed_certificate(package):
    PackageManager = core.java("android.content.pm.PackageManager")
    try:
        info = core.package_manager().getPackageInfo(package, PackageManager.GET_SIGNING_CERTIFICATES)
    except Exception:
        return None, None
    return _cert_sha256(info), int(info.getLongVersionCode())


def import_paths(picked, progress=noprogress, cancel=None):
    """Organise picked files into imports/<name>/ folders. Bundles are extracted. Returns the folders."""
    root = subdir("imports")
    folders = []
    loose = [p for p in picked if p.lower().endswith(".apk")]
    for path in picked:
        if path.lower().endswith(BUNDLE_EXTENSIONS):
            name = os.path.splitext(os.path.basename(path))[0]
            folder = os.path.join(root, name)
            shutil.rmtree(folder, ignore_errors=True)
            extract_bundle(path, folder, progress, cancel)
            if os.path.abspath(path).startswith(app_data_dir()):
                os.remove(path)
            folders.append(folder)
    if loose:
        name = os.path.splitext(os.path.basename(loose[0]))[0]
        folder = os.path.join(root, name)
        os.makedirs(folder, exist_ok=True)
        for path in loose:
            target = os.path.join(folder, os.path.basename(path))
            if os.path.abspath(path) != os.path.abspath(target):
                shutil.move(path, target)
        folders.append(folder)
    return folders


def list_imports():
    root = subdir("imports")
    entries = []
    for name in sorted(os.listdir(root)):
        folder = os.path.join(root, name)
        apks = sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".apk")) \
            if os.path.isdir(folder) else []
        if apks:
            entries.append((name, folder, apks))
    return entries


def remove_import(folder):
    shutil.rmtree(folder, ignore_errors=True)


def install_files(paths, listener=None, progress=noprogress):
    """Install a single APK or split set through the PackageInstaller session API."""
    installer.install(paths, listener, lambda f, m: progress(f, m))
