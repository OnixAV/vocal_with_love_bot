import html
from datetime import datetime

from config import ADMIN_IDS

FMT = "%Y-%m-%d %H:%M"
WD = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]


def esc(s) -> str:
    return html.escape(str(s or ""))


def parse_dt(s: str) -> datetime:
    return datetime.strptime(s, FMT)


def fmt_dt(s: str) -> str:
    d = parse_dt(s)
    return f"{d:%d.%m.%Y} ({WD[d.weekday()]}) в {d:%H:%M}"


async def notify_admins(bot, text: str):
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, text)
        except Exception:
            pass
