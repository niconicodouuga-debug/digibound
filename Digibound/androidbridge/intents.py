"""Android intents: sharing, folders, settings pages, launching, uninstalling and shortcuts."""
import os

from . import core


def _intent():
    return core.java("android.content.Intent")


def _uri(text):
    return core.java("android.net.Uri").parse(text)


def start(intent):
    core.activity().startActivity(intent)


def file_uri(path):
    FileProvider = core.java("androidx.core.content.FileProvider")
    File = core.java("java.io.File")
    return FileProvider.getUriForFile(core.activity(), core.own_package() + ".fileprovider", File(path))


def share_files(paths, mime="application/octet-stream", title="Share Package"):
    """Share files through the Android share sheet using the app FileProvider."""
    Intent = _intent()
    ArrayList = core.java("java.util.ArrayList")
    if len(paths) == 1:
        intent = Intent(Intent.ACTION_SEND)
        intent.setType(mime)
        intent.putExtra(Intent.EXTRA_STREAM, core.cast("android.os.Parcelable", file_uri(paths[0])))
    else:
        intent = Intent(Intent.ACTION_SEND_MULTIPLE)
        intent.setType("*/*")
        uris = ArrayList()
        for path in paths:
            uris.add(file_uri(path))
        intent.putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris)
    intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    start(Intent.createChooser(intent, title))


def open_folder(path):
    """Open a folder on primary shared storage in the system file browser. Returns False when impossible."""
    root = core.shared_storage_root().rstrip("/")
    if not path.startswith(root + "/"):
        return False
    relative = path[len(root) + 1:]
    Intent = _intent()
    intent = Intent(Intent.ACTION_VIEW)
    doc = "content://com.android.externalstorage.documents/document/primary%3A" + relative.replace("/", "%2F")
    intent.setDataAndType(_uri(doc), "vnd.android.document/directory")
    intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    try:
        start(intent)
        return True
    except Exception:
        return False


def launch_package(package):
    intent = core.package_manager().getLaunchIntentForPackage(package)
    if intent is None:
        return False
    intent.addFlags(_intent().FLAG_ACTIVITY_NEW_TASK)
    start(intent)
    return True


def uninstall_package(package):
    Intent = _intent()
    intent = Intent(Intent.ACTION_DELETE)
    intent.setData(_uri("package:" + package))
    start(intent)


def is_installed(package):
    try:
        core.package_manager().getPackageInfo(package, 0)
        return True
    except Exception:
        return False


def open_all_files_settings():
    Settings = core.java("android.provider.Settings")
    Intent = _intent()
    intent = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION)
    intent.setData(_uri("package:" + core.own_package()))
    start(intent)


def open_install_settings():
    Settings = core.java("android.provider.Settings")
    Intent = _intent()
    intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES)
    intent.setData(_uri("package:" + core.own_package()))
    start(intent)


def pin_shortcut(package, label, icon_png=None):
    """Request a launcher shortcut with a custom label and icon for an installed package."""
    ShortcutInfo = core.java("android.content.pm.ShortcutInfo$Builder")
    launch = core.package_manager().getLaunchIntentForPackage(package)
    if launch is None:
        return False
    manager = core.activity().getSystemService(core.java("android.content.Context").SHORTCUT_SERVICE)
    manager = core.cast("android.content.pm.ShortcutManager", manager)
    if not manager.isRequestPinShortcutSupported():
        return False
    builder = ShortcutInfo(core.activity(), "digibound-" + package)
    builder.setShortLabel(label)
    builder.setIntent(launch)
    Icon = core.java("android.graphics.drawable.Icon")
    if icon_png and os.path.exists(icon_png):
        bitmap = core.java("android.graphics.BitmapFactory").decodeFile(icon_png)
        builder.setIcon(Icon.createWithBitmap(bitmap))
    return bool(manager.requestPinShortcut(builder.build(), None))
