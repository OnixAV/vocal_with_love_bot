import aiosqlite
from config import DB_PATH

_db: aiosqlite.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, price INTEGER NOT NULL, duration INTEGER NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS work_schedule (
    weekday INTEGER PRIMARY KEY,            -- 0 = Пн ... 6 = Вс
    open_t TEXT NOT NULL, close_t TEXT NOT NULL, is_off INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS days_off (date TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS clients (
    tg_id INTEGER PRIMARY KEY, name TEXT, phone TEXT
);
CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id INTEGER NOT NULL, service_id INTEGER NOT NULL,
    start_at TEXT NOT NULL, end_at TEXT NOT NULL,   -- 'YYYY-MM-DD HH:MM', локальное время салона
    status TEXT NOT NULL DEFAULT 'active',          -- active | confirmed | cancelled
    reminded_24h INTEGER NOT NULL DEFAULT 0,
    reminded_2h INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_bookings_start ON bookings(start_at);
CREATE TABLE IF NOT EXISTS portfolio (
    id INTEGER PRIMARY KEY AUTOINCREMENT, file_id TEXT NOT NULL
);
"""

DEFAULT_SETTINGS = {
    "welcome": "Здравствуйте! 🎤 Здесь можно записаться на урок вокала, посмотреть цены и фото с выступлений.",
    "contacts": "📍 Адрес: уточните у преподавателя\n📞 Телефон: —",
    "currency": "₽",
    "portfolio_url": "",
    "about": "Информация о преподавателе скоро появится.",
    "offers": "Сейчас активных акций и специальных предложений нет.",
}


async def init():
    global _db
    _db = await aiosqlite.connect(DB_PATH)
    _db.row_factory = aiosqlite.Row
    await _db.executescript(SCHEMA)
    for wd in range(7):  # Пн-Сб 10-19, Вс выходной
        await _db.execute(
            "INSERT OR IGNORE INTO work_schedule VALUES (?,?,?,?)",
            (wd, "10:00", "19:00", 1 if wd == 6 else 0),
        )
    # примеры уроков: добавляются только в пустую базу
    if not await fetchone("SELECT 1 FROM services LIMIT 1"):
        await _db.executemany(
            "INSERT INTO services(name, price, duration) VALUES (?,?,?)",
            [("Пробный урок", 1000, 30), ("Индивидуальный урок", 2000, 60),
             ("Интенсив", 2800, 90)])
    for k, v in DEFAULT_SETTINGS.items():
        await _db.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", (k, v))
    await _db.commit()


async def fetch(sql, args=()):
    async with _db.execute(sql, args) as cur:
        return await cur.fetchall()


async def fetchone(sql, args=()):
    async with _db.execute(sql, args) as cur:
        return await cur.fetchone()


async def execute(sql, args=()):
    cur = await _db.execute(sql, args)
    await _db.commit()
    return cur.lastrowid


async def get_setting(key):
    row = await fetchone("SELECT value FROM settings WHERE key=?", (key,))
    return row["value"] if row else ""


async def set_setting(key, value):
    await execute(
        "INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
