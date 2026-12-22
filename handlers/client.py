from datetime import date

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, InlineKeyboardButton as B, InlineKeyboardMarkup as KB,
                           InputMediaPhoto, KeyboardButton, Message, ReplyKeyboardMarkup,
                           ReplyKeyboardRemove)

import db
import keyboards as kb
import slots
from utils import esc, fmt_dt, notify_admins

router = Router()


class Form(StatesGroup):
    phone = State()


async def edit(cb: CallbackQuery, text: str, markup=None):
    try:
        await cb.message.edit_text(text, reply_markup=markup)
    except TelegramBadRequest:
        await cb.message.answer(text, reply_markup=markup)


# ---------- старт и меню ----------
@router.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    await db.execute(
        "INSERT INTO clients(tg_id, name) VALUES (?,?) "
        "ON CONFLICT(tg_id) DO UPDATE SET name=excluded.name",
        (m.from_user.id, m.from_user.full_name),
    )
    await m.answer(await db.get_setting("welcome"), reply_markup=kb.main_menu())


@router.callback_query(F.data == "menu")
async def menu(cb: CallbackQuery):
    await edit(cb, await db.get_setting("welcome"), kb.main_menu())
    await cb.answer()


@router.callback_query(F.data == "noop")
async def noop(cb: CallbackQuery):
    await cb.answer()


# ---------- прайс / портфолио / контакты ----------
@router.callback_query(F.data == "price")
async def price(cb: CallbackQuery):
    cur = await db.get_setting("currency")
    svcs = await db.fetch("SELECT * FROM services WHERE active=1 ORDER BY id")
    if svcs:
        lines = [f"• {esc(s['name'])} — {s['price']} {cur} ({s['duration']} мин)" for s in svcs]
        text = "💰 <b>Стоимость уроков</b>\n\n" + "\n".join(lines)
    else:
        text = "Цены скоро появятся."
    await edit(cb, text, kb.back_menu())
    await cb.answer()


@router.callback_query(F.data == "portfolio")
async def portfolio(cb: CallbackQuery):
    photos = await db.fetch("SELECT file_id FROM portfolio ORDER BY id DESC LIMIT 10")
    if len(photos) == 1:
        await cb.message.answer_photo(photos[0]["file_id"])
    elif photos:
        await cb.message.answer_media_group([InputMediaPhoto(media=p["file_id"]) for p in photos])
    rows = []
    url = await db.get_setting("portfolio_url")
    if url:
        rows.append([B(text="🔗 Больше выступлений", url=url)])
    rows.append([B(text="⬅️ В меню", callback_data="menu")])
    await cb.message.answer("🎬 Наши выступления" if photos else "Фото с выступлений скоро появятся.",
                            reply_markup=KB(inline_keyboard=rows))
    await cb.answer()


@router.callback_query(F.data == "contacts")
async def contacts(cb: CallbackQuery):
    await edit(cb, await db.get_setting("contacts"), kb.back_menu())
    await cb.answer()


@router.callback_query(F.data == "about")
async def about(cb: CallbackQuery):
    await edit(cb, "<b>Обо мне</b>\n\n" + esc(await db.get_setting("about")), kb.back_menu())
    await cb.answer()


@router.callback_query(F.data == "offers")
async def offers(cb: CallbackQuery):
    await edit(cb, "<b>Выгодно сейчас</b>\n\n" + esc(await db.get_setting("offers")), kb.back_menu())
    await cb.answer()


# ---------- запись ----------
@router.callback_query(F.data == "book")
async def book(cb: CallbackQuery):
    cur = await db.get_setting("currency")
    svcs = await db.fetch("SELECT * FROM services WHERE active=1 ORDER BY id")
    if not svcs:
        await edit(cb, "Уроки пока не добавлены.", kb.back_menu())
        return await cb.answer()
    rows = [[B(text=f"{s['name']} — {s['price']} {cur}", callback_data=f"svc:{s['id']}")] for s in svcs]
    rows.append([B(text="⬅️ В меню", callback_data="menu")])
    await edit(cb, "Выберите урок:", KB(inline_keyboard=rows))
    await cb.answer()


