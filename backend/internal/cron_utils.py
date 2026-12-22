from __future__ import annotations

from datetime import datetime, timedelta, timezone


def _parse_field(expr: str, min_val: int, max_val: int) -> set[int]:
    """Parse a single standard 5-field cron component (supports *, */step, a, a-b, a-b/step, comma lists)."""
    values: set[int] = set()
    for part in expr.split(","):
        part = part.strip()
        if not part:
            raise ValueError(f"Empty cron field segment in '{expr}'")

        step = 1
        if "/" in part:
            base, step_str = part.split("/", 1)
            step = int(step_str)
            if step <= 0:
                raise ValueError(f"Cron step must be > 0 in '{part}'")
        else:
            base = part

        if base == "*":
            start, end = min_val, max_val
        elif "-" in base:
            s_str, e_str = base.split("-", 1)
            start, end = int(s_str), int(e_str)
            if start < min_val or end > max_val or start > end:
                raise ValueError(f"Cron range '{base}' out of bounds [{min_val}, {max_val}]")
        else:
            val = int(base)
            if val < min_val or val > max_val:
                raise ValueError(f"Cron value {val} out of bounds [{min_val}, {max_val}]")
            if "/" in part:
                start, end = val, max_val
            else:
                values.add(val)
                continue

        values.update(range(start, end + 1, step))
    return values


def validate_cron_expression(cron_expr: str) -> tuple[set[int], set[int], set[int], set[int], set[int]]:
    """Validate and parse a 5-field cron expression: minute hour day_of_month month day_of_week."""
    fields = cron_expr.strip().split()
    if len(fields) != 5:
        raise ValueError("Cron expression must have exactly 5 fields: 'min hour dom month dow'")
    minutes = _parse_field(fields[0], 0, 59)
    hours = _parse_field(fields[1], 0, 23)
    doms = _parse_field(fields[2], 1, 31)
    months = _parse_field(fields[3], 1, 12)
    dows = _parse_field(fields[4], 0, 6)  # 0=Sunday .. 6=Saturday
    return minutes, hours, doms, months, dows


def next_cron_run(cron_expr: str, after: datetime | None = None) -> datetime:
    """Compute the next UTC execution datetime strictly after `after` matching `cron_expr`."""
    minutes, hours, doms, months, dows = validate_cron_expression(cron_expr)
    ref = (after or datetime.now(timezone.utc)).astimezone(timezone.utc)
    candidate = ref.replace(second=0, microsecond=0) + timedelta(minutes=1)

    # Search up to 366 days ahead (527,040 minutes)
    for _ in range(527040):
        # Python weekday(): Monday=0..Sunday=6 -> cron dow: Sunday=0..Saturday=6
        cron_dow = (candidate.weekday() + 1) % 7
        if (
            candidate.month in months
            and candidate.day in doms
            and cron_dow in dows
            and candidate.hour in hours
            and candidate.minute in minutes
        ):
            return candidate
        candidate += timedelta(minutes=1)

    raise ValueError(f"Could not find next occurrence within 1 year for cron '{cron_expr}'")
