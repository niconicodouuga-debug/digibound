"""Copy the real installed APK files of an application, with verification."""
import os

from utils import copy_file, noprogress, sha256_file


def extract_installed(app, dest_dir, progress=noprogress, cancel=None):
    """Copy every installed APK path of `app` (an AppInfo) into dest_dir and verify each copy by SHA-256.

    The original application is only read, never modified.
    """
    os.makedirs(dest_dir, exist_ok=True)
    paths = app.apk_paths
    out = []
    count = len(paths)
    for index, src in enumerate(paths):
        name = "base.apk" if index == 0 else os.path.basename(src)
        dst = os.path.join(dest_dir, name)
        span = (index / count, (index + 1) / count)
        progress(span[0], f"Extracting original APK ({index + 1}/{count}): {name}...")
        copy_file(src, dst, progress, cancel, label=f"Extracting {name}...", span=(span[0], span[0] + (span[1] - span[0]) * 0.9))
        progress(span[0] + (span[1] - span[0]) * 0.9, f"Verifying {name}...")
        if sha256_file(src, cancel=cancel) != sha256_file(dst, cancel=cancel):
            raise IOError(f"Verification failed for {name}: the copy differs from the installed file.")
        out.append(dst)
    progress(1.0, "Extraction complete.")
    return out
