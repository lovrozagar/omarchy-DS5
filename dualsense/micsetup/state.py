"""What setup changed, so `ds5 mic remove` can undo exactly that."""
import json
import os

STATE_FILE = os.path.expanduser("~/.config/ds5/mic.json")


class State:
    def __init__(self, path=STATE_FILE):
        self._path = path

    def get(self, key, default=None):
        return self._load().get(key, default)

    def set(self, **values):
        self._save({**self._load(), **values})

    def clear(self):
        if os.path.exists(self._path):
            os.remove(self._path)

    def _load(self):
        try:
            with open(self._path) as file:
                loaded = json.load(file)
        except (OSError, ValueError):
            return {}
        return loaded if isinstance(loaded, dict) else {}

    def _save(self, values):
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        with open(self._path, "w") as file:
            json.dump(values, file, indent=2)
