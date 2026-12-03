"""Core Android access: activity, PackageManager, permissions, directories."""
import os
import shutil

ON_ANDROID = "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ

if ON_ANDROID:
    from jnius import autoclass, cast  # noqa: F401
else:  # pragma: no cover - desktop fallback
    autoclass = cast = None


class BridgeUnavailable(RuntimeError):
    """Raised when an Android only feature is used on a desktop machine."""


def java(name):
    if not ON_ANDROID:
        raise BridgeUnavailable("This feature is only available on an Android device.")
    return autoclass(name)


def activity():
    return java("org.kivy.android.PythonActivity").mActivity


def package_manager():
    return activity().getPackageManager()


def sdk_int():
    if not ON_ANDROID:
        return 0
    return java("android.os.Build$VERSION").SDK_INT


def own_package():
    return activity().getPackageName() if ON_ANDROID else "com.digibound.desktop"


def files_dir():
    return activity().getFilesDir().getAbsolutePath()


def external_files_dir():
    if not ON_ANDROID:
        path = os.path.join(os.path.expanduser("~"), ".digibound", "external")
        os.makedirs(path, exist_ok=True)
        return path
    folder = activity().getExternalFilesDir(None)
    return folder.getAbsolutePath() if folder is not None else files_dir()


def shared_storage_root():
    if not ON_ANDROID:
        return os.path.join(os.path.expanduser("~"), "storage")
    return java("android.os.Environment").getExternalStorageDirectory().getAbsolutePath()


def free_storage():
    base = files_dir() if ON_ANDROID else os.path.expanduser("~")
    return shutil.disk_usage(base).free


def request_storage_permissions():
    """Legacy storage permissions (only meaningful up to Android 12)."""
    if not ON_ANDROID or sdk_int() > 32:
        return
    from android.permissions import request_permissions, Permission
    request_permissions([Permission.READ_EXTERNAL_STORAGE, Permission.WRITE_EXTERNAL_STORAGE])


def has_all_files_access():
    if not ON_ANDROID or sdk_int() < 30:
        return True
    return bool(java("android.os.Environment").isExternalStorageManager())


def can_install_packages():
    if not ON_ANDROID:
        return False
    return bool(package_manager().canRequestPackageInstalls())
