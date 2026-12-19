"""Разбор времени из русской фразы: «через 15 минут», «завтра в 9», «в пятницу в 5 вечера»."""
import re
from datetime import datetime, timedelta

NUM = {"один": 1, "одну": 1, "одна": 1, "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5,
       "шесть": 6, "семь": 7, "восемь": 8, "девять": 9, "десять": 10, "пятнадцать": 15,
       "двадцать": 20, "тридцать": 30, "сорок": 40, "пятьдесят": 50}
WD = {"понедельник": 0, "вторник": 1, "среду": 2, "среда": 2, "четверг": 3, "пятницу": 4,
      "пятница": 4, "субботу": 5, "суббота": 5, "воскресенье": 6}
MONTHS = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]

REL = re.compile(r"через +(?:(полчаса)|(полтора) +час[а-я]*|([0-9]+|[а-я]+) +(секунд[а-я]*|минут[а-я]*|мин|час[а-я]*|дн[а-я]*|недел[а-я]*)|(час|минуту|секунду|день|неделю))")
DAY = re.compile(r"(?:^| )(?:во? +)?(сегодня|завтра|послезавтра|понедельник|вторник|среду|среда|четверг|пятницу|пятница|субботу|суббота|воскресенье)")
TIME = re.compile(r"(?:^| )(?:в|к) +([0-9]{1,2})(?:[:.]([0-9]{2}))?(?: *час[а-я]*)?(?: +(утра|дня|вечера|ночи))?")
LEAD = re.compile(r"^ *(?:пожалуйста[, ]*)?(?:напомни(?:ть)?|напоминай|поставь напоминание|запомни)(?: +мне)?[ ,:-]*", re.I)
THAT = re.compile(r"^(?:о том,? *)?(?:то +)?(?:что|чтобы) +", re.I)
FILLER = re.compile(r"^(?:[ ,.!?…-]|(?:а+|э+|ну|так|вот|давай|и)(?=[ ,.!?]|$))+", re.I)


def clean_filler(t: str) -> str:
    """Убирает слова-паразитов в начале фразы («а», «э», «ну»)."""
    return FILLER.sub("", t).strip()


def parse_time(src: str, now: datetime | None = None):
    """Возвращает (datetime, очищенный_текст) или None, если времени в фразе нет."""
    now = now or datetime.now()
    s = src.lower().replace("ё", "е")
    cuts, when = [], None

    m = REL.search(s)
    if m:
        cuts.append((m.start(), m.end()))
        if m.group(1):
            delta = timedelta(minutes=30)
        elif m.group(2):
            delta = timedelta(minutes=90)
        else:
            unit = m.group(4) or m.group(5)
            if m.group(4):
                w = m.group(3)
                n = int(w) if w.isdigit() else NUM.get(w, 0)
            else:
                n = 1
            base = (timedelta(seconds=1) if unit.startswith("сек") else
                    timedelta(minutes=1) if unit.startswith("мин") else
                    timedelta(hours=1) if unit.startswith("час") else
                    timedelta(days=1) if unit.startswith(("ден", "дн")) else timedelta(weeks=1))
            delta = base * n if n else None
        if delta:
            when = now + delta
        else:
            cuts.pop()

    if when is None:
        dm, tm = DAY.search(s), TIME.search(s)
        for x in (dm, tm):
            if x:
                cuts.append((x.start(), x.end()))
        if dm or tm:
            h, mi = 9, 0
            if tm:
                h, mi, p = int(tm.group(1)), int(tm.group(2) or 0), tm.group(3)
                if p in ("вечера", "дня") and h < 12:
                    h += 12
                if p == "ночи" and h == 12:
                    h = 0
            if h < 24 and mi < 60:
                d = now.replace(hour=h, minute=mi, second=0, microsecond=0)
                w = dm.group(1) if dm else ""
                if w == "завтра":
                    add = 1
                elif w == "послезавтра":
                    add = 2
                elif w and w != "сегодня":
                    add = (WD[w] - now.weekday()) % 7 or 7
                else:
                    add = 0
                d += timedelta(days=add)
                if not dm and d <= now:
                    d += timedelta(days=1)
                if d > now:
                    when = d
        if when is None:
            cuts = []

    if when is None:
        return None
    r = src
    for a, b in sorted(cuts, reverse=True):
        r = r[:a] + " " + r[b:]
    r = LEAD.sub("", r)
    r = THAT.sub("", r)
    r = re.sub(r" +", " ", r)
    r = re.sub(r"^[ ,.:-]+|[ ,]+$", "", r)
    return when, (r or "Напоминание")


def to_ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def from_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000)


def fmt(ms: int) -> str:
    d = from_ms(ms)
    return f"{d.day} {MONTHS[d.month - 1]}, {d:%H:%M}"


def left(ms: int, now_ms: int | None = None) -> str:
    now_ms = now_ms if now_ms is not None else to_ms(datetime.now())
    m = round((ms - now_ms) / 60000)
    if m <= 0:
        return "сейчас"
    if m < 60:
        return f"через {m} мин"
    if m < 1440:
        return f"через {m // 60} ч {m % 60} мин"
    return f"через {m // 1440} дн"
