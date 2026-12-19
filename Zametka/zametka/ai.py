"""ИИ: улучшение текста и умная заметка через API Anthropic (нужен ключ в настройках)."""
import json
import urllib.error
import urllib.request

from PySide6.QtCore import QThread, Signal

API = "https://api.anthropic.com/v1/messages"
TASKS = {
    "fix": "Исправь ошибки и улучши формулировки, сохрани смысл и язык.",
    "short": "Сократи до сути: 1–3 короткие строки.",
    "list": "Преврати в чек-лист: каждая задача с новой строки, начиная с «☐ ».",
    "fun": "Перепиши веселее и энергичнее, с парой эмодзи, сохрани все факты.",
}


class AIError(Exception):
    pass


def _ask(settings: dict, prompt: str, max_tokens: int = 700) -> str:
    key = settings.get("api_key", "").strip()
    if not key:
        raise AIError("Не задан ключ API. Добавь его в настройках (кнопка ⚙).")
    body = json.dumps({"model": settings.get("model") or "claude-haiku-5-5", "max_tokens": max_tokens,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(API, data=body, headers={
        "content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise AIError("Ключ API не подходит." if e.code in (401, 403) else f"Ошибка сервиса ИИ ({e.code}).")
    except Exception:
        raise AIError("Нет связи с сервисом ИИ.")
    return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()


def transform(settings: dict, task: str, text: str) -> str:
    return _ask(settings, f"{TASKS[task]}\n\nТекст заметки:\n{text}\n\nВерни только готовый текст без пояснений.")


def smart_note(settings: dict, text: str, now) -> dict:
    prompt = (f"Сейчас {now:%A}, локальное время {now:%Y-%m-%dT%H:%M}. Пользователь сказал: «{text}». "
              "Поля title и text пиши только про суть дела, без слов «напомни» и без указания времени. "
              'Верни ТОЛЬКО JSON: {"title":"заголовок до 5 слов","text":"аккуратный текст без слов-паразитов и ошибок распознавания речи",'
              '"emoji":"один подходящий эмодзи","color":"lemon|mint|pink|sky|orange|lilac",'
              '"remind":"YYYY-MM-DDTHH:mm локального времени, если в фразе есть время напоминания, иначе null"}')
    raw = _ask(settings, prompt)
    return json.loads(raw[raw.index("{"): raw.rindex("}") + 1])


class AIWorker(QThread):
    ok = Signal(object)
    fail = Signal(str)

    def __init__(self, fn, *args):
        super().__init__()
        self.fn, self.args = fn, args

    def run(self):
        try:
            self.ok.emit(self.fn(*self.args))
        except AIError as e:
            self.fail.emit(str(e))
        except Exception:
            self.fail.emit("ИИ вернул неожиданный ответ.")
