"""Голос: офлайн-распознавание речи (Vosk), фраза «Окей, заметка», диктовка."""
import json
import queue
import re
import shutil
import time
import urllib.request
import zipfile

from PySide6.QtCore import QObject, QThread, Signal

from .config import MODEL_URL, data_dir, model_path, model_ready
from .timeparse import clean_filler

WAKE = re.compile(r"(?:^|\s)(?:о ?кей|окей|окэй|оке|ок|привет|эй|слушай)[\s,.!]*заметк\w*|^заметк\w*")
STOP = re.compile(r"(?:^|\s)(?:стоп|конец|хватит|закончи(?:ть)?|сохрани(?:ть)?)(?:\s*(?:запись|заметк\w*))?[\s.!]*$")
SILENCE, AFTER_WAKE, ONE_SHOT = 4.0, 9.0, 10.0
WAIT_TEXT = "Жду: «Окей, заметка…»"


class VoiceLogic:
    """Автомат записи (без звука, поэтому легко тестируется).
    Режимы: wake — ждать фразу; one — одна заметка сразу; dict — диктовка в текст."""

    def __init__(self, mode):
        self.mode, self.recording, self.buf, self.deadline = mode, mode == "one", "", None

    def start(self, now):
        if self.mode == "one":
            self.deadline = now + ONE_SHOT
            return [("status", "Говори, я слушаю…", True)]
        if self.mode == "dict":
            return [("status", "Диктую в заметку…", True)]
        return [("status", WAIT_TEXT, False)]

    def on_final(self, text, now):
        t = text.strip()
        if not t:
            return []
        if self.mode == "dict":
            return [("dict", t)]
        ev = []
        if not self.recording:
            low = t.lower().replace("ё", "е")
            m = WAKE.search(low)
            if not m:
                return []
            self.recording, self.buf = True, ""
            ev.append(("wake",))
            t = clean_filler(t[m.end():])
            if len(t) < 2:
                self.deadline = now + AFTER_WAKE
                return ev + [("status", "Слушаю… говори", True)]
        if STOP.search(t):
            self.buf += " " + STOP.sub("", t)
            return ev + self._finish()
        self.buf += " " + t
        self.deadline = now + SILENCE
        return ev + [("status", self.buf.strip(), True)]

    def on_partial(self, text, now):
        if self.recording and self.mode != "dict" and text.strip():
            self.deadline = now + SILENCE
            return [("status", (self.buf + " " + text).strip(), True)]
        return []

    def tick(self, now):
        if self.recording and self.deadline and now >= self.deadline:
            return self._finish()
        return []

    def _finish(self):
        text = clean_filler(self.buf.strip())
        self.buf, self.deadline = "", None
        ev = []
        if len(re.sub(r"[^a-zа-яё0-9]", "", text.lower())) >= 3:
            ev.append(("captured", text))
        else:
            ev.append(("short",))
        if self.mode == "one":
            ev.append(("done",))
        else:
            self.recording = False
            ev.append(("status", WAIT_TEXT, False))
        return ev


class VoiceWorker(QThread):
    event = Signal(object)

    def __init__(self, path, mode):
        super().__init__()
        self.path, self.mode, self._stop = path, mode, False

    def request_stop(self):
        self._stop = True

    def run(self):
        try:
            import sounddevice as sd
            import vosk
        except Exception:
            self.event.emit(("error", "Не найдены модули голоса (vosk, sounddevice). Установи зависимости."))
            return
        try:
            self.event.emit(("status", "Загружаю голосовую модель…", False))
            vosk.SetLogLevel(-1)
            rec = vosk.KaldiRecognizer(vosk.Model(self.path), 16000)
            logic, q = VoiceLogic(self.mode), queue.Queue()
            for ev in logic.start(time.monotonic()):
                self.event.emit(ev)

            def cb(data, frames, t, status):
                q.put(bytes(data))

            with sd.RawInputStream(samplerate=16000, blocksize=4000, dtype="int16", channels=1, callback=cb):
                while not self._stop:
                    try:
                        data = q.get(timeout=0.25)
                    except queue.Empty:
                        data = None
                    now, evs = time.monotonic(), []
                    if data is not None:
                        if rec.AcceptWaveform(data):
                            evs += logic.on_final(json.loads(rec.Result()).get("text", ""), now)
                        else:
                            evs += logic.on_partial(json.loads(rec.PartialResult()).get("partial", ""), now)
                    evs += logic.tick(now)
                    for ev in evs:
                        self.event.emit(ev)
                        if ev[0] == "done":
                            return
        except Exception:
            self.event.emit(("error", "Микрофон недоступен. Проверь доступ к микрофону в настройках Windows."))


class ModelDownloader(QThread):
    progress = Signal(int)
    finished_ok = Signal()
    failed = Signal(str)

    def run(self):
        try:
            tmp = data_dir() / "model.zip"
            with urllib.request.urlopen(MODEL_URL, timeout=30) as r, open(tmp, "wb") as f:
                total, got = int(r.headers.get("Content-Length", 0)), 0
                while chunk := r.read(1 << 16):
                    f.write(chunk)
                    got += len(chunk)
                    if total:
                        self.progress.emit(int(got * 100 / total))
            dest = model_path().parent
            dest.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(tmp) as z:
                z.extractall(dest)
            tmp.unlink(missing_ok=True)
            self.finished_ok.emit()
        except Exception:
            shutil.rmtree(model_path(), ignore_errors=True)
            self.failed.emit("Не удалось скачать голосовую модель. Проверь интернет.")


class VoiceController(QObject):
    status = Signal(str, bool)
    captured = Signal(str)
    dictated = Signal(str)
    wake = Signal()
    notice = Signal(str)
    mode_changed = Signal(object)

    def __init__(self):
        super().__init__()
        self.worker, self.mode = None, None

    def start(self, mode):
        self.stop()
        if not model_ready():
            self.notice.emit("Нет голосовой модели.")
            return False
        w = VoiceWorker(str(model_path()), mode)
        w.event.connect(lambda ev, w=w: self._on_event(w, ev))
        self.worker, self.mode = w, mode
        w.start()
        self.mode_changed.emit(mode)
        return True

    def stop(self):
        w, self.worker = self.worker, None
        if w:
            w.request_stop()
            w.wait(1500)
        if self.mode is not None:
            self.mode = None
            self.status.emit("", False)
            self.mode_changed.emit(None)

    def _on_event(self, w, ev):
        if w is not self.worker:
            return
        k = ev[0]
        if k == "status":
            self.status.emit(ev[1], ev[2])
        elif k == "wake":
            self.wake.emit()
        elif k == "captured":
            self.captured.emit(ev[1])
        elif k == "dict":
            self.dictated.emit(ev[1])
        elif k == "short":
            self.notice.emit("Не расслышал, скажи ещё раз.")
        elif k == "done":
            self.stop()
        elif k == "error":
            self.notice.emit(ev[1])
            self.stop()