@router.callback_query(F.data.startswith("svc:"))
async def choose_service(cb: CallbackQuery):
    sid = int(cb.data.split(":")[1])
    svc = await db.fetchone("SELECT * FROM services WHERE id=?", (sid,))
    today = slots.now_local().date()
    markup = await kb.calendar_kb(sid, svc["duration"], today.year, today.month)
    await edit(cb, f"<b>{esc(svc['name'])}</b>\nВыберите день (✖ — нет свободного времени):", markup)
    await cb.answer()


@router.callback_query(F.data.startswith("cal:"))
async def switch_month(cb: CallbackQuery):
    _, sid, ym = cb.data.split(":")
    year, month = map(int, ym.split("-"))
    svc = await db.fetchone("SELECT * FROM services WHERE id=?", (int(sid),))
    await cb.message.edit_reply_markup(
        reply_markup=await kb.calendar_kb(int(sid), svc["duration"], year, month))
    await cb.answer()


@router.callback_query(F.data.startswith("day:"))
async def choose_day(cb: CallbackQuery):
    _, sid, day = cb.data.split(":")
    svc = await db.fetchone("SELECT * FROM services WHERE id=?", (int(sid),))
    free = await slots.day_slots(date.fromisoformat(day), svc["duration"])
    if not free:
        return await cb.answer("На этот день свободного времени нет", show_alert=True)
    await edit(cb, f"{date.fromisoformat(day):%d.%m.%Y}\nВыберите время:", kb.times_kb(int(sid), day, free))
    await cb.answer()


async def confirm_screen(sid: int, day: str, hhmm: str):
    svc = await db.fetchone("SELECT * FROM services WHERE id=?", (sid,))
    cur = await db.get_setting("currency")
    t = f"{hhmm[:2]}:{hhmm[2:]}"
    text = (f"Проверьте запись:\n\n<b>{esc(svc['name'])}</b>\n"
            f"📅 {fmt_dt(f'{day} {t}')}\n⏱ {svc['duration']} мин\n💰 {svc['price']} {cur}")
    markup = KB(inline_keyboard=[
        [B(text="✅ Подтвердить", callback_data=f"ok:{sid}:{day}:{hhmm}")],
        [B(text="⬅️ Выбрать другое время", callback_data=f"day:{sid}:{day}")],
    ])
    return text, markup


@router.callback_query(F.data.startswith("time:"))
async def choose_time(cb: CallbackQuery, state: FSMContext):
    _, sid, day, hhmm = cb.data.split(":")
    client = await db.fetchone("SELECT phone FROM clients WHERE tg_id=?", (cb.from_user.id,))
    if not client or not client["phone"]:
        await state.set_state(Form.phone)
        await state.update_data(pending=f"{sid}:{day}:{hhmm}")
        reply = ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="📱 Отправить номер", request_contact=True)],
                      [KeyboardButton(text="Пропустить")]],
            resize_keyboard=True, one_time_keyboard=True)
        await cb.message.answer("Оставьте номер телефона для связи (можно написать текстом):",
                                reply_markup=reply)
    else:
        text, markup = await confirm_screen(int(sid), day, hhmm)
        await edit(cb, text, markup)
    await cb.answer()


@router.message(Form.phone)
async def got_phone(m: Message, state: FSMContext):
    phone = m.contact.phone_number if m.contact else (m.text or "").strip()
    if phone.lower() == "пропустить" or not phone:
        phone = "-"
    data = await state.get_data()
    await state.clear()
    await db.execute("UPDATE clients SET phone=? WHERE tg_id=?", (phone, m.from_user.id))
    await m.answer("Спасибо!", reply_markup=ReplyKeyboardRemove())
    sid, day, hhmm = data["pending"].split(":")
    text, markup = await confirm_screen(int(sid), day, hhmm)
    await m.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("ok:"))
