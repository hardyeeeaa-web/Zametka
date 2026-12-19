"""Оформление и мелкие виджеты: стиль, карточка заметки, конфетти."""
import random
from string import Template

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from .config import COLORS, INK
from .timeparse import fmt, left

STYLE = Template("""
QMainWindow, QDialog, #root { background: #EEE8FF; }
QLabel { color: $ink; }
QLineEdit, QPlainTextEdit, QDateTimeEdit { background: white; color: $ink; border: 3px solid $ink;
  border-radius: 12px; padding: 8px 10px; selection-background-color: #FF9CC2; }
QLineEdit:focus, QPlainTextEdit:focus, QDateTimeEdit:focus { border-color: #E5195E; }
QPushButton { background: #82CBFF; color: $ink; border: 3px solid $ink; border-radius: 12px;
  padding: 8px 16px; font-weight: bold; }
QPushButton:hover { background: #A6DBFF; }
QPushButton:pressed { background: #5FB6F5; }
QPushButton:disabled { background: #D5DBE6; color: #7A7A8C; }
QPushButton[kind="pink"] { background: #FF9CC2; } QPushButton[kind="pink"]:hover { background: #FFB5D3; }
QPushButton[kind="mint"] { background: #7BEFB2; } QPushButton[kind="mint"]:hover { background: #9CF5C6; }
QPushButton[kind="lemon"] { background: #FFE45C; } QPushButton[kind="lemon"]:hover { background: #FFEB85; }
QPushButton#wake:checked { background: #7BEFB2; }
QPushButton#mini { background: white; padding: 0; min-width: 30px; max-width: 30px; min-height: 30px;
  max-height: 30px; border-radius: 10px; border-width: 2px; }
QPushButton#emo { background: transparent; border: 3px solid transparent; padding: 0; font-size: 20px;
  min-width: 38px; max-width: 38px; min-height: 38px; max-height: 38px; }
QPushButton#emo:checked { background: #FFE45C; border-color: $ink; }
QPushButton#col { border: 3px solid $ink; border-radius: 15px; min-width: 30px; max-width: 30px;
  min-height: 30px; max-height: 30px; padding: 0; }
QPushButton#col:checked { border-color: #E5195E; }
QLabel#chip { background: #FFE45C; border: 3px solid $ink; border-radius: 16px; padding: 4px 14px; font-weight: bold; }
QLabel#pill { background: $ink; color: white; border-radius: 18px; padding: 8px 20px; font-weight: bold; }
QLabel#pill[rec="true"] { background: #E5195E; }
QLabel#toast { background: #FFE45C; border: 3px solid $ink; border-radius: 14px; padding: 10px 18px; font-weight: bold; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QCheckBox { color: $ink; font-weight: bold; }
""").substitute(ink=INK)


def shadow(w, off=4):
    e = QGraphicsDropShadowEffect(w)
    e.setBlurRadius(0)
    e.setOffset(off, off)
    e.setColor(QColor(INK))
    w.setGraphicsEffect(e)


def button(text, kind=None, name=None):
    b = QPushButton(text)
    if kind:
        b.setProperty("kind", kind)
    if name:
        b.setObjectName(name)
    return b


def mix_white(hexcolor, k=0.55):
    c = QColor(hexcolor)
    return QColor(int(c.red() + (255 - c.red()) * k), int(c.green() + (255 - c.green()) * k),
                  int(c.blue() + (255 - c.blue()) * k)).name()


class NoteCard(QFrame):
    open = Signal(dict)
    toggle = Signal(dict)
    delete = Signal(dict)
    WIDTH = 250

    def __init__(self, note):
        super().__init__()
        self.note = note
        col = COLORS.get(note["color"], COLORS["lemon"])
        if note["done"]:
            col = mix_white(col)
        self.setObjectName("card")
        self.setFixedWidth(self.WIDTH)
        self.setMinimumHeight(170)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"#card {{ background: {col}; border: 3px solid {INK}; border-radius: 16px; }} "
                           f"QLabel {{ color: {INK}; background: transparent; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(4)
        em = QLabel(note["emoji"])
        em.setFont(QFont("Segoe UI Emoji", 24))
        title = QLabel(note["title"])
        f = QFont("Segoe UI", 12, QFont.Weight.Black)
        f.setStrikeOut(note["done"])
        title.setFont(f)
        title.setWordWrap(True)
        t = note["text"]
        body = QLabel(t if len(t) <= 150 else t[:150] + "…")
        body.setWordWrap(True)
        body.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        body.setMaximumHeight(100)
        foot = QHBoxLayout()
        when = ""
        if note["remind"]:
            when = "⏰ " + fmt(note["remind"]) + ("" if note["done"] or note["fired"] else " · " + left(note["remind"]))
        tl = QLabel(when)
        tl.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        ok, de = button("✓", name="mini"), button("🗑", name="mini")
        ok.clicked.connect(lambda: self.toggle.emit(self.note))
        de.clicked.connect(lambda: self.delete.emit(self.note))
        foot.addStretch(1)
        foot.addWidget(ok)
        foot.addWidget(de)
        lay.addWidget(em)
        lay.addWidget(title)
        lay.addWidget(body, 1)
        lay.addWidget(tl)
        lay.addLayout(foot)
        shadow(self, 5)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.open.emit(self.note)


class Confetti(QWidget):
    COLORS = ["#FF4F9A", "#FFE45C", "#7BEFB2", "#82CBFF", "#C9B6FF"]

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.parts = []
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)

    def burst(self, n=70):
        w = max(self.width(), 300)
        for _ in range(n):
            self.parts.append([random.uniform(0, w), random.uniform(-200, 0), random.uniform(-1.5, 1.5),
                               random.uniform(3, 7), random.uniform(0, 360), random.uniform(-9, 9),
                               random.choice(self.COLORS)])
        self.raise_()
        self.show()
        self.timer.start(16)

    def _step(self):
        for p in self.parts:
            p[0] += p[2]
            p[1] += p[3]
            p[4] += p[5]
        self.parts = [p for p in self.parts if p[1] < self.height() + 20]
        if not self.parts:
            self.timer.stop()
            self.hide()
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        for x, y, _, _, rot, _, c in self.parts:
            p.save()
            p.translate(x, y)
            p.rotate(rot)
            p.fillRect(-5, -7, 10, 14, QColor(c))
            p.restore()
