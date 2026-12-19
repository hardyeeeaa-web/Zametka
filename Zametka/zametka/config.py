"""Пути, настройки, цвета и автозапуск."""
import json
import os
import sys
from pathlib import Path

APP = "Zametka"
INK = "#1D1533"
COLORS = {"lemon": "#FFE45C", "mint": "#7BEFB2", "pink": "#FF9CC2",
          "sky": "#82CBFF", "orange": "#FFB36B", "lilac": "#C9B6FF"}
EMOJI = ["📝", "🔥", "🎯", "💡", "📚", "🛒", "🎂", "💪", "🎮", "☕"]
MODEL_NAME = "vosk-model-small-ru-0.22"
MODEL_URL = f"https://alphacephei.com/vosk/models/{MODEL_NAME}.zip"
DEFAULTS = {"api_key": "", "model": "claude-haiku-5-5", "autostart": False}


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".local", "share")
    p = Path(base) / APP
    p.mkdir(parents=True, exist_ok=True)
    return p


def model_path() -> Path:
    return data_dir() / "models" / MODEL_NAME


def model_ready() -> bool:
    return (model_path() / "am").is_dir()


def load_settings() -> dict:
    s = dict(DEFAULTS)
    try:
        s.update(json.loads((data_dir() / "settings.json").read_text("utf-8")))
    except Exception:
        pass
    if not s.get("api_key"):
        s["api_key"] = os.environ.get("ANTHROPIC_API_KEY", "")
    return s


def save_settings(s: dict) -> None:
    try:
        (data_dir() / "settings.json").write_text(json.dumps(s, ensure_ascii=False, indent=2), "utf-8")
    except OSError:
        pass


def set_autostart(on: bool) -> bool:
    """Автозапуск с Windows (запись в реестре текущего пользователя)."""
    if sys.platform != "win32":
        return False
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                         r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
    try:
        if on:
            if getattr(sys, "frozen", False):
                cmd = f'"{sys.executable}" --tray'
            else:
                py = sys.executable.replace("python.exe", "pythonw.exe")
                cmd = f'"{py}" "{Path(sys.argv[0]).resolve()}" --tray'
            winreg.SetValueEx(key, APP, 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, APP)
            except FileNotFoundError:
                pass
    finally:
        winreg.CloseKey(key)
    return True
