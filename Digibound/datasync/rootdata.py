"""Private app data operations. Android only allows these with root; nothing here runs without it."""
import os

from androidbridge import root
from androidbridge.root import quote


class RootRequired(Exception):
    pass


def require_root():
    if not root.available():
        raise RootRequired("This operation needs root access. Android does not allow one app to read or write "
                           "another app's private data without it. Grant Digibound root in your root manager.")


def _data_dir(package):
    return f"/data/data/{package}"


def backup_data(package, out_file):
    """Archive /data/data/<package> (without native library links) into out_file."""
    require_root()
    code, out = root.run(f"tar -C /data/data -cf {quote(out_file)} --exclude={quote(package + '/lib')} {quote(package)}"
                         f" && chown {os.getuid()}:{os.getuid()} {quote(out_file)}", timeout=900)
    if code != 0 or not os.path.exists(out_file):
        raise RuntimeError(f"Data backup failed: {out}")
    return out_file


def restore_data(tar_file, source_package, target_package):
    """Restore an archive made by backup_data into target_package (which may be a clone)."""
    require_root()
    tmp = "/data/local/tmp/digibound-restore"
    target = _data_dir(target_package)
    script = (
        f"set -e; rm -rf {tmp}; mkdir -p {tmp}; tar -xf {quote(tar_file)} -C {tmp}; "
        f"am force-stop {quote(target_package)}; "
        f"UID=$(stat -c %u {quote(target)}); "
        f"cp -a {tmp}/{quote(source_package)}/. {quote(target)}/; "
        f"chown -R $UID:$UID {quote(target)}; restorecon -R {quote(target)} || true; rm -rf {tmp}"
    )
    code, out = root.run(script, timeout=900)
    if code != 0:
        raise RuntimeError(f"Data restore failed: {out}")


def transfer(source_package, target_package, workdir):
    """Copy the data of one installed app into another installed app (original to clone, or back)."""
    require_root()
    archive = os.path.join(workdir, f"{source_package}-transfer.tar")
    try:
        backup_data(source_package, archive)
        restore_data(archive, source_package, target_package)
    finally:
        if os.path.exists(archive):
            os.remove(archive)
