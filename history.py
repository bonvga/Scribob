import json
import threading
from datetime import datetime

from logger import log
from paths import history_path

MAX_ITEMS = 10


class History:
    def __init__(self):
        self._lock = threading.Lock()
        self._items = self._load()

    def _load(self):
        path = history_path()
        if not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data[:MAX_ITEMS]
        except Exception as exc:
            log.warning("Impossible de charger l'historique: %s", exc)
        return []

    def _save(self):
        try:
            history_path().write_text(
                json.dumps(self._items, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as exc:
            log.warning("Impossible d'enregistrer l'historique: %s", exc)

    def add(self, text, raw_text=None):
        text = text.strip()
        if not text:
            return
        raw_text = raw_text.strip() if raw_text else None
        entry = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "text": text,
        }
        if raw_text and raw_text != text:
            entry["raw_text"] = raw_text
        with self._lock:
            self._items.insert(0, entry)
            del self._items[MAX_ITEMS:]
            self._save()

    def clear(self):
        with self._lock:
            self._items = []
            self._save()

    def all(self):
        with self._lock:
            return list(self._items)
