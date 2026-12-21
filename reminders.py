from datetime import timedelta

from aiogram.types import InlineKeyboardButton as B, InlineKeyboardMarkup as KB

import db
import slots
from utils import FMT, esc, parse_dt


async def check_reminders(bot):
    now = slots.now_local()
    rows = await db.fetch(
        "SELECT b.*, s.name AS sname FROM bookings b JOIN services s ON s.id=b.service_id "
        "WHERE b.status IN ('active','confirmed') AND b.start_at > ? "
        "AND (b.reminded_24h=0 OR b.reminded_2h=0)",
        (now.strftime(FMT),))
    for r in rows:
        delta = parse_dt(r["start_at"]) - now
        time_s = r["start_at"][11:]
        if not r["reminded_2h"] and delta <= timedelta(hours=2):
            text = f"⏰ Напоминаем: через 2 часа ({time_s}) у вас запись — {esc(r['sname'])}."
            flags = "reminded_24h=1, reminded_2h=1"
        elif not r["reminded_24h"] and delta <= timedelta(hours=24):
            text = f"🔔 Напоминаем: завтра в {time_s} у вас запись — {esc(r['sname'])}."
            flags = "reminded_24h=1"
        else:
            continue
        buttons = []
        if r["status"] == "active":
            buttons.append(B(text="✅ Приду", callback_data=f"confirm:{r['id']}"))
        buttons.append(B(text="❌ Отменить", callback_data=f"cancel:{r['id']}"))
        try:
            await bot.send_message(r["tg_id"], text, reply_markup=KB(inline_keyboard=[buttons]))
        except Exception:
            pass  # клиент заблокировал бота и т.п. - флаг всё равно ставим, чтобы не слать каждую минуту
        await db.execute(f"UPDATE bookings SET {flags} WHERE id=?", (r["id"],))
