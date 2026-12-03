"""Locations used by Digibound for its private working files."""
import os

_override = None


def set_data_dir(path):
    global _override
    _override = path


def app_data_dir():
    if _override:
        base = _override
    else:
        from androidbridge import core
        base = core.files_dir() if core.ON_ANDROID else os.path.join(os.path.expanduser("~"), ".digibound")
    os.makedirs(base, exist_ok=True)
    return base


def subdir(name):
    path = os.path.join(app_data_dir(), name)
    os.makedirs(path, exist_ok=True)
    return path
