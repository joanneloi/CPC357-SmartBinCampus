
"""
Collection scheduling and recommendation engine for BIN001.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

MYT = timezone(timedelta(hours=8))
LOG = Path(__file__).with_name("collections.json")

# Collection interval and grace period (minutes)
MODES = {
    "Lab: every 5 min": (5, 2),
    "Lab: every 10 min": (10, 3),
    "Daily: 9am, 1pm, 5pm": ([9, 13, 17], 30)
}

SKIP_BELOW = 20

# Maximum age of a sensor reading used to evaluate a past round.
SENSOR_FRESHNESS = timedelta(minutes=15)


def to_utc(value):
    """Convert a datetime to timezone-aware UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=MYT)
    return value.astimezone(timezone.utc)


def rounds(mode, now):
    """Generate scheduled collection times around the current date."""
    every, grace_minutes = MODES[mode]

    now = to_utc(now)
    day = now.astimezone(MYT).replace(
        hour=0, minute=0, second=0, microsecond=0
    )

    schedule = []

    for d in (-2, -1, 0, 1, 2):
        start = day + timedelta(days=d)

        if isinstance(every, int):
            schedule.extend(
                start + timedelta(minutes=m)
                for m in range(0, 1440, every)
            )
        else:
            schedule.extend(
                start + timedelta(hours=h)
                for h in every
            )

    return schedule, timedelta(minutes=grace_minutes)

def collection_records():
    """Return collection records, supporting the old timestamp-only format."""
    try:
        values = json.loads(LOG.read_text())
    except (OSError, ValueError, TypeError):
        return []

    records = []

    for item in values:
        # Backward compatibility with the old collections.json format.
        if isinstance(item, str):
            try:
                collected_at = to_utc(
                    datetime.fromisoformat(item.replace("Z", "+00:00"))
                )
                records.append({
                    "bin_id": "BIN001",
                    "collected_at": collected_at.isoformat(),
                    "fill_before": None,
                    "fill_after": None,
                    "scheduled_round": None,
                    "status": "Completed"
                })
            except (ValueError, TypeError):
                continue

        elif isinstance(item, dict) and item.get("collected_at"):
            try:
                record = dict(item)
                record["collected_at"] = to_utc(
                    datetime.fromisoformat(
                        record["collected_at"].replace("Z", "+00:00")
                    )
                ).isoformat()
                records.append(record)
            except (ValueError, TypeError, AttributeError):
                continue

    return records


def marked():
    """Return cleaner-confirmed collection timestamps."""
    return [
        to_utc(datetime.fromisoformat(record["collected_at"]))
        for record in collection_records()
    ]


def mark_collected(fill_before=None, bin_id="BIN001"):
    """Record a cleaner-confirmed collection."""
    records = collection_records()

    record = {
        "bin_id": bin_id,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "fill_before": (
            round(float(fill_before), 1)
            if fill_before is not None else None
        ),
        "fill_after": None,
        "scheduled_round": None,
        "status": "Completed"
    }

    records.append(record)

    LOG.write_text(
        json.dumps(records[-100:], indent=4)
    )

def latest_reading_at(rows, scheduled_time, freshness):
    """
    Find the latest sensor reading at or before a scheduled round.

    Do not use an older valid reading if the latest reading
    at that time was invalid.
    """
    candidates = [
        r for r in rows
        if r["t"] <= scheduled_time
    ]

    if not candidates:
        return None

    reading = candidates[-1]

    if scheduled_time - reading["t"] > freshness:
        return None

    if not reading["valid"]:
        return None

    return reading


