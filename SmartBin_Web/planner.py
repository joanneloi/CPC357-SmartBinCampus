from datetime import datetime, timedelta, timezone

import streamlit as st

from SmartBin_Web.analytics import segment, forecast, full_time
from SmartBin_Web.schedule import MODES, build_schedule

MYT = timezone(timedelta(hours=8))


def real_bin(rows):
    b = {
        "Bin": "BIN001",
        "Location": "Cafeteria",
        "Source": "Physical",
        "fill": None,
        "eta": None,
        "Priority": "Unknown",
        "Note": "No data"
    }

    if not rows:
        return b

    latest = rows[-1]

    if (datetime.now(timezone.utc) - latest["t"]).total_seconds() > 90:
        return dict(b, Note="Stale data")

    if not latest["valid"]:
        return dict(b, Note="Sensor error")

    _, cycle, pending = segment(rows)
    p = forecast(cycle, pending)

    return dict(
        b,
        fill=latest["fill"],
        eta=p["eta"],
        start=latest["t"],
        Priority=p["priority"],
        Note=p["reason"]
    )


def show_planner(rows, next_round, action):

    mode = st.session_state.get("mode", list(MODES)[0])
    now = datetime.now(timezone.utc)

    bins = [
        real_bin(rows),
        {
            "Bin": "BIN002",
            "Location": "Library",
            "Source": "SIMULATED",
            "fill": 75,
            "eta": 3.0,
            "Priority": "Medium",
            "Note": "Fixed example"
        },
        {
            "Bin": "BIN003",
            "Location": "Lecture hall",
            "Source": "SIMULATED",
            "fill": 40,
            "eta": 10.0,
            "Priority": "Low",
            "Note": "Fixed example"
        }
    ]

    # --------------------------------------------------
    # 1. Collection recommendation
    # --------------------------------------------------

    st.subheader("Collection recommendation")

    real = bins[0]

    if action == "Collect now":
        st.error("Collect BIN001 immediately. The bin has reached its critical fill level.")

    elif action == "Collection overdue":
        st.error("Collection overdue. Please check BIN001 and confirm whether collection is required.")

    elif action == "Early collection needed":
        st.warning("Early collection recommended. The bin may reach 90% before the next scheduled round.")

    elif action == "Check bin":
        st.warning("Device data is unavailable or outdated. Check the bin before making a collection decision.")

    elif action == "Can skip this round":
        st.success("BIN001 may skip the next collection round based on its current condition.")

    else:
        st.info("BIN001 is expected to be collected at the next scheduled round.")

    # --------------------------------------------------
    # 2. Real bin overview
    # --------------------------------------------------

    st.subheader("Physical bin status")

    a, b, c, d = st.columns(4)

    a.metric(
        "Current fill",
        "Unavailable" if real["fill"] is None else f"{real['fill']:.0f}%"
    )

    b.metric(
        "Expected full (90%)",
        full_time(real["eta"], real.get("start", now))
        if real["eta"] is not None else "Unavailable"
    )

    c.metric("Priority", real["Priority"])

    d.metric("Collection mode", mode)

    st.caption(f"BIN001 · Cafeteria · {real['Note']}")

    # --------------------------------------------------
    # 3. Upcoming collection schedule
    # --------------------------------------------------

    st.divider()
    st.subheader("Upcoming collection schedule")

    schedule_data = build_schedule(
        mode=mode,
        rows=rows,
        eta=real["eta"],
        forecast_time=real.get("start"),
        now=now,
        lookahead=5,
        events=segment(rows)[0]
    )

    if schedule_data:
        display_schedule = [
            {
                "Collection time": item["time"].astimezone(MYT).strftime(
                    "%d %b %Y, %I:%M %p"
                ),
                "Status": item["status"],
                "Fill at round": (
                    "Unavailable"
                    if item["fill"] is None
                    else f"{item['fill']:.0f}%"
                ),
                "Time difference": (
                    f"{abs(item['remaining']):.0f} min ago"
                    if item["remaining"] < 0
                    else f"In {item['remaining']:.0f} min"
                ),
                "Reason": item["reason"]
            }
            for item in schedule_data
        ]

        st.dataframe(
            display_schedule,
            hide_index=True,
            use_container_width=True
        )
    else:
        st.info("No collection rounds available.")

    st.caption(
        "The schedule displays the next five rounds. "
        "Predictions are based on the latest available sensor data."
    )

    # --------------------------------------------------
    # 4. Collection order
    # --------------------------------------------------

    st.divider()
    st.subheader("Collection order")

    for b in bins[1:]:
        full_at = now + timedelta(minutes=b["eta"])

        b["Action"] = (
            "Early collection needed"
            if full_at < next_round
            else "Collect at next round"
        )

    bins[0]["Action"] = action

    ranked = [b for b in bins if b["eta"] is not None]
    others = [b for b in bins if b["eta"] is None]

    ranked.sort(
        key=lambda b: (
            b["Priority"] != "Critical",
            b["eta"],
            -(b["fill"] or 0),
            b["Bin"]
        )
    )

    def display_table(items):
        st.dataframe(
            [
                {
                    "Bin": b["Bin"],
                    "Location": b["Location"],
                    "Source": b["Source"],
                    "Fill %": (
                        None if b["fill"] is None
                        else round(b["fill"])
                    ),
                    "Expected full": (
                        full_time(b["eta"], b.get("start", now))
                        if b["eta"] is not None
                        else "Unavailable"
                    ),
                    "Priority": b["Priority"],
                    "Action": b["Action"],
                    "Status": b["Note"]
                }
                for b in items
            ],
            hide_index=True,
            use_container_width=True
        )

    display_table(ranked)

    if others:
        st.subheader("Bins requiring monitoring")
        display_table(others)

    st.caption(
        "Only BIN001 is connected to physical hardware. "
        "BIN002 and BIN003 are simulated examples."
    )
