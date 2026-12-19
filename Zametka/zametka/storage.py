"""Хранилище заметок (JSON-файл в папке пользователя)."""
import json
import time

from PySide6.QtCore import QObject, Signal

from .config import data_dir

WELCOME = [
    {"title": "Привет! 👋", "text": "Включи «Слушать» и скажи: «Окей, заметка, напомни завтра в 9 позвонить маме». Программа запишет, придумает заголовок и поставит время.", "color": "lemon", "emoji": "🎙"},
    {"title": "Напоминание на весь экран", "text": "Открой любую заметку и нажми «Проверить экран», чтобы увидеть, как это выглядит.", "color": "pink", "emoji": "⏰"},
]


class Store(QObject):
    changed = Signal()

    def __init__(self, path=None):
        super().__init__()
        self.path = path or (data_dir() / "notes.json")
        self.notes, self.score = [], 0
        self.load()

    def load(self):
        try:
            d = json.loads(self.path.read_text("utf-8"))
            self.notes, self.score = d["notes"], d.get("score", 0)
        except Exception:
            self.notes = []
            for w in WELCOME:
                self.add(save=False, **w)

    def save(self):
        try:
            self.path.write_text(json.dumps({"notes": self.notes, "score": self.score}, ensure_ascii=False, indent=1), "utf-8")
        except OSError:
            pass

    def _commit(self):
        self.save()
        self.changed.emit()

    def add(self, save=True, **kw):
        n = {"id": int(time.time() * 1000), "title": "Без названия", "text": "", "color": "lemon",
             "emoji": "📝", "remind": None, "done": False, "fired": False}
        n.update(kw)
        while any(x["id"] == n["id"] for x in self.notes):
            n["id"] += 1
        self.notes.append(n)
        if save:
            self._commit()
        return n

    def find(self, nid):
        return next((x for x in self.notes if x["id"] == nid), None)

    def update(self, note):
        self.notes = [note if x["id"] == note["id"] else x for x in self.notes]
        if not self.find(note["id"]):
            self.notes.append(note)
        self._commit()

    def remove(self, note):
        self.notes = [x for x in self.notes if x["id"] != note["id"]]
        self._commit()

    def toggle_done(self, note):
        n = self.find(note["id"])
        if not n:
            return False
        n["done"] = not n["done"]
        self.score = max(0, self.score + (1 if n["done"] else -1))
        self._commit()
        return n["done"]

    def snooze(self, note, minutes=5):
        n = self.find(note["id"])
        if n:
            n["remind"] = int(time.time() * 1000) + minutes * 60000
            n["fired"] = False
            self._commit()

    def due(self, now_ms):
        """Заметки, время которых наступило (каждая возвращается один раз)."""
        out = [n for n in self.notes if n["remind"] and not n["done"] and not n["fired"] and n["remind"] <= now_ms]
        for n in out:
            n["fired"] = True
        if out:
            self._commit()
        return out

    def sorted(self):
        return sorted(self.notes, key=lambda n: (n["done"], n["remind"] or 9e15, -n["id"]))
