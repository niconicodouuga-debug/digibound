"""Create independent application clones by giving a repackaged copy a new package identity.

How it works: every APK of the app (base and splits) gets a rewritten binary manifest with a new
package name, is repacked, signed with a Digibound key and installed as a separate application.
Android then treats it as a different app with its own data directory, storage and login sessions.
Limits: apps that verify their signature, package name or Play Integrity can refuse to run.
"""
import os
import shutil

from androidbridge import core
from utils import noprogress, subdir, safe_filename
from . import registry
from .axml import UnsupportedManifest, rewrite_manifest
from .repack import repack_with_manifest
from .signer import sign_apk

import zipfile


class CloneError(Exception):
    pass


def next_package(original):
    used = {c["package"] for c in registry.list_clones()}
    n = 1
    while f"{original}.dgb{n}" in used or _installed(f"{original}.dgb{n}"):
        n += 1
    return f"{original}.dgb{n}"


def _installed(package):
    try:
        core.package_manager().getPackageInfo(package, 0)
        return True
    except Exception:
        return False


def create_clone(app, display_name, progress=noprogress, cancel=None):
    """Build and sign the clone APK set. Returns (record, signed_paths). The caller installs the files."""
    if app.package == core.own_package():
        raise CloneError("Digibound cannot clone itself.")
    new_pkg = next_package(app.package)
    suffix = new_pkg.rsplit(".", 1)[-1]
    out_dir = os.path.join(subdir("clones"), safe_filename(new_pkg))
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir)
    work = os.path.join(out_dir, "work")
    os.makedirs(work)
    signed = []
    count = len(app.apk_paths)
    try:
        for index, src in enumerate(app.apk_paths):
            if cancel:
                cancel.check()
            name = "base.apk" if index == 0 else os.path.basename(src)
            lo, hi = index / count, (index + 1) / count
            progress(lo, f"Creating independent application instance ({index + 1}/{count}): {name}")
            with zipfile.ZipFile(src) as archive:
                manifest = archive.read("AndroidManifest.xml")
            try:
                patched = rewrite_manifest(manifest, app.package, new_pkg, suffix)
            except UnsupportedManifest as exc:
                raise CloneError(str(exc))
            unsigned = os.path.join(work, name)
            repack_with_manifest(src, unsigned, patched,
                                 lambda f, m, lo=lo, hi=hi: progress(lo + (hi - lo) * 0.6 * f, m), cancel)
            progress(lo + (hi - lo) * 0.65, f"Signing {name}...")
            final = os.path.join(out_dir, name)
            sign_apk(unsigned, final)
            os.remove(unsigned)
            signed.append(final)
    except BaseException:
        shutil.rmtree(out_dir, ignore_errors=True)
        raise
    shutil.rmtree(work, ignore_errors=True)
    record = registry.new_record(app, new_pkg, display_name or f"{app.label} Clone", out_dir)
    registry.add(record)
    progress(1.0, "Clone package ready for installation.")
    return record, signed
