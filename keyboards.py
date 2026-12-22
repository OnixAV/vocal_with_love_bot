import calendar
from datetime import date, timedelta

from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup as KB

import slots
from config import HORIZON_DAYS

MONTHS = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль",
          "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
NOOP = "noop"


def main_menu() -> KB:
    return KB(inline_keyboard=[
        [B(text="📅 Записаться", callback_data="book")],
        [B(text="💰 Цены", callback_data="price"), B(text="🎬 Выступления", callback_data="portfolio")],
        [B(text="📋 Мои записи", callback_data="my"), B(text="📞 Контакты", callback_data="contacts")],
        [B(text="👩‍🏫 Обо мне", callback_data="about")],
        [B(text="🔥 Выгодно сейчас", callback_data="offers")],
    ])


def back_menu() -> KB:
    return KB(inline_keyboard=[[B(text="⬅️ В меню", callback_data="menu")]])


async def calendar_kb(sid: int, duration: int, year: int, month: int) -> KB:
    today = slots.now_local().date()
    last = today + timedelta(days=HORIZON_DAYS)
    rows = [
        [B(text=f"{MONTHS[month - 1]} {year}", callback_data=NOOP)],
        [B(text=d, callback_data=NOOP) for d in ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]],
    ]
    for week in calendar.Calendar(0).monthdayscalendar(year, month):
        row = []
        for d in week:
            if d == 0:
                row.append(B(text=" ", callback_data=NOOP))
                continue
            dt = date(year, month, d)
            if dt < today or dt > last:
                row.append(B(text="·", callback_data=NOOP))
            elif await slots.day_slots(dt, duration):
                row.append(B(text=str(d), callback_data=f"day:{sid}:{dt.isoformat()}"))
            else:
                row.append(B(text="✖", callback_data=NOOP))
        rows.append(row)

    prev_y, prev_m = (year, month - 1) if month > 1 else (year - 1, 12)
    next_y, next_m = (year, month + 1) if month < 12 else (year + 1, 1)
    nav = [
        B(text="◀", callback_data=f"cal:{sid}:{prev_y}-{prev_m}")
        if (year, month) > (today.year, today.month) else B(text=" ", callback_data=NOOP),
        B(text="▶", callback_data=f"cal:{sid}:{next_y}-{next_m}")
        if date(next_y, next_m, 1) <= last else B(text=" ", callback_data=NOOP),
    ]
    rows.append(nav)
    rows.append([B(text="⬅️ К урокам", callback_data="book")])
    return KB(inline_keyboard=rows)


def times_kb(sid: int, day: str, times: list[str]) -> KB:
    buttons = [B(text=t, callback_data=f"time:{sid}:{day}:{t.replace(':', '')}") for t in times]
    rows = [buttons[i:i + 4] for i in range(0, len(buttons), 4)]
    rows.append([B(text="⬅️ К календарю", callback_data=f"svc:{sid}")])
    return KB(inline_keyboard=rows)
