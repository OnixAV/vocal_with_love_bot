from datetime import datetime, timedelta

from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

import config
import db
import slots
from utils import esc, fmt_dt

router = Router()
router.message.filter(F.from_user.id.in_(config.ADMIN_IDS))

DAYS = {"пн": 0, "вт": 1, "ср": 2, "чт": 3, "пт": 4, "сб": 5, "вс": 6}

HELP = """<b>Админ-панель</b>

/today, /tomorrow — записи на день
/services — список уроков
/addservice Название;цена;минуты
/delservice id
/hours пн-сб 10:00 19:00 — часы работы
/hours вс выходной
/dayoff 2026-12-31 — закрыть дату
/dayon 2026-12-31 — открыть дату
/cancel_booking id — отменить запись ученика
/setwelcome текст — приветствие
/setcontacts текст — контакты
/setabout текст — информация о преподавателе
/setoffers текст — акции и временные предложения
/setcurrency ₽ — валюта
/setportfolio ссылка — ссылка «Больше выступлений» (или - чтобы убрать)
/clearphotos — очистить фото выступлений

Чтобы добавить фото выступления: отправьте фото с подписью <code>выступление</code>"""


@router.message(Command("admin"))
async def admin(m: Message):
    await m.answer(HELP)


async def list_day(m: Message, day):
    rows = await db.fetch(
        "SELECT b.id, b.start_at, b.status, s.name sname, c.name cname, c.phone "
        "FROM bookings b JOIN services s ON s.id=b.service_id JOIN clients c ON c.tg_id=b.tg_id "
        "WHERE b.status IN ('active','confirmed') AND date(b.start_at)=? ORDER BY b.start_at",
        (day.isoformat(),))
    if not rows:
        return await m.answer(f"{day:%d.%m.%Y}: записей нет.")
    lines = [f"#{r['id']} {r['start_at'][11:]} — {esc(r['sname'])}, {esc(r['cname'])}, "
             f"{esc(r['phone'])} {'✅' if r['status'] == 'confirmed' else ''}" for r in rows]
    await m.answer(f"<b>{day:%d.%m.%Y}</b>\n" + "\n".join(lines))


@router.message(Command("today"))
async def today(m: Message):
    await list_day(m, slots.now_local().date())


@router.message(Command("tomorrow"))
async def tomorrow(m: Message):
    await list_day(m, slots.now_local().date() + timedelta(days=1))


@router.message(Command("services"))
async def services(m: Message):
    rows = await db.fetch("SELECT * FROM services WHERE active=1 ORDER BY id")
    await m.answer("\n".join(f"{s['id']}. {esc(s['name'])} — {s['price']}, {s['duration']} мин"
                             for s in rows) or "Уроков нет.")


@router.message(Command("addservice"))
async def addservice(m: Message, command: CommandObject):
    try:
        name, price, dur = [x.strip() for x in (command.args or "").split(";")]
        await db.execute("INSERT INTO services(name, price, duration) VALUES (?,?,?)",
                         (name, int(price), int(dur)))
    except ValueError:
        return await m.answer("Формат: /addservice Индивидуальный урок;2000;60")
    await m.answer("Урок добавлен.")


@router.message(Command("delservice"))
async def delservice(m: Message, command: CommandObject):
    if not (command.args or "").strip().isdigit():
        return await m.answer("Формат: /delservice 3")
    await db.execute("UPDATE services SET active=0 WHERE id=?", (int(command.args),))
    await m.answer("Урок скрыт.")


@router.message(Command("hours"))
async def hours(m: Message, command: CommandObject):
    a = (command.args or "").split()
    try:
        d = a[0].lower()
        if "-" in d:
            x, y = d.split("-")
            days = range(DAYS[x], DAYS[y] + 1)
        else:
            days = [DAYS[d]]
        if a[1].lower() in ("выходной", "off"):
            vals = ("10:00", "19:00", 1)
        else:
            datetime.strptime(a[1], "%H:%M"); datetime.strptime(a[2], "%H:%M")
            vals = (a[1], a[2], 0)
    except (KeyError, IndexError, ValueError):
        return await m.answer("Формат: /hours пн-сб 10:00 19:00  или  /hours вс выходной")
    for wd in days:
        await db.execute("UPDATE work_schedule SET open_t=?, close_t=?, is_off=? WHERE weekday=?",
                         (*vals, wd))
    await m.answer("Расписание обновлено.")


@router.message(Command("dayoff"))
async def dayoff(m: Message, command: CommandObject):
    try:
        datetime.strptime(command.args or "", "%Y-%m-%d")
    except ValueError:
        return await m.answer("Формат: /dayoff 2026-12-31")
    await db.execute("INSERT OR IGNORE INTO days_off VALUES (?)", (command.args,))
    await m.answer("Дата закрыта для записи (уже созданные записи не затронуты).")


@router.message(Command("dayon"))
async def dayon(m: Message, command: CommandObject):
    await db.execute("DELETE FROM days_off WHERE date=?", ((command.args or "").strip(),))
    await m.answer("Дата открыта.")


@router.message(Command("cancel_booking"))
async def cancel_booking(m: Message, command: CommandObject):
    if not (command.args or "").strip().isdigit():
        return await m.answer("Формат: /cancel_booking 12")
    b = await db.fetchone("SELECT * FROM bookings WHERE id=? AND status!='cancelled'", (int(command.args),))
    if not b:
        return await m.answer("Запись не найдена.")
    await db.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (b["id"],))
    try:
        await m.bot.send_message(b["tg_id"], f"К сожалению, ваша запись на {fmt_dt(b['start_at'])} "
                                             "отменена преподавателем. Пожалуйста, выберите другое время.")
    except Exception:
        pass
    await m.answer("Запись отменена, ученик уведомлён.")


@router.message(Command("setwelcome"))
async def setwelcome(m: Message, command: CommandObject):
    await db.set_setting("welcome", command.args or ""); await m.answer("Готово.")


@router.message(Command("setcontacts"))
async def setcontacts(m: Message, command: CommandObject):
    await db.set_setting("contacts", command.args or ""); await m.answer("Готово.")


@router.message(Command("setabout"))
async def setabout(m: Message, command: CommandObject):
    text = (command.args or "").strip()
    if not text:
        return await m.answer("Формат: /setabout Ваш стаж, образование и другая информация.")
    await db.set_setting("about", text)
    await m.answer("Информация о преподавателе обновлена.")


@router.message(Command("setoffers"))
async def setoffers(m: Message, command: CommandObject):
    text = (command.args or "").strip()
    if not text:
        return await m.answer("Формат: /setoffers Текст акции или специального предложения.")
    await db.set_setting("offers", text)
    await m.answer("Информация об акциях обновлена.")


@router.message(Command("setcurrency"))
async def setcurrency(m: Message, command: CommandObject):
    await db.set_setting("currency", command.args or "₽"); await m.answer("Готово.")


@router.message(Command("setportfolio"))
async def setportfolio(m: Message, command: CommandObject):
    url = (command.args or "").strip()
    await db.set_setting("portfolio_url", "" if url == "-" else url); await m.answer("Готово.")


@router.message(Command("clearphotos"))
async def clearphotos(m: Message):
    await db.execute("DELETE FROM portfolio"); await m.answer("Фото выступлений удалены.")


@router.message(F.photo, F.caption.lower() == "выступление")
async def add_photo(m: Message):
    await db.execute("INSERT INTO portfolio(file_id) VALUES (?)", (m.photo[-1].file_id,))
    await m.answer("Фото добавлено в выступления.")
