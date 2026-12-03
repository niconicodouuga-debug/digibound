"""Tiny atomic JSON store used for settings, history, clones and backups."""
import json
import os
import threading


class JsonStore:
    def __init__(self, path, default):
        self.path = path
        self._default = default
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            try:
                with open(self.path, "r", encoding="utf-8") as handle:
                    return json.load(handle)
            except (OSError, ValueError):
                return json.loads(json.dumps(self._default))

    def save(self, data):
        with self._lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
