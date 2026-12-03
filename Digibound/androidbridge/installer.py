"""Package installation through the official PackageInstaller session API (handles split APKs)."""
import os

from . import core

ACTION = "com.digibound.INSTALL_RESULT"
_receiver = None
_listener = None


def _on_receive(context, intent):
    PackageInstaller = core.java("android.content.pm.PackageInstaller")
    Intent = core.java("android.content.Intent")
    status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, -1)
    message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) or ""
    if status == PackageInstaller.STATUS_PENDING_USER_ACTION:
        confirm = core.cast("android.content.Intent", intent.getParcelableExtra(Intent.EXTRA_INTENT))
        confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        core.activity().startActivity(confirm)
        return
    if _listener:
        _listener(status == PackageInstaller.STATUS_SUCCESS, message or f"Installer status {status}")


def _ensure_receiver():
    global _receiver
    if _receiver is None:
        from android.broadcast import BroadcastReceiver
        _receiver = BroadcastReceiver(_on_receive, actions=[ACTION])
        _receiver.start()


def _stream_copy(src_path, out_stream):
    FileInputStream = core.java("java.io.FileInputStream")
    stream = FileInputStream(src_path)
    try:
        if core.sdk_int() >= 29:
            core.java("android.os.FileUtils").copy(stream, out_stream)
        else:
            from jnius import jarray
            buffer = jarray("b")([0] * 65536)
            while True:
                count = stream.read(buffer)
                if count < 0:
                    break
                out_stream.write(buffer, 0, count)
    finally:
        stream.close()


def install(paths, listener=None, progress=None):
    """Install one APK or a full split set. The system asks the user to confirm.

    listener(success: bool, message: str) is called with the final installer result.
    """
    global _listener
    if not core.can_install_packages():
        raise PermissionError("Allow 'Install Unknown Apps' for Digibound first (Settings > Permissions).")
    _listener = listener
    _ensure_receiver()
    pm = core.package_manager()
    installer = pm.getPackageInstaller()
    Params = core.java("android.content.pm.PackageInstaller$SessionParams")
    params = Params(Params.MODE_FULL_INSTALL)
    session_id = installer.createSession(params)
    session = installer.openSession(session_id)
    try:
        for index, path in enumerate(paths):
            if progress:
                progress(index / len(paths), f"Sending {os.path.basename(path)} to the installer...")
            out = session.openWrite(os.path.basename(path), 0, os.path.getsize(path))
            _stream_copy(path, out)
            session.fsync(out)
            out.close()
        Intent = core.java("android.content.Intent")
        PendingIntent = core.java("android.app.PendingIntent")
        intent = Intent(ACTION)
        intent.setPackage(core.own_package())
        flags = PendingIntent.FLAG_UPDATE_CURRENT | 33554432  # FLAG_MUTABLE, required by the installer
        pending = PendingIntent.getBroadcast(core.activity(), session_id, intent, flags)
        session.commit(pending.getIntentSender())
    except Exception:
        session.abandon()
        raise
    finally:
        session.close()
