from datetime import datetime, timedelta, timezone
import plotly.graph_objects as go
import requests
import streamlit as st
from SmartBin_Web.analytics import parse, segment, forecast, full_time
from SmartBin_Web.planner import show_planner
from SmartBin_Web.schedule import (
    MODES,
    decide,
    mark_collected,
    marked,
    build_schedule
)

MYT = timezone(timedelta(hours=8))
OFFLINE_AFTER = 90      # seconds without any message from the board
LID_ALERT_AFTER = 60    # must match the Arduino sketch
st.set_page_config(page_title="SmartBin Campus", layout="wide")
st.title("SmartBin Campus")


def to_time(feed):
    return datetime.fromisoformat(feed["created_at"].replace("Z", "+00:00"))


def is_lid(feed):
    return str(feed.get("field7")) == "1"


def duration(seconds):
    s = int(max(0, seconds))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60} s"
    if s < 86400:
        return f"{s // 3600} h {s % 3600 // 60} min"
    return f"{s // 86400} d {s % 86400 // 3600} h"


def run_start(items, time_of, matches):
    """Time when the latest unbroken run of matching items began."""
    start = None
    for item in reversed(items):
        t = time_of(item)
        if not matches(item) or (start and (start - t).total_seconds() > 60):
            break
        start = t
    return start


def get_status(feeds, rows, error):
    """Return (kind, message). kind is 'live', 'warning' or 'error'."""
    now = datetime.now(timezone.utc)
    if error:
        return "error", f"Cannot reach the cloud ({error}). Showing the last downloaded data."
    if not feeds:
        return "warning", "No data has been received yet. Check the board's power and Wi-Fi."
    latest = feeds[-1]
    age = (now - to_time(latest)).total_seconds()
    if age > OFFLINE_AFTER:
        extra = " The last message said the lid was open." if is_lid(latest) else ""
        return "error", (f"Device offline: no message for {duration(age)}. "
                         f"Check the board's power and Wi-Fi.{extra}")
    if is_lid(latest):
        since = run_start(feeds, to_time, is_lid)
        open_for = (now - since).total_seconds() + LID_ALERT_AFTER
        return "warning", f"Lid open for about {duration(open_for)}. Please close the lid."
    if rows and not rows[-1]["valid"]:
        since = run_start(rows, lambda r: r["t"], lambda r: not r["valid"])
        return "error", (f"Sensor failure: no valid reading for {duration((now - since).total_seconds())}. "
                         "Check the sensor wiring and check that nothing is blocking it.")
    return "live", "Live: the bin is reporting normally."


@st.fragment(run_every="20s")
def main():
    error = None
    try:
        url = f"https://api.thingspeak.com/channels/{st.secrets['channel_id']}/feeds.json"
        r = requests.get(url, params={"api_key": st.secrets["read_key"], "results": 500,
                                      "t": int(datetime.now().timestamp())},
                         timeout=10)
        r.raise_for_status()
        st.session_state["feeds"] = sorted(r.json()["feeds"], key=to_time)
    except Exception as e:
        error = type(e).__name__   # the message could contain the key

    feeds = st.session_state.get("feeds", [])
    rows = parse([f for f in feeds if not is_lid(f)])
    kind, message = get_status(feeds, rows, error)
    {"live": st.success, "warning": st.warning, "error": st.error}[kind](message)

    overview, plan, past = st.tabs(["Overview", "Collection Planner", "Historical Analytics"])
    mode = st.session_state.get("mode", list(MODES)[0])
    events, cycle, pending = segment(rows)
    nxt, level, action = decide(mode, rows, kind == "live" and bool(rows),
                                forecast(cycle, pending), events)
    with overview:
        show = {"error": st.error, "warning": st.warning, "info": st.info}[level]
        show(f"Action: {action}. Next round: {nxt.astimezone(MYT):%H:%M} MYT.")
        latest_fill = (
            rows[-1]["fill"]
            if rows and rows[-1].get("valid")
            else None
        )

        st.button(
            "Mark as collected",
            on_click=mark_collected,
            kwargs={"fill_before": latest_fill},
            disabled=latest_fill is None,
            help="A valid sensor reading is required to record the fill level."
        )
        done = [(e["time"], "detected by sensor") for e in events]
        done += [(t, "marked by cleaner") for t in marked()]
        if done:
            t, how = max(done)
            st.write(f"Last collected: {t.astimezone(MYT):%d %b %H:%M} MYT ({how})")
        else:
            st.write("Last collected: no record yet")
        show_overview(rows, kind == "live")
    with plan:
        show_planner(rows, nxt, action)
    with past:
        show_history(rows)


