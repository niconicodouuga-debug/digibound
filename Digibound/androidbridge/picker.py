"""Storage Access Framework file picker. Chosen documents are copied into a private folder."""
import os
import threading

from . import core

REQUEST_CODE = 0xD161
_state = {"callback": None, "dest": None}


def _display_name(resolver, uri):
    OpenableColumns = core.java("android.provider.OpenableColumns")
    cursor = resolver.query(uri, None, None, None, None)
    try:
        if cursor is not None and cursor.moveToFirst():
            index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
            if index >= 0:
                return cursor.getString(index)
    finally:
        if cursor is not None:
            cursor.close()
    return "document"


def _copy_uri(resolver, uri, dest_dir):
    name = os.path.basename(_display_name(resolver, uri)) or "document"
    dest = os.path.join(dest_dir, name)
    FileOutputStream = core.java("java.io.FileOutputStream")
    source = resolver.openInputStream(uri)
    sink = FileOutputStream(dest)
    try:
        if core.sdk_int() >= 29:
            core.java("android.os.FileUtils").copy(source, sink)
        else:
            from jnius import jarray
            buffer = jarray("b")([0] * 65536)
            while True:
                count = source.read(buffer)
                if count < 0:
                    break
                sink.write(buffer, 0, count)
    finally:
        source.close()
        sink.close()
    return dest


def _on_result(request, result, data):
    if request != REQUEST_CODE:
        return
    from android import activity as android_activity
    android_activity.unbind(on_activity_result=_on_result)
    callback, dest_dir = _state["callback"], _state["dest"]
    Activity = core.java("android.app.Activity")
    if result != Activity.RESULT_OK or data is None:
        callback([], None)
        return
    uris = []
    clip = data.getClipData()
    if clip is not None:
        uris = [clip.getItemAt(i).getUri() for i in range(clip.getItemCount())]
    elif data.getData() is not None:
        uris = [data.getData()]
    resolver = core.activity().getContentResolver()

    def work():
        paths, error = [], None
        try:
            for uri in uris:
                paths.append(_copy_uri(resolver, uri, dest_dir))
        except Exception as exc:  # report to the UI
            error = str(exc)
        callback(paths, error)

    threading.Thread(target=work, daemon=True).start()


def pick_files(dest_dir, callback, multiple=True):
    """Open the system document picker. callback(paths, error) runs on a worker thread."""
    from android import activity as android_activity
    os.makedirs(dest_dir, exist_ok=True)
    _state.update(callback=callback, dest=dest_dir)
    android_activity.bind(on_activity_result=_on_result)
    Intent = core.java("android.content.Intent")
    intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
    intent.addCategory(Intent.CATEGORY_OPENABLE)
    intent.setType("*/*")
    intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, bool(multiple))
    core.activity().startActivityForResult(intent, REQUEST_CODE)
