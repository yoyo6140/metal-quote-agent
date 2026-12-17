from datetime import date, datetime
from zoneinfo import ZoneInfo

from ..config import settings


def today_tw() -> date:
    return datetime.now(ZoneInfo(settings.timezone)).date()
