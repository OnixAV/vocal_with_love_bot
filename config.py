import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.environ["BOT_TOKEN"]
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
TZ_NAME = os.getenv("TZ_NAME", "Europe/Moscow")
DB_PATH = os.getenv("DB_PATH", "vocal.db")

SLOT_STEP_MIN = 30        # шаг сетки времени
MIN_NOTICE_HOURS = 2      # нельзя записаться ближе чем за N часов
HORIZON_DAYS = 60         # запись открыта на N дней вперёд
