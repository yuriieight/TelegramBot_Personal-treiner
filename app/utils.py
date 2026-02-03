import re
import calendar as pycal
from datetime import datetime, date
from typing import Optional, Set

DOW_NAMES = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Нд"]

def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds")

def safe_text(s: str, limit: int = 120) -> str:
    s = (s or "").strip()
    s = re.sub(r"\s+", " ", s)
    return s[:limit]

def parse_date(s: str) -> Optional[date]:
    s = (s or "").strip()
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None

def month_calendar_with_marks(year: int, month: int, workout_days: Set[int]) -> str:
    cal = pycal.monthcalendar(year, month)
    header = f"{month:02d}.{year} (Пн..Нд)"
    lines = [header, "Пн Вт Ср Чт Пт Сб Нд"]
    for week in cal:
        parts = []
        for d in week:
            if d == 0:
                parts.append("  ")
            else:
                mark = "•" if d in workout_days else " "
                parts.append(f"{d:02d}{mark}")
        lines.append(" ".join(parts))
    return "\n".join(lines)
