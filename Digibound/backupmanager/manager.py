"""Backup library. Two honest kinds exist: APK backups (always possible) and data backups (root only)."""
import os
import shutil
import tempfile
import uuid

import settings
from apkmanager import install_files
from datasync import rootdata
from splitmanager import bundle_apks, classify, extract_bundle
from utils import JsonStore, app_data_dir, noprogress, safe_filename, subdir, timestamp, unique_path

KIND_APK = "APK Backup"
KIND_DATA = "Data Backup"


def _store():
    return JsonStore(os.path.join(app_data_dir(), "backups.json"), [])


def list_backups():
    return [b for b in _store().load() if os.path.exists(b["path"])]


def _add(entry):
    items = _store().load()
    items.insert(0, entry)
    _store().save(items)
    return entry


def create_apk_backup(app, source="Original", progress=noprogress, cancel=None):
    name = f"{safe_filename(app.label, app.package)} {app.version_name} {timestamp().replace(':', '.')}.apks"
    path = unique_path(os.path.join(subdir("backups"), name))
    meta = {"package": app.package, "versionName": app.version_name, "versionCode": app.version_code}
    bundle_apks(classify(app.apk_paths), path, meta, progress, cancel)
    return _add({"id": uuid.uuid4().hex, "name": os.path.splitext(name)[0], "package": app.package,
                 "label": app.label, "kind": KIND_APK, "path": path, "size": os.path.getsize(path),
                 "created": timestamp(), "source": source})


def create_data_backup(package, label, source="Original", progress=noprogress):
    progress(0.1, "Creating data backup with root access...")
    name = f"{safe_filename(label, package)} Data {timestamp().replace(':', '.')}.tar"
    path = unique_path(os.path.join(subdir("backups"), name))
    rootdata.backup_data(package, path)
    progress(1.0, "Data backup complete.")
    return _add({"id": uuid.uuid4().hex, "name": os.path.splitext(name)[0], "package": package,
                 "label": label, "kind": KIND_DATA, "path": path, "size": os.path.getsize(path),
                 "created": timestamp(), "source": source})


def restore_apk_backup(entry, listener=None, progress=noprogress, cancel=None):
    stage = tempfile.mkdtemp(prefix="restore-", dir=subdir("workspace"))
    paths = extract_bundle(entry["path"], stage, progress, cancel)
    try:
        install_files(sorted(paths), listener, progress)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return stage


def restore_data_backup(entry, target_package=None):
    rootdata.restore_data(entry["path"], entry["package"], target_package or entry["package"])


def rename_backup(entry_id, new_name):
    items = _store().load()
    for item in items:
        if item["id"] == entry_id:
            item["name"] = new_name
    _store().save(items)


def delete_backup(entry_id):
    items = _store().load()
    for item in items:
        if item["id"] == entry_id and os.path.exists(item["path"]):
            os.remove(item["path"])
    _store().save([i for i in items if i["id"] != entry_id])


def export_backup(entry, progress=noprogress, cancel=None):
    from utils import copy_file
    folder, note = settings.export_directory()
    target = unique_path(os.path.join(folder, os.path.basename(entry["path"])))
    copy_file(entry["path"], target, progress, cancel, "Exporting backup...")
    return target, note