def build_schedule(mode, rows, eta=None, forecast_time=None,
                   now=None, lookahead=5):
    """
    Evaluate past and upcoming collection rounds.

    Returns a list of dictionaries containing:
    time, status, reason, fill and remaining minutes.
    """
    now = to_utc(now or datetime.now(timezone.utc))

    times, grace = rounds(mode, now)

    interval = MODES[mode][0]

    if isinstance(interval, int):
        freshness = max(
            SENSOR_FRESHNESS,
            timedelta(minutes=interval * 2)
        )
        lead_minutes = max(2, min(10, interval))
    else:
        freshness = timedelta(minutes=30)
        lead_minutes = 60

    # Include the last three rounds and next several rounds.
    past = [t for t in times if t <= now][-3:]
    future = [t for t in times if t > now][:lookahead]

    selected = past + future

    confirmations = marked()

    # Forecast time must correspond to the timestamp of the
    # reading used to calculate the ETA.
    full_at = None

    if eta is not None and forecast_time is not None:
        full_at = (
            to_utc(forecast_time)
            + timedelta(minutes=eta)
        )

    result = []

    for scheduled_time in selected:

        next_times = [t for t in times if t > scheduled_time]

        if not next_times:
            continue

        next_time = next_times[0]

        # A manual confirmation is assigned to one collection
        # round, rather than counting the same confirmation twice.
        confirmation = next(
            (
                t for t in confirmations
                if scheduled_time - grace <= t < next_time - grace
            ),
            None
        )

        fill = None

        if confirmation is not None:
            status = "Completed"
            reason = "Collection confirmed by cleaner."

        elif scheduled_time <= now:

            reading = latest_reading_at(
                rows, scheduled_time, freshness
            )

            if reading is not None:
                fill = reading["fill"]

            if now <= scheduled_time + grace:
                status = "Due"
                reason = "Scheduled collection time has arrived."

            elif reading is None:
                status = "Needs checking"
                reason = (
                    "No sufficiently recent valid sensor reading "
                    "was available near this collection round."
                )

            else:
                # A recent confirmed collection can justify
                # recommending a skip when the bin is nearly empty.
                previous_rounds = [
                    t for t in times if t < scheduled_time
                ]

                previous_time = (
                    previous_rounds[-1]
                    if previous_rounds else scheduled_time - timedelta(days=1)
                )

                recently_collected = any(
                    previous_time - grace <= t < scheduled_time
                    for t in confirmations
                )

                if fill < SKIP_BELOW and recently_collected:
                    status = "Skip recommended"
                    reason = (
                        f"Fill level is below {SKIP_BELOW}% and "
                        "a recent collection was confirmed. "
                        "Skipping still requires operational approval."
                    )
                else:
                    status = "Overdue"
                    reason = (
                        "The scheduled collection was not confirmed "
                        "within the grace period."
                    )

        else:
            remaining = (
                scheduled_time - now
            ).total_seconds() / 60

            if full_at is not None and full_at <= now:
                status = "Collect now"
                reason = "Forecast indicates the bin has reached or passed the 90% threshold."

            elif (
                full_at is not None
                and now < full_at <= scheduled_time
            ):
                status = "Early collection needed"
                reason = (
                    "The bin is predicted to reach 90% "
                    "before this scheduled round."
                )

            elif remaining <= lead_minutes:
                status = "Due soon"
                reason = "The scheduled collection time is approaching."

            else:
                status = "Upcoming"
                reason = "Regular scheduled collection."

        remaining = (
            scheduled_time - now
        ).total_seconds() / 60

        result.append({
            "time": scheduled_time,
            "status": status,
            "reason": reason,
            "fill": fill,
            "remaining": remaining
        })

    return result


def decide(mode, rows, live, p, events, now=None):
    """
    Return (next round time, level, action).
    Preserves the existing main.py interface.
    """
    now = to_utc(now or datetime.now(timezone.utc))

    times, grace = rounds(mode, now)

    future = [t for t in times if t > now]

    if not future:
        raise ValueError("No upcoming collection round found.")

    nxt = future[0]
    after = future[1] if len(future) > 1 else nxt + timedelta(days=1)

    if not live or not rows:
        return nxt, "warning", "Check bin"

    fill = rows[-1]["fill"]

    confirmations = marked()
    last_done = max(confirmations, default=None)

    # Check the most recent scheduled round whose grace period
    # has passed.
    past_due = [
        t for t in times
        if t + grace <= now
    ]

    if past_due:
        due = past_due[-1]

        interval = MODES[mode][0]

        freshness = (
            timedelta(minutes=max(15, interval * 2))
            if isinstance(interval, int)
            else timedelta(minutes=30)
        )

        reading = latest_reading_at(rows, due, freshness)

        if reading is not None:
            needed = reading["fill"] >= SKIP_BELOW

            if needed and (
                last_done is None or last_done < due - grace
            ):
                return nxt, "error", "Collection overdue"

    if fill >= 90:
        return nxt, "error", "Collect now"

    full_at = None

    if p["eta"] is not None:
        full_at = now + timedelta(minutes=p["eta"])

    if full_at is not None and full_at < nxt:
        return nxt, "warning", "Early collection needed"

    # Skip only when a recent cleaner-confirmed collection
    # occurred and the bin remains below the skip threshold.
    future_index = times.index(nxt)

    previous_round = times[max(0, future_index - 2)]

    recent = (
        last_done is not None
        and last_done >= previous_round
    )

    known = p["reason"] not in (
        "Learning",
        "Checking collection"
    )

    if (
        fill < SKIP_BELOW
        and known
        and recent
        and (full_at is None or full_at > after)
    ):
        return nxt, "info", "Can skip this round"

    return nxt, "info", "Collect at next round"
