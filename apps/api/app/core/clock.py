"""Data/hora "do negócio" (APP_TIMEZONE). O servidor roda em UTC; "hoje" é o de Patos de Minas."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.core.config import get_settings


def business_tz() -> ZoneInfo:
    return ZoneInfo(get_settings().app_timezone)


def now_local() -> datetime:
    return datetime.now(UTC).astimezone(business_tz())


def today_local() -> date:
    return now_local().date()
