"""
Pure report computations for the teacher dashboard (ADR-015). No DB.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
LOW_SCORE_THRESHOLD = 40.0      # % — below this a student "needs attention"
MAX_ATTENTION = 10
MAX_IMPROVED = 5


def week_bounds(week_start: date | None, today: date | None = None):
    """Monday-based IST week. Returns (monday, sunday, prev_start, start, end) —
    the last three as aware datetimes for timestamptz comparisons."""
    today = today or datetime.now(IST).date()
    anchor = week_start or today
    monday = anchor - timedelta(days=anchor.weekday())
    start = datetime.combine(monday, time.min, tzinfo=IST)
    return monday, monday + timedelta(days=6), start - timedelta(days=7), start, start + timedelta(days=7)


def _f(v) -> float | None:
    return None if v is None else round(float(v), 1)


def _weighted_avg(rows, count_key: str, avg_key: str) -> float | None:
    n = sum(int(r[count_key] or 0) for r in rows)
    if not n:
        return None
    total = sum(float(r[avg_key] or 0) * int(r[count_key] or 0) for r in rows)
    return round(total / n, 1)


def build_weekly_summary(student_rows: list[dict]) -> dict:
    """Batch-level numbers + attention / improvement lists from per-student stats."""
    attention, improved = [], []
    for r in student_rows:
        n_this = int(r["tests_this_week"] or 0)
        avg_this = _f(r["avg_this_week"])
        avg_last = _f(r["avg_last_week"])
        base = {"user_id": r["user_id"], "full_name": r["full_name"], "roll_number": r["roll_number"]}
        if n_this == 0:
            attention.append({**base, "tests_this_week": 0, "avg_percentage": None, "reason": "inactive"})
        elif avg_this is not None and avg_this < LOW_SCORE_THRESHOLD:
            attention.append({**base, "tests_this_week": n_this, "avg_percentage": avg_this, "reason": "low_score"})
        if avg_this is not None and avg_last is not None and avg_this > avg_last:
            improved.append({**base, "avg_this_week": avg_this, "avg_last_week": avg_last,
                             "delta": round(avg_this - avg_last, 1)})

    # Low scorers first (lowest score first), then students who didn't test.
    attention.sort(key=lambda a: (a["reason"] != "low_score", a["avg_percentage"] or 0, a["roll_number"]))
    improved.sort(key=lambda i: -i["delta"])

    return {
        "student_count": len(student_rows),
        "active_students": sum(1 for r in student_rows if int(r["tests_this_week"] or 0) > 0),
        "tests_taken": sum(int(r["tests_this_week"] or 0) for r in student_rows),
        "avg_percentage": _weighted_avg(student_rows, "tests_this_week", "avg_this_week"),
        "prev_avg_percentage": _weighted_avg(student_rows, "tests_last_week", "avg_last_week"),
        "needs_attention": attention[:MAX_ATTENTION],
        "most_improved": improved[:MAX_IMPROVED],
    }
