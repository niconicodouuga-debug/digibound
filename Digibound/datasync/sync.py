"""Compatibility analysis and safe synchronization of existing application data."""
from dataclasses import dataclass

from apkmanager import installed_certificate, install_files
from androidbridge import root
from appscanner.scanner import find_app
from utils import noprogress
from . import rootdata


@dataclass
class Verdict:
    code: str
    title: str
    detail: str
    compatible: bool


def analyze(report):
    """Decide whether an imported package can update the installed app while keeping its data."""
    if not report.integrity_ok:
        return Verdict("corrupt", "Package Is Not Valid", report.integrity_message, False)
    cert, installed_code = installed_certificate(report.package)
    if installed_code is None:
        return Verdict("missing", "Application Is Not Installed",
                       f"{report.package} is not installed, so there is no existing data to preserve. "
                       "You can install it from the APK Manager.", False)
    if cert and report.cert_sha256 and cert != report.cert_sha256:
        return Verdict("certificate", "Signing Certificate Conflict",
                       "The new package is signed with a different certificate than the installed app. "
                       "Android refuses such an update; installing it would require uninstalling the app and "
                       "erasing its data. Digibound will not do that automatically.", False)
    if report.version_code < installed_code:
        return Verdict("downgrade", "Older Version Detected",
                       f"The installed version code is {installed_code} and the package has {report.version_code}. "
                       "Android does not allow downgrades without erasing data.", False)
    return Verdict("compatible", "Compatible Update",
                   "Same package identity and signing certificate. Android's normal update keeps the app data. "
                   f"Version code {installed_code} will become {report.version_code}.", True)


def synchronize_current_data(report, paths, listener=None, progress=noprogress, cancel=None):
    """Back up the installed app, then hand the update to Android's installer."""
    from backupmanager import create_apk_backup, create_data_backup
    verdict = analyze(report)
    if not verdict.compatible:
        raise RuntimeError(f"{verdict.title}: {verdict.detail}")
    app = find_app(report.package)
    if app is None:
        raise RuntimeError("The installed application could not be found.")
    progress(0.05, "Creating data backup...")
    notes = []
    create_apk_backup(app, progress=lambda f, m: progress(0.05 + 0.4 * f, m), cancel=cancel)
    notes.append("The installed APK files were backed up.")
    if root.available():
        try:
            create_data_backup(app.package, app.label, progress=lambda f, m: progress(0.45 + 0.3 * f, m))
            notes.append("A private data backup was created with root access.")
        except Exception as exc:
            notes.append(f"Private data backup skipped: {exc}")
    else:
        notes.append("Private data cannot be backed up without root; Android's update keeps it in place.")
    progress(0.8, "Sending the update to the Android installer...")
    install_files(paths, listener, progress)
    return "\n".join(notes)
