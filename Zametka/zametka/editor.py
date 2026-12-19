"""Окно редактора заметки: текст, цвет, время, кнопки ИИ, диктовка."""
from datetime import datetime, timedelta

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDateTimeEdit, QDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout)

from .ai import AIWorker, transform
from .config import COLORS, EMOJI
from .timeparse import left, parse_time, to_ms
from .widgets import button

AI_BUTTONS = [("fix", "✨ Улучшить"), ("short", "✂️ Кратко"), ("list", "☑️ В чек-лист"), ("fun", "🤪 Повеселее")]


class EditorDialog(QDialog):
    def __init__(self, main, note=None):
        super().__init__(main)
        self.main, self.store, self.voice = main, main.store, main.voice
        self.is_new = note is None
        self.d = dict(note) if note else {"id": 0, "title": "", "text": "", "color": "lemon", "emoji": "📝",
                                           "remind": None, "done": False, "fired": False}
        self.setWindowTitle("Заметка")
        self.setMinimumWidth(520)
        self._worker = None
        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        row = QHBoxLayout()
        self.emo = QButtonGroup(self)
        for e in EMOJI:
            b = button(e, name="emo")
            b.setCheckable(True)
            b.setChecked(e == self.d["emoji"])
            b.clicked.connect(lambda _, e=e: self.d.__setitem__("emoji", e))
            self.emo.addButton(b)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

        self.title = QLineEdit(self.d["title"])
        self.title.setPlaceholderText("Заголовок")
        self.text = QPlainTextEdit(self.d["text"])
        self.text.setPlaceholderText("Пиши тут или нажми «Диктовать»")
        self.text.setMinimumHeight(130)
        lay.addWidget(self.title)
        lay.addWidget(self.text)

        row = QHBoxLayout()
        self.cols = QButtonGroup(self)
        for k, c in COLORS.items():
            b = button("", name="col")
            b.setStyleSheet(f"background: {c};")
            b.setCheckable(True)
            b.setChecked(k == self.d["color"])
            b.clicked.connect(lambda _, k=k: self.d.__setitem__("color", k))
            self.cols.addButton(b)
            row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)

        row = QHBoxLayout()
        self.rem_on = QCheckBox("Напомнить")
        self.rem_on.setChecked(bool(self.d["remind"]))
        start = datetime.fromtimestamp(self.d["remind"] / 1000) if self.d["remind"] else datetime.now() + timedelta(minutes=10)
        self.rem = QDateTimeEdit(QDateTime(start.replace(second=0, microsecond=0)))
        self.rem.setCalendarPopup(True)
        self.rem.setDisplayFormat("dd.MM.yyyy HH:mm")
        row.addWidget(self.rem_on)
        row.addWidget(self.rem, 1)
        lay.addLayout(row)
        row = QHBoxLayout()
        for label, key in [("+1 мин", 1), ("+10 мин", 10), ("+1 час", 60), ("Завтра 9:00", "t")]:
            b = button(label)
            b.clicked.connect(lambda _, key=key: self._quick(key))
            row.addWidget(b)
        lay.addLayout(row)
        self.hint = QLabel()
        lay.addWidget(self.hint)
        self.rem.dateTimeChanged.connect(self._hint)
        self.rem_on.toggled.connect(self._hint)
        self._hint()

        row = QHBoxLayout()
        self.ai_btns = []
        for key, label in AI_BUTTONS:
            b = button(label)
            b.clicked.connect(lambda _, key=key: self._ai(key))
            self.ai_btns.append(b)
            row.addWidget(b)
        lay.addLayout(row)

        row = QHBoxLayout()
        save = button("Сохранить", "mint")
        self.dict_btn = button("🎙 Диктовать", "lemon")
        test = button("⏰ Проверить экран")
        cancel = button("Отмена")
        save.clicked.connect(self._save)
        self.dict_btn.clicked.connect(self._dictate)
        test.clicked.connect(lambda: self.main.overlay.enqueue(self._snapshot()))
        cancel.clicked.connect(self.reject)
        for b in (save, self.dict_btn, test, cancel):
            row.addWidget(b)
        lay.addLayout(row)

        self.voice.dictated.connect(self.append_text)
        self.voice.mode_changed.connect(self._mode)

    # ----- время -----
    def _quick(self, key):
        if key == "t":
            d = (datetime.now() + timedelta(days=1)).replace(hour=9, minute=0)
        else:
            d = datetime.now() + timedelta(minutes=key)
        self.rem.setDateTime(QDateTime(d.replace(second=0, microsecond=0)))
        self.rem_on.setChecked(True)

    def _hint(self, *_):
        if not self.rem_on.isChecked():
            self.hint.setText("Напоминание выключено. Можно просто написать в тексте «через 15 минут».")
            return
        ms = to_ms(self.rem.dateTime().toPython())
        self.hint.setText(f"Сработает {left(ms)}" if ms > to_ms(datetime.now()) else "Это время уже прошло — выбери будущее.")

    # ----- ИИ -----
    def _ai(self, key):
        t = self.text.toPlainText().strip()
        if not t:
            return self.main.toast("Сначала напиши что-нибудь")
        if not self.main.settings.get("api_key"):
            return self.main.toast("Добавь ключ API в настройках (кнопка ⚙)")
        for b in self.ai_btns:
            b.setEnabled(False)
        self.main.toast("ИИ думает…")
        w = self._worker = AIWorker(transform, self.main.settings, key, t)
        w.ok.connect(lambda r: self.text.setPlainText(r))
        w.fail.connect(self.main.toast)
        w.finished.connect(lambda: [b.setEnabled(True) for b in self.ai_btns])
        w.start()

    # ----- голос -----
    def _dictate(self):
        if self.voice.mode == "dict":
            self.voice.stop()
        else:
            self.main.start_voice("dict")

    def _mode(self, mode):
        self.dict_btn.setText("⏹ Стоп" if mode == "dict" else "🎙 Диктовать")

    def append_text(self, t):
        c = self.text.textCursor()
        c.movePosition(QTextCursor.MoveOperation.End)
        self.text.setTextCursor(c)
        cur = self.text.toPlainText()
        self.text.insertPlainText(("" if not cur or cur.endswith((" ", "\n")) else " ") + t)

    # ----- сохранение -----
    def _snapshot(self):
        d = dict(self.d)
        d["title"] = self.title.text().strip() or "Без названия"
        d["text"] = self.text.toPlainText()
        return d

    def _save(self):
        d = self._snapshot()
        remind = to_ms(self.rem.dateTime().toPython()) if self.rem_on.isChecked() else None
        if remind is None:
            p = parse_time(d["text"]) or parse_time(d["title"])
            if p:
                remind = to_ms(p[0])
        d["remind"] = remind
        if remind and remind > to_ms(datetime.now()):
            d["fired"] = False
        if self.is_new:
            self.store.add(**{k: v for k, v in d.items() if k != "id"})
        else:
            self.store.update(d)
        if remind and remind > to_ms(datetime.now()):
            self.main.toast("⏰ Напомню " + left(remind))
        self.accept()

    def done(self, r):
        if self.voice.mode == "dict":
            self.voice.stop()
        try:
            self.voice.dictated.disconnect(self.append_text)
            self.voice.mode_changed.disconnect(self._mode)
        except (RuntimeError, TypeError):
            pass
        super().done(r)
