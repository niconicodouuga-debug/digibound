"""Convert an installed application into an exportable APK package."""
import os
import shutil
import tempfile
from dataclasses import dataclass

import settings
from apkextractor import extract_installed
from splitmanager import bundle_apks, classify, universal_possible
from utils import noprogress, safe_filename, unique_path, subdir, human_size

FORMAT_SPLIT = "Original Split Package"
FORMAT_UNIVERSAL = "Universal APK"


@dataclass
class ExportResult:
    app_label: str
    package: str
    export_format: str
    size: int
    location: str
    files: list
    status: str
    note: str = ""

    def describe(self):
        return (f"Application: {self.app_label}\nFormat: {self.export_format}\n"
                f"Size: {human_size(self.size)}\nLocation: {self.location}\nStatus: {self.status}"
                + (f"\n\n{self.note}" if self.note else ""))


def convert_to_apk(app, export_format=None, progress=noprogress, cancel=None):
    """Extract the installed files of `app` and write the export package.

    Single APK apps export a plain .apk. Split apps export an .apks bundle plus the loose files
    (Original Split Package). Universal APK is refused for split apps because merging is unsafe.
    """
    export_dir, note = settings.export_directory()
    label = safe_filename(app.label, app.package)
    stage = tempfile.mkdtemp(prefix="extract-", dir=subdir("workspace"))
    try:
        files = extract_installed(app, stage, lambda f, m: progress(None if f is None else f * 0.7, m), cancel)
        split_set = classify(files)
        progress(0.72, "Detecting split APK components...")
        notes = [note] if note else []
        if not split_set.is_split:
            progress(0.8, "Preparing export package...")
            target = unique_path(os.path.join(export_dir, f"{label} {app.version_name}.apk"))
            shutil.move(files[0], target)
            progress(1.0, "Export complete.")
            return ExportResult(app.label, app.package, "Single APK", os.path.getsize(target), export_dir,
                                [target], "Completed", "\n".join(notes))
        if export_format == FORMAT_UNIVERSAL:
            possible, reason = universal_possible(split_set)
            if not possible:
                raise RuntimeError(reason)
        progress(0.75, "Preparing export package...")
        meta = {"package": app.package, "label": app.label, "versionName": app.version_name,
                "versionCode": app.version_code, "splits": [os.path.basename(p) for p in split_set.all_paths],
                "layout": split_set.summary()}
        bundle = unique_path(os.path.join(export_dir, f"{label} {app.version_name}.apks"))
        bundle_apks(split_set, bundle, meta, lambda f, m: progress(0.75 + 0.25 * f, m), cancel)
        notes.append("Split packages are exported as an .apks bundle. They are not one universal APK.")
        return ExportResult(app.label, app.package, FORMAT_SPLIT, os.path.getsize(bundle), export_dir,
                            [bundle], "Completed", "\n".join(notes))
    finally:
        shutil.rmtree(stage, ignore_errors=True)
