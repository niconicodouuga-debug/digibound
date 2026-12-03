"""Registry of clones created by Digibound."""
import os
import shutil

from utils import JsonStore, app_data_dir, dir_size, timestamp


def _store():
    return JsonStore(os.path.join(app_data_dir(), "clones.json"), [])


def list_clones():
    return _store().load()


def get(package):
    return next((c for c in list_clones() if c["package"] == package), None)


def add(record):
    items = [c for c in list_clones() if c["package"] != record["package"]]
    items.append(record)
    _store().save(items)


def update(package, **changes):
    items = list_clones()
    for item in items:
        if item["package"] == package:
            item.update(changes)
    _store().save(items)


def remove(package, delete_files=True):
    items = list_clones()
    for item in items:
        if item["package"] == package and delete_files:
            shutil.rmtree(item.get("apk_dir", ""), ignore_errors=True)
    _store().save([c for c in items if c["package"] != package])


def storage_used(record):
    return dir_size(record.get("apk_dir", "")) if record.get("apk_dir") else 0


def new_record(app, package, name, apk_dir):
    return {"package": package, "original_package": app.package, "original_label": app.label,
            "name": name, "version_name": app.version_name, "version_code": app.version_code,
            "created": timestamp(), "apk_dir": apk_dir, "icon": ""}
