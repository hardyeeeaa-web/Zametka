"""Экран напоминания: во весь экран, поверх всех окон, со звуком."""
import math
import os
import struct
import wave

from PySide6.QtCore import QPropertyAnimation, Qt, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .config import COLORS, INK, data_dir
from .timeparse import from_ms
from .widgets import Confetti, button

CHEER = ["Время пришло!", "Не откладывай — ты справишься!", "Пора действовать!", "Бип-буп! Это твоя заметка."]


def make_alarm(path):
    sr, frames = 22050, bytearray()

    def tone(f, dur):
        n = int(sr * dur)
        for i in range(n):
            env = min(1, i / 200, (n - i) / 400)
            frames.extend(struct.pack("<h", int(32767 * 0.5 * env * math.sin(2 * math.pi * f * i / sr))))

    tone(880, 0.22)
    frames.extend(b"\x00\x00" * int(sr * 0.04))
    tone(1100, 0.22)
    frames.extend(b"\x00\x00" * int(sr * 0.7))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))


class ReminderOverlay(QWidget):
    done = Signal(dict)
    snooze = Signal(dict)

    def __init__(self):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.queue, self.note, self.sound = [], None, None
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(14)
        self.clock = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.clock.setFont(QFont("Segoe UI", 20, QFont.Weight.Black))
        self.emoji = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.emoji.setFont(QFont("Segoe UI Emoji", 100))
        self.title = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.title.setFont(QFont("Segoe UI", 40, QFont.Weight.Black))
        self.text = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.text.setFont(QFont("Segoe UI", 18))
        self.text.setMaximumWidth(900)
        row = QHBoxLayout()
        row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.b_done = button("✓ Сделано!", "mint")
        self.b_snz = button("Ещё 5 минут", "lemon")
        self.b_cls = button("Закрыть")
        for b in (self.b_done, self.b_snz, self.b_cls):
            b.setMinimumHeight(52)
            b.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
            row.addWidget(b)
        for w in (self.clock, self.emoji, self.title, self.text):
            lay.addWidget(w)
        lay.addLayout(row)
        self.b_done.clicked.connect(self._on_done)
        self.b_snz.clicked.connect(self._on_snooze)
        self.b_cls.clicked.connect(self._advance)
        self.confetti = Confetti(self)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(350)
        self.bounce = QVariantAnimation(self)
        self.bounce.setDuration(900)
        self.bounce.setStartValue(0)
        self.bounce.setKeyValueAt(0.5, 28)
        self.bounce.setEndValue(0)
        self.bounce.setLoopCount(-1)
        self.bounce.valueChanged.connect(lambda v: self.emoji.setContentsMargins(0, 28 - int(v), 0, int(v)))
        self.clock_t = QTimer(self)
        self.clock_t.timeout.connect(self._tick)
        self._init_sound()

    def _init_sound(self):
        if os.environ.get("ZAMETKA_NOSOUND"):
            return
        try:
            from PySide6.QtMultimedia import QSoundEffect
            p = data_dir() / "alarm.wav"
            if not p.exists():
                make_alarm(p)
            self.sound = QSoundEffect(self)
            self.sound.setSource(QUrl.fromLocalFile(str(p)))
            self.sound.setLoopCount(-2)
            self.sound.setVolume(0.8)
        except Exception:
            self.sound = None

    def enqueue(self, note):
        if self.note is None and not self.isVisible():
            self._show(note)
        else:
            self.queue.append(note)

    def _tick(self):
        from datetime import datetime
        self.clock.setText(f"{datetime.now():%H:%M}")

    def _show(self, note):
        self.note = note
        col = COLORS.get(note["color"], COLORS["lemon"])
        self.setStyleSheet(f"ReminderOverlay {{ background: {col}; }} QLabel {{ color: {INK}; background: transparent; }}")
        self.emoji.setText(note["emoji"])
        self.title.setText(note["title"])
        self.text.setText(note["text"] or CHEER[int(from_ms(note["id"]).second) % len(CHEER)])
        self._tick()
        self.clock_t.start(10000)
        scr = QApplication.primaryScreen().geometry()
        self.setGeometry(scr)
        self.setWindowOpacity(0)
        self.showFullScreen()
        self.raise_()
        self.activateWindow()
        self.confetti.setGeometry(self.rect())
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.start()
        self.bounce.start()
        if self.sound:
            self.sound.play()

    def _on_done(self):
        if self.note:
            self.done.emit(self.note)
            self.confetti.setGeometry(self.rect())
            self.confetti.burst()
            QTimer.singleShot(1100, self._advance)

    def _on_snooze(self):
        if self.note:
            self.snooze.emit(self.note)
        self._advance()

    def _advance(self):
        if self.sound:
            self.sound.stop()
        self.bounce.stop()
        self.clock_t.stop()
        self.note = None
        if self.queue:
            self._show(self.queue.pop(0))
        else:
            self.hide()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self._advance()
