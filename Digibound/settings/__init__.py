"""Persistent user settings for Digibound."""
import os

from utils import JsonStore, app_data_dir

EXPORT_MODES = ("App Folder", "Downloads", "Documents", "Custom Path")
DEFAULTS = {"export_mode": "App Folder", "custom_path": "", "recent": [], "sort_ascending": True}


def _store():
    return JsonStore(os.path.join(app_data_dir(), "settings.json"), DEFAULTS)


def get(key):
    data = _store().load()
    return data.get(key, DEFAULTS.get(key))


def put(key, value):
    data = _store().load()
    data[key] = value
    _store().save(data)


def add_recent(package):
    recent = [p for p in get("recent") if p != package]
    recent.insert(0, package)
    put("recent", recent[:12])


def export_directory():
    """Return (path, note). Falls back to the app folder when the chosen folder is not writable."""
    from androidbridge import core
    mode = get("export_mode")
    app_folder = os.path.join(core.external_files_dir(), "Exports")
    shared = core.shared_storage_root()
    choices = {"App Folder": app_folder,
               "Downloads": os.path.join(shared, "Download", "Digibound"),
               "Documents": os.path.join(shared, "Documents", "Digibound"),
               "Custom Path": get("custom_path") or app_folder}
    target = choices.get(mode, app_folder)
    try:
        os.makedirs(target, exist_ok=True)
        probe = os.path.join(target, ".digibound-probe")
        with open(probe, "w") as handle:
            handle.write("ok")
        os.remove(probe)
        return target, ""
    except OSError:
        os.makedirs(app_folder, exist_ok=True)
        return app_folder, (f"The folder '{target}' is not writable (grant All Files Access in Settings). "
                            "The app folder was used instead.")
