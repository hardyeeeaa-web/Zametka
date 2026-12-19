"""Главное окно, значок в трее, настройки, сборка частей программы."""
import sys
from datetime import datetime

from PySide6.QtCore import QLockFile, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressDialog,
                               QScrollArea, QSystemTrayIcon, QVBoxLayout, QWidget)

from .ai import AIWorker, smart_note
from .config import INK, data_dir, load_settings, model_ready, save_settings, set_autostart
from .editor import EditorDialog
from .overlay import ReminderOverlay
from .storage import Store
from .timeparse import fmt, parse_time, to_ms
from .voice import ModelDownloader, VoiceController
from .widgets import STYLE, Confetti, NoteCard, button, shadow


def make_icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#FFE45C"))
    p.setPen(QPen(QColor(INK), 4))
    p.drawRoundedRect(5, 5, 54, 54, 14, 14)
    p.setPen(QColor("#FF4F9A"))
    p.setFont(QFont("Segoe UI", 34, QFont.Weight.Black))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "!")
    p.end()
    return QIcon(pm)


class SettingsDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("Настройки")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        lay.addWidget(QLabel("Ключ API Anthropic (для функций ИИ):"))
        self.key = QLineEdit(main.settings.get("api_key", ""))
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("sk-ant-…  (можно оставить пустым — без ИИ)")
        lay.addWidget(self.key)
        lay.addWidget(QLabel("Модель ИИ:"))
        self.model = QLineEdit(main.settings.get("model", ""))
        lay.addWidget(self.model)
        self.auto = QCheckBox("Запускать вместе с Windows (в трее)")
        self.auto.setChecked(bool(main.settings.get("autostart")))
        self.auto.setEnabled(sys.platform == "win32")
        lay.addWidget(self.auto)
        self.voice_lbl = QLabel()
        lay.addWidget(self.voice_lbl)
        self.dl = button("Скачать голосовую модель (~45 МБ)")
        self.dl.clicked.connect(lambda: main.download_model(self._refresh))
        lay.addWidget(self.dl)
        row = QHBoxLayout()
        save, cancel = button("Сохранить", "mint"), button("Отмена")
        save.clicked.connect(self._save)
        cancel.clicked.connect(self.reject)
        row.addWidget(save)
        row.addWidget(cancel)
        lay.addLayout(row)
        self._refresh()

    def _refresh(self):
        ok = model_ready()
        self.voice_lbl.setText("Голосовая модель: " + ("установлена ✓" if ok else "не установлена"))
        self.dl.setVisible(not ok)

    def _save(self):
        s = self.main.settings
        s.update(api_key=self.key.text().strip(), model=self.model.text().strip() or "claude-haiku-5-5",
                 autostart=self.auto.isChecked())
        save_settings(s)
        try:
            set_autostart(s["autostart"])
        except OSError:
            self.main.toast("Не удалось изменить автозапуск")
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.store, self.voice, self.overlay = Store(), VoiceController(), ReminderOverlay()
        self._workers, self._quitting, self._tray_hint, self._dl = set(), False, False, None
        self.setWindowTitle("Заметка!")
        self.setWindowIcon(make_icon())
        self.resize(1000, 720)

        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(24, 18, 24, 18)
        v.setSpacing(12)

        head = QHBoxLayout()
        logo = QLabel('Заметка<span style="color:#FF4F9A">!</span>')
        logo.setTextFormat(Qt.TextFormat.RichText)
        logo.setFont(QFont("Segoe UI", 34, QFont.Weight.Black))
        self.score = QLabel(objectName="chip")
        gear = button("⚙", name="mini")
        gear.setToolTip("Настройки")
        gear.clicked.connect(lambda: SettingsDialog(self).exec())
        head.addWidget(logo)
        head.addStretch()
        head.addWidget(self.score)
        head.addWidget(gear)
        v.addLayout(head)

        cap = QHBoxLayout()
        self.quick = QLineEdit()
        self.quick.setPlaceholderText("Напиши или скажи: напомни завтра в 9 позвонить маме")
        self.quick.returnPressed.connect(self.quick_create)
        go, self.mic = button("✨ Создать", "pink"), button("🎙", "lemon")
        self.mic.setToolTip("Продиктовать одну заметку")
        go.clicked.connect(self.quick_create)
        self.mic.clicked.connect(self.on_mic)
        for w in (go, self.mic):
            shadow(w, 3)
        cap.addWidget(self.quick, 1)
        cap.addWidget(go)
        cap.addWidget(self.mic)
        v.addLayout(cap)

        tools = QHBoxLayout()
        self.wake = button("🎧 Слушать «Окей, заметка»", name="wake")
        self.wake.setCheckable(True)
        self.wake.toggled.connect(self.on_wake)
        new = button("＋ Пустая заметка", "mint")
        new.clicked.connect(lambda: self.open_editor(None))
        tools.addWidget(self.wake)
        tools.addWidget(new)
        tools.addStretch()
        v.addLayout(tools)

        self.grid_w = QWidget()
        self.grid = QGridLayout(self.grid_w)
        self.grid.setSpacing(22)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(self.grid_w)
        self.scroll = sc
        v.addWidget(sc, 1)

        self.pill = QLabel(objectName="pill")
        self.pill.hide()
        v.addWidget(self.pill, 0, Qt.AlignmentFlag.AlignHCenter)
        self.toast_lbl = QLabel(root, objectName="toast")
        self.toast_lbl.hide()
        self.toast_t = QTimer(self, singleShot=True)
        self.toast_t.timeout.connect(self.toast_lbl.hide)
        self.confetti = Confetti(root)
        self.cards = []

        self.store.changed.connect(self.refresh)
        self.voice.status.connect(self.on_status)
        self.voice.captured.connect(self.smart_create)
        self.voice.notice.connect(self.on_notice)
        self.voice.wake.connect(QApplication.beep)
        self.voice.mode_changed.connect(self.on_mode)
        self.overlay.done.connect(self.on_overlay_done)
        self.overlay.snooze.connect(lambda n: self.store.snooze(n))

        self.tray = QSystemTrayIcon(make_icon(), self)
        menu = QMenu()
        a_open = QAction("Открыть", self)
        a_open.triggered.connect(self.show_window)
        self.a_wake = QAction("Слушать «Окей, заметка»", self, checkable=True)
        self.a_wake.triggered.connect(self.wake.setChecked)
        a_quit = QAction("Выход", self)
        a_quit.triggered.connect(self.quit_app)
        for a in (a_open, self.a_wake):
            menu.addAction(a)
        menu.addSeparator()
        menu.addAction(a_quit)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip("Заметка!")
        self.tray.activated.connect(lambda r: self.show_window() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

        self.tick = QTimer(self, interval=1000)
        self.tick.timeout.connect(self.check_due)
        self.tick.start()
        self.label_t = QTimer(self, interval=20000)
        self.label_t.timeout.connect(self.refresh)
        self.label_t.start()
        self.refresh()

    # ----- список заметок -----
    def refresh(self):
        self.score.setText(f"🔥 Выполнено: {self.store.score}")
        for c in self.cards:
            c.setParent(None)
            c.deleteLater()
        self.cards = []
        for n in self.store.sorted():
            c = NoteCard(n)
            c.open.connect(self.open_editor)
            c.toggle.connect(self.complete)
            c.delete.connect(self.store.remove)
            self.cards.append(c)
        self.relayout()

    def relayout(self):
        while self.grid.count():
            self.grid.takeAt(0)
        w = max(self.scroll.viewport().width(), 300)
        cols = max(1, (w + 22) // (NoteCard.WIDTH + 22))
        for i, c in enumerate(self.cards):
            self.grid.addWidget(c, i // cols, i % cols)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()
        self.confetti.setGeometry(self.centralWidget().rect())

    def toast(self, msg):
        self.toast_lbl.setText(msg)
        self.toast_lbl.adjustSize()
        r = self.centralWidget().width()
        self.toast_lbl.move((r - self.toast_lbl.width()) // 2, 14)
        self.toast_lbl.show()
        self.toast_lbl.raise_()
        self.toast_t.start(3800)

    def complete(self, note):
        if self.store.toggle_done(note):
            self.confetti.setGeometry(self.centralWidget().rect())
            self.confetti.burst()

    def open_editor(self, note):
        EditorDialog(self, note).exec()

    # ----- создание заметок -----
    def quick_create(self):
        t = self.quick.text().strip()
        if t:
            self.quick.clear()
            self.smart_create(t)

    def smart_create(self, text):
        p = parse_time(text)
        base, remind = (p[1], to_ms(p[0])) if p else (text.strip(), None)
        if not self.settings.get("api_key"):
            return self._add(base, remind)
        self.toast("ИИ разбирает заметку…")
        w = AIWorker(smart_note, self.settings, text, datetime.now())
        self._workers.add(w)
        w.ok.connect(lambda d, w=w: self._add_ai(d, base, remind))
        w.fail.connect(lambda m, w=w: (self.toast(m), self._add(base, remind, quiet=True)))
        w.finished.connect(lambda w=w: self._workers.discard(w))
        w.start()

    def _add(self, base, remind, extra=None, quiet=False):
        extra = extra or {}
        title = extra.get("title") or (base[:32] + ("…" if len(base) > 32 else ""))
        self.store.add(title=title[:1].upper() + title[1:], text=extra.get("text") or base,
                       emoji=extra.get("emoji") or "📝", color=extra.get("color") or "lemon", remind=remind)
        if not quiet:
            self.toast(f"⏰ Напомню {fmt(remind)}" if remind else "Заметка создана")

    def _add_ai(self, d, base, remind):
        from .config import COLORS
        if remind is None and d.get("remind"):
            try:
                r = to_ms(datetime.fromisoformat(d["remind"]))
                remind = r if r > to_ms(datetime.now()) else None
            except ValueError:
                pass
        d["color"] = d.get("color") if d.get("color") in COLORS else "lemon"
        self._add(base, remind, d)

    # ----- голос -----
    def on_mic(self):
        if self.voice.mode == "one":
            self.voice.stop()
        else:
            self.start_voice("one")

    def on_wake(self, on):
        self.a_wake.setChecked(on)
        if on:
            self.start_voice("wake")
        elif self.voice.mode == "wake":
            self.voice.stop()

    def start_voice(self, mode):
        if model_ready():
            self.voice.start(mode)
        elif QMessageBox.question(self, "Голосовая модель", "Для голоса нужно один раз скачать модель распознавания (~45 МБ). Скачать сейчас?") == QMessageBox.StandardButton.Yes:
            self.download_model(lambda: self.voice.start(mode))
        else:
            self.on_mode(None)

    def download_model(self, then=None):
        dlg = QProgressDialog("Скачиваю голосовую модель…", "Отмена", 0, 100, self)
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.setAutoClose(False)
        dl = self._dl = ModelDownloader()
        dl.progress.connect(dlg.setValue)

        def ok():
            dlg.close()
            self.toast("Голосовая модель установлена")
            then and then()

        def bad(m):
            dlg.close()
            self.toast(m)
            self.on_mode(None)

        dl.finished_ok.connect(ok)
        dl.failed.connect(bad)
        dlg.canceled.connect(lambda: None)
        dl.start()
        dlg.show()

    def on_status(self, text, rec):
        self.pill.setText(text)
        self.pill.setProperty("rec", "true" if rec else "false")
        self.pill.style().unpolish(self.pill)
        self.pill.style().polish(self.pill)
        self.pill.setVisible(bool(text))

    def on_notice(self, msg):
        self.toast(msg)

    def on_mode(self, mode):
        for b, on in ((self.wake, mode == "wake"),):
            b.blockSignals(True)
            b.setChecked(on)
            b.blockSignals(False)
        self.a_wake.setChecked(mode == "wake")
        self.mic.setText("⏹" if mode == "one" else "🎙")

    # ----- напоминания -----
    def check_due(self):
        for n in self.store.due(to_ms(datetime.now())):
            self.overlay.enqueue(n)

    def on_overlay_done(self, note):
        n = self.store.find(note["id"])
        if n and not n["done"]:
            self.store.toggle_done(n)

    # ----- окно и трей -----
    def show_window(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def closeEvent(self, e):
        if self._quitting or not self.tray.isVisible():
            e.accept()
            return
        e.ignore()
        self.hide()
        if not self._tray_hint:
            self._tray_hint = True
            self.tray.showMessage("Заметка!", "Программа работает в трее: напоминания и голос продолжают работать.",
                                  QSystemTrayIcon.MessageIcon.Information, 4000)

    def quit_app(self):
        self._quitting = True
        self.voice.stop()
        QApplication.quit()


def run(argv):
    app = QApplication(argv)
    app.setApplicationName("Заметка!")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLE)
    lock = QLockFile(str(data_dir() / "app.lock"))
    if not lock.tryLock(200):
        QMessageBox.information(None, "Заметка!", "Программа уже запущена. Найди её значок в трее.")
        return 0
    win = MainWindow()
    if "--tray" not in argv:
        win.show()
    if win.tray.isVisible() is False and "--tray" in argv:
        win.show()
    return app.exec()