async def finalize(cb: CallbackQuery):
    _, sid, day, hhmm = cb.data.split(":")
    t = f"{hhmm[:2]}:{hhmm[2:]}"
    bid = await slots.create_booking(cb.from_user.id, int(sid), date.fromisoformat(day), t)
    if not bid:
        await edit(cb, "😔 Это время только что заняли. Выберите другое.",
                   KB(inline_keyboard=[[B(text="📅 Выбрать заново", callback_data=f"svc:{sid}")]]))
        return await cb.answer()
    svc = await db.fetchone("SELECT name FROM services WHERE id=?", (int(sid),))
    client = await db.fetchone("SELECT * FROM clients WHERE tg_id=?", (cb.from_user.id,))
    when = fmt_dt(f"{day} {t}")
    await edit(cb, f"✅ Вы записаны!\n\n<b>{esc(svc['name'])}</b>\n📅 {when}\n\n"
                   "Мы напомним о записи за сутки и за 2 часа.", kb.back_menu())
    await notify_admins(cb.bot, f"🆕 Новая запись #{bid}\n{esc(svc['name'])}\n{when}\n"
                                f"Ученик: {esc(client['name'])}, {esc(client['phone'])}")
    await cb.answer()


# ---------- мои записи / отмена / подтверждение ----------
@router.callback_query(F.data == "my")
async def my_bookings(cb: CallbackQuery):
    rows = await db.fetch(
        "SELECT b.id, b.start_at, b.status, s.name FROM bookings b JOIN services s ON s.id=b.service_id "
        "WHERE b.tg_id=? AND b.status IN ('active','confirmed') AND b.start_at>? ORDER BY b.start_at",
        (cb.from_user.id, slots.now_local().strftime("%Y-%m-%d %H:%M")))
    if not rows:
        await edit(cb, "У вас нет предстоящих записей.", kb.back_menu())
        return await cb.answer()
    lines, buttons = [], []
    for r in rows:
        mark = "✅" if r["status"] == "confirmed" else "🕒"
        lines.append(f"{mark} {esc(r['name'])} — {fmt_dt(r['start_at'])}")
        buttons.append([B(text=f"❌ Отменить {r['start_at'][5:]}", callback_data=f"cancel:{r['id']}")])
    buttons.append([B(text="⬅️ В меню", callback_data="menu")])
    await edit(cb, "📋 <b>Ваши записи</b>\n\n" + "\n".join(lines), KB(inline_keyboard=buttons))
    await cb.answer()


@router.callback_query(F.data.startswith("cancel:"))
async def cancel(cb: CallbackQuery):
    bid = int(cb.data.split(":")[1])
    b = await db.fetchone(
        "SELECT b.*, s.name FROM bookings b JOIN services s ON s.id=b.service_id "
        "WHERE b.id=? AND b.tg_id=?", (bid, cb.from_user.id))
    if not b or b["status"] == "cancelled":
        await edit(cb, "Запись уже отменена.", kb.back_menu())
        return await cb.answer()
    await db.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (bid,))
    await edit(cb, "Запись отменена. Будем рады видеть вас снова!",
               KB(inline_keyboard=[[B(text="📅 Записаться заново", callback_data="book")]]))
    await notify_admins(cb.bot, f"❌ Ученик отменил запись #{bid}\n{esc(b['name'])}, {fmt_dt(b['start_at'])}")
    await cb.answer()


@router.callback_query(F.data.startswith("confirm:"))
async def confirm(cb: CallbackQuery):
    bid = int(cb.data.split(":")[1])
    b = await db.fetchone("SELECT * FROM bookings WHERE id=? AND tg_id=? AND status='active'",
                          (bid, cb.from_user.id))
    if b:
        await db.execute("UPDATE bookings SET status='confirmed' WHERE id=?", (bid,))
        await notify_admins(cb.bot, f"✅ Ученик подтвердил запись #{bid} ({fmt_dt(b['start_at'])})")
    await edit(cb, "Спасибо, ждём вас! 💖")
    await cb.answer()
