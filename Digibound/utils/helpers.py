"""Small, dependency free helpers used across every Digibound module."""
import hashlib
import os
import re
import threading
import unicodedata
from datetime import datetime

CHUNK = 1024 * 1024


class Cancelled(Exception):
    """Raised when the user cancels a running operation."""


class CancelToken:
    """Thread safe cancellation flag passed to long running operations."""

    def __init__(self):
        self._event = threading.Event()

    def cancel(self):
        self._event.set()

    @property
    def cancelled(self):
        return self._event.is_set()

    def check(self):
        if self._event.is_set():
            raise Cancelled("The operation was cancelled.")


def noprogress(fraction, message):
    """Default progress callback that ignores everything."""


def human_size(value):
    value = float(value or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024


def timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def safe_filename(text, default="Package"):
    """Return a file system friendly name made of letters, digits, spaces, dots and hyphens."""
    text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9 .\-]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text or default


def unique_path(path):
    """Return path, or path with a numeric suffix when it already exists."""
    if not os.path.exists(path):
        return path
    root, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(f"{root} {n}{ext}"):
        n += 1
    return f"{root} {n}{ext}"


def sha256_file(path, progress=noprogress, cancel=None, label="Hashing"):
    digest = hashlib.sha256()
    total = max(os.path.getsize(path), 1)
    done = 0
    with open(path, "rb") as handle:
        while True:
            if cancel:
                cancel.check()
            block = handle.read(CHUNK)
            if not block:
                break
            digest.update(block)
            done += len(block)
            progress(done / total, label)
    return digest.hexdigest()


def copy_file(src, dst, progress=noprogress, cancel=None, label="Copying", span=(0.0, 1.0)):
    """Copy src to dst with real progress, size verification and cleanup on failure.

    span maps the file progress onto a slice of a larger operation (start, end).
    """
    total = max(os.path.getsize(src), 1)
    done = 0
    start, end = span
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    try:
        with open(src, "rb") as fin, open(dst, "wb") as fout:
            while True:
                if cancel:
                    cancel.check()
                block = fin.read(CHUNK)
                if not block:
                    break
                fout.write(block)
                done += len(block)
                progress(start + (end - start) * done / total, label)
        if os.path.getsize(dst) != os.path.getsize(src):
            raise IOError(f"Size mismatch after copying {os.path.basename(src)}.")
    except BaseException:
        if os.path.exists(dst):
            os.remove(dst)
        raise
    return dst


def dir_size(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total
