"""Installed application scanner built on Android PackageManager."""
import os
from dataclasses import dataclass, field

from androidbridge import core
from utils import noprogress, subdir


@dataclass
class AppInfo:
    package: str
    label: str
    version_name: str
    version_code: int
    apk_paths: list = field(default_factory=list)
    is_system: bool = False
    size: int = 0
    first_install: int = 0
    last_update: int = 0

    @property
    def is_split(self):
        return len(self.apk_paths) > 1


def scan_installed(progress=noprogress, cancel=None):
    """Return every visible installed package as a list of AppInfo sorted by label."""
    progress(None, "Scanning installed applications...")
    pm = core.package_manager()
    AppFlags = core.java("android.content.pm.ApplicationInfo")
    packages = pm.getInstalledPackages(0)
    total = packages.size()
    apps = []
    for index in range(total):
        if cancel:
            cancel.check()
        info = core.cast("android.content.pm.PackageInfo", packages.get(index))
        app = info.applicationInfo
        if app is None or not app.sourceDir:
            continue
        paths = [app.sourceDir]
        splits = app.splitSourceDirs
        if splits:
            paths.extend(str(p) for p in splits)
        size = 0
        for path in paths:
            try:
                size += os.path.getsize(path)
            except OSError:
                pass
        flags = app.flags
        apps.append(AppInfo(
            package=str(info.packageName),
            label=str(pm.getApplicationLabel(app)),
            version_name=str(info.versionName or "Unknown"),
            version_code=int(info.getLongVersionCode()),
            apk_paths=paths,
            is_system=bool(flags & AppFlags.FLAG_SYSTEM) and not bool(flags & AppFlags.FLAG_UPDATED_SYSTEM_APP),
            size=size,
            first_install=int(info.firstInstallTime),
            last_update=int(info.lastUpdateTime),
        ))
        if index % 25 == 0:
            progress(index / max(total, 1), f"Scanning installed applications... {index}/{total}")
    apps.sort(key=lambda a: a.label.lower())
    progress(1.0, f"{len(apps)} applications detected.")
    return apps


def find_app(package):
    """Look up one installed package (used for clones and compatibility checks)."""
    for app in scan_installed():
        if app.package == package:
            return app
    return None


def icon_path(package):
    """Return a cached PNG of the application icon, creating it on first use. Returns '' on failure."""
    target = os.path.join(subdir("icons"), package + ".png")
    if os.path.exists(target):
        return target
    try:
        pm = core.package_manager()
        drawable = pm.getApplicationIcon(package)
        Bitmap = core.java("android.graphics.Bitmap")
        Config = core.java("android.graphics.Bitmap$Config")
        Canvas = core.java("android.graphics.Canvas")
        Format = core.java("android.graphics.Bitmap$CompressFormat")
        FileOutputStream = core.java("java.io.FileOutputStream")
        bitmap = Bitmap.createBitmap(96, 96, Config.ARGB_8888)
        drawable.setBounds(0, 0, 96, 96)
        drawable.draw(Canvas(bitmap))
        stream = FileOutputStream(target)
        bitmap.compress(Format.PNG, 100, stream)
        stream.close()
        return target
    except Exception:
        return ""