def show_overview(rows, live):
    valid = [i for i, r in enumerate(rows) if r["valid"]]
    if not valid:
        st.info("No valid reading is available to show yet.")
        return
    good = rows[:valid[-1] + 1]     # everything up to the last valid reading
    last = good[-1]
    events, cycle, pending = segment(good)
    p = forecast(cycle, pending)
    prefix = "" if live else "Last "

    a, b, c, d = st.columns([0.8, 1.9, 1.3, 1.1])
    a.metric(f"{prefix}Fill level", f"{last['fill']:.0f}%")
    b.metric("Expected full (90%)", full_time(p["eta"], last["t"]) if live else "Paused")
    c.metric(f"{prefix}Filling rate", "-" if p["rate"] is None else f"{p['rate']:.1f} pp/min")
    d.metric(f"{prefix}Priority", p["priority"])
    if live:
        st.write(p["reason"])
    else:
        st.write(f"Values are from the last valid reading at "
                 f"{last['t'].astimezone(MYT):%d %b %H:%M:%S} MYT.")

    end = datetime.now(timezone.utc)
    title = "Last 1 hour"
    if last["t"] < end - timedelta(hours=1):
        end = last["t"]
        title = f"Last available hour (ending {end.astimezone(MYT):%d %b %H:%M})"
    times, levels, prev = [], [], None
    for r in rows:
        if r["t"] < end - timedelta(hours=1):
            continue
        if prev and (r["t"] - prev).total_seconds() > 60:
            times.append(prev.astimezone(MYT))   # break the line at a gap
            levels.append(None)
        times.append(r["t"].astimezone(MYT))
        levels.append(r["fill"])
        prev = r["t"]

    fig = go.Figure(go.Scatter(x=times, y=levels, mode="lines+markers", name="Measured"))
    if live and p["eta"]:
        now = last["t"].astimezone(MYT)
        fig.add_scatter(x=[now, now + timedelta(minutes=p["eta"])], y=[last["fill"], 90],
                        name="Forecast", line=dict(dash="dash"))
    fig.add_hline(y=90, line_dash="dot", annotation_text="90% threshold")
    fig.update_layout(title=title, yaxis_title="Fill (%)", yaxis_range=[0, 105], height=350)
    st.plotly_chart(fig)
    st.write(f"Suspected collections in loaded data: {len(events)}")


def show_history(rows):
    st.caption("History for BIN001 (Cafeteria), the only physical bin.")
    choice = st.selectbox("Time range", ["All loaded", "Last 30 minutes", "Last 60 minutes"], index=2)
    if not rows:
        st.info("No readings are available yet.")
        return
    events, _, _ = segment(rows)   # uses all rows, so earlier context is kept
    if choice != "All loaded":
        span = timedelta(minutes=int(choice.split()[1]))
        start = datetime.now(timezone.utc) - span
        if rows[-1]["t"] < start:
            start = rows[-1]["t"] - span
            st.info("No recent readings, so the last available period is shown.")
        elif rows[0]["t"] > start:
            st.info("History is incomplete for this range")
        rows = [r for r in rows if r["t"] >= start]
        events = [e for e in events if e["time"] >= start]

    a, b, c = st.columns(3)
    a.metric("Suspected collections", len(events))
    for col, label, key in ((b, "Avg. fill when collected", "before"),
                            (c, "Avg. fill after emptying", "after")):
        value = sum(e[key] for e in events) / len(events) if events else None
        col.metric(label, "Unavailable" if value is None else f"{value:.0f}%")

    times = [r["t"].astimezone(MYT) for r in rows]
    fig = go.Figure(go.Scatter(x=times, y=[r["fill"] for r in rows],
                               mode="lines+markers", connectgaps=False))
    for e in events:
        fig.add_vline(x=e["time"].astimezone(MYT), line_dash="dash", line_color="orange")
    fig.update_layout(yaxis_title="Fill (%)", yaxis_range=[0, 100])
    st.plotly_chart(fig)
    st.caption(f"{times[0]:%d %b %H:%M} to {times[-1]:%d %b %H:%M} MYT. Orange line = suspected collection.")

    if events:
        st.dataframe([{"Time (MYT)": f"{e['time'].astimezone(MYT):%H:%M:%S}",
                       "Fill when collected %": round(e["before"]),
                       "Fill after emptying %": round(e["after"])} for e in events],
                     hide_index=True)
    lines = ["entry_id,time_myt,fill_percent,valid"]
    lines += [f"{r['id']},{t.isoformat()},{'' if r['fill'] is None else r['fill']},{int(r['valid'])}"
              for r, t in zip(rows, times)]
    st.download_button("Download CSV", "\n".join(lines), "smartbin_readings.csv", "text/csv")


st.sidebar.selectbox("Collection schedule", list(MODES), key="mode")
main()
