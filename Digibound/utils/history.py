"""Local operation history."""
import os

from .helpers import timestamp
from .paths import app_data_dir
from .storage import JsonStore


def _store():
    return JsonStore(os.path.join(app_data_dir(), "history.json"), [])


def add(app, operation, result, location="", error=""):
    items = _store().load()
    items.insert(0, {"app": app, "operation": operation, "time": timestamp(),
                     "result": result, "location": location, "error": error})
    _store().save(items[:500])


def all_entries():
    return _store().load()


def clear():
    _store().save([])
