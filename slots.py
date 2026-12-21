"""Вся логика свободных слотов и создания записи."""
import asyncio
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import db
from config import HORIZON_DAYS, MIN_NOTICE_HOURS, SLOT_STEP_MIN, TZ_NAME
from utils import FMT, parse_dt

_lock = asyncio.Lock()


def now_local() -> datetime:
    return datetime.now(ZoneInfo(TZ_NAME)).replace(tzinfo=None)


async def day_slots(day: date, duration: int) -> list[str]:
    """Список свободных стартов 'HH:MM' на день для услуги длительностью duration минут."""
    now = now_local()
    if day < now.date() or day > now.date() + timedelta(days=HORIZON_DAYS):
        return []
    if await db.fetchone("SELECT 1 FROM days_off WHERE date=?", (day.isoformat(),)):
        return []
    row = await db.fetchone("SELECT * FROM work_schedule WHERE weekday=?", (day.weekday(),))
    if not row or row["is_off"]:
        return []

    open_dt = parse_dt(f"{day.isoformat()} {row['open_t']}")
    close_dt = parse_dt(f"{day.isoformat()} {row['close_t']}")
    busy = [
        (parse_dt(r["start_at"]), parse_dt(r["end_at"]))
        for r in await db.fetch(
            "SELECT start_at, end_at FROM bookings WHERE status IN ('active','confirmed') "
            "AND start_at < ? AND end_at > ?",
            (close_dt.strftime(FMT), open_dt.strftime(FMT)),
        )
    ]
    earliest = now + timedelta(hours=MIN_NOTICE_HOURS)
    dur = timedelta(minutes=duration)
    step = timedelta(minutes=SLOT_STEP_MIN)

    result, t = [], open_dt
    while t + dur <= close_dt:
        if t >= earliest and all(t + dur <= bs or t >= be for bs, be in busy):
            result.append(t.strftime("%H:%M"))
        t += step
    return result


async def create_booking(tg_id: int, service_id: int, day: date, hhmm: str):
    """Возвращает id записи или None, если слот уже занят."""
    async with _lock:  # защита от двойной записи на один слот
        svc = await db.fetchone("SELECT * FROM services WHERE id=? AND active=1", (service_id,))
        if not svc or hhmm not in await day_slots(day, svc["duration"]):
            return None
        start = parse_dt(f"{day.isoformat()} {hhmm}")
        end = start + timedelta(minutes=svc["duration"])
        delta = start - now_local()
        return await db.execute(
            "INSERT INTO bookings(tg_id, service_id, start_at, end_at, reminded_24h, reminded_2h) "
            "VALUES (?,?,?,?,?,?)",
            (
                tg_id, service_id, start.strftime(FMT), end.strftime(FMT),
                1 if delta <= timedelta(hours=24) else 0,  # записались поздно - напоминание пропускаем
                1 if delta <= timedelta(hours=2) else 0,
            ),
        )
