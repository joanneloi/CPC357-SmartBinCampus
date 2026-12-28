"""
The website: pages and a small JSON API. accounts.py decides who may open what.

    python run.py            open http://127.0.0.1:8000 on this computer
    python run.py --phone    also let phones on the same Wi-Fi open it
"""

import csv
import io
import mimetypes
import time
from datetime import datetime
from urllib.parse import urlsplit

import segno
from flask import Flask, Response, abort, g, jsonify, render_template, request

from SmartBin_Web import accounts, live, questions, registry, storage
from SmartBin_Web.accounts import manager
from SmartBin_Web.config import MYT
from SmartBin_Web.engine import VEHICLES
from SmartBin_Web.registry import areas, bins, find

mimetypes.add_type("text/javascript", ".js")      # some Windows PCs report a wrong type

REPORT_GAP = 60             # seconds between reports of one bin from one phone


def create_app(engine):
    app = Flask(__name__)
    app.json.sort_keys = False
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
    accounts.add_to(app)
    last_report = {}

    def state_list():
        return sorted({a["state"] for a in areas().values()})

    # ---- pages ----------------------------------------------------------------

    @app.get("/")
    def map_page():
        return render_template("map.html", page="map")

    @app.get("/live")
    def live_page():
        return render_template("live.html", page="live")

    @app.get("/planning")
    @manager
    def planning_page():
        return render_template("planning.html", page="planning", areas=list(areas().values()), states=state_list())

    @app.get("/records")
    @manager
    def records_page():
        return render_template("records.html", page="records", areas=list(areas().values()), states=state_list())

    @app.get("/manage")
    @manager
    def manage_page():
        return render_template("manage.html", page="manage", types=registry.TYPES, all_states=registry.STATES)

    @app.get("/report/<bin_id>")
    def report_page(bin_id):
        b = find(bin_id) or abort(404)
        return render_template("report.html", bin=b, area=areas()[b["area"]])

    @app.get("/stickers")
    @manager
    def stickers_page():
        area = request.args.get("area") or next(iter(areas()))
        if area not in areas():
            abort(404)
        return render_template("stickers.html", area=areas()[area], bins=bins(area),
                               areas=list(areas().values()), states=state_list())

    @app.get("/qr/<bin_id>.svg")
    def qr(bin_id):
        find(bin_id) or abort(404)
        out = io.BytesIO()
        segno.make(f"{request.host_url}report/{bin_id}", error="m").save(
            out, kind="svg", scale=4, border=2, dark="#101820", light="#ffffff")
        return Response(out.getvalue(), mimetype="image/svg+xml")

    # ---- reading ----------------------------------------------------------------

    @app.get("/api/map")
    def api_map():
        return jsonify(engine.map())

    @app.get("/api/bin/<bin_id>/history")
    def api_history(bin_id):
        b = find(bin_id) or abort(404)
        if b["source"] != "simulated":
            abort(404)
        return jsonify(engine.history(bin_id))

    @app.get("/api/planning")
    @manager
    def api_planning():
        area = request.args.get("area") or None
        if area and area not in areas():
            abort(404)
        return jsonify(engine.analysis(area))

    def real_bin():
        b = find(request.args.get("bin", "BIN001"))
        if b is None or b["source"] != "thingspeak":
            abort(404)
        return b["id"]

    @app.get("/api/live")
    def api_live():
        return jsonify(live.page(request.args.get("mode", ""), wait=5, bin_id=real_bin()))

    @app.get("/api/live/history")
    def api_live_history():
        return jsonify(live.long_history(real_bin(), 7 if request.args.get("days") == "7" else 1))

    @app.get("/api/live.csv")
    def api_csv():
        return csv_file(live.csv(real_bin()), "smartbin_readings.csv")

    def csv_file(text, name):
        # the first character tells Excel that the file is UTF-8
        return Response("\ufeff" + text, mimetype="text/csv", headers={
            "Content-Disposition": f"attachment; filename={name}"})

    def record_choice():
        area = request.args.get("area") or None
        if area and area not in areas():
            abort(404)
        try:
            return area, min(365, max(1, int(request.args.get("days", 30))))
        except ValueError:
            abort(400)

    @app.get("/api/records")
    @manager
    def api_records():
        return jsonify(engine.records(*record_choice()))

    @app.get("/api/records.csv")
    @manager
    def api_records_csv():
        out = io.StringIO()
        write = csv.writer(out)
        write.writerow(["time_myt", "bin", "name", "area", "level_before", "by", "trip", "source"])
        for r in engine.records(*record_choice())["rows"]:
            when = datetime.fromisoformat(r["at"]).astimezone(MYT)
            write.writerow([f"{when:%Y-%m-%d %H:%M:%S}", r["bin"], plain(r["name"]), r["area"], r["fill"],
                            plain(r["by"]), r["trip"], "real" if r["real"] else "simulated"])
        return csv_file(out.getvalue(), "smartbin_collections.csv")

    def plain(text):
        """Excel runs a cell that starts with = + - or @ as a formula."""
        return "'" + text if text and text[0] in "=+-@" else text

    @app.get("/api/notices")
    def api_notices():
        names = {b["id"]: b for b in bins()}
        rows = [{**n, "name": names[n["bin_id"]]["name"], "area": areas()[names[n["bin_id"]]["area"]]["name"]}
                for n in storage.open_notices() if n["bin_id"] in names]
        return jsonify(rows=rows, seen=g.user["last_notice"])

    @app.get("/api/manage")
    @manager
    def api_manage():
        return jsonify(bins=[{**registry.public(b), "channel_id": b.get("channel_id")} for b in bins()],
                       areas=list(areas().values()), users=storage.users(), me=g.user["username"],
                       secrets_bin=live.configured("BIN001"))

    # ---- writing ------------------------------------------------------------------

    def body():
        """JSON sent by our own pages. Other websites cannot post here."""
        origin = request.headers.get("Origin")
        if origin and urlsplit(origin).netloc != request.host:
            abort(403)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400)
        return data

    @app.post("/api/route")
    def api_route():
        d = body()
        try:
            if d["area"] not in areas():
                raise ValueError("Unknown area")
            start = d.get("start")
            if start is not None:
                start = (float(start[0]), float(start[1]))
                if not (0 < start[0] < 8 and 99 < start[1] < 120):
                    raise ValueError("The start point must be inside Malaysia")
            if d.get("pick", "soon") not in ("full", "soon", "all", "chosen"):
                raise ValueError("Unknown choice of bins")
            if d.get("vehicle", "compactor") not in VEHICLES:
                raise ValueError("Unknown vehicle")
            plan = engine.route(d["area"], start, d.get("pick", "soon"),
                                min(24, max(0, float(d.get("hours", 6)))),
                                d.get("vehicle", "compactor"), bool(d.get("back", True)),
                                [str(x) for x in d.get("only", [])])
        except (KeyError, TypeError, IndexError, ValueError) as e:
            return jsonify(error=str(e)), 400
        plan["trip"] = storage.add_trip(d["area"], g.user["username"], len(plan["stops"]), plan["km"],
                                        plan["all"]["km"], plan["minutes"]) if plan["stops"] else None
        return jsonify(plan)

    @app.post("/api/collect")
    def api_collect():
        d = body()
        b = find(str(d.get("bin_id"))) or abort(404)
        trip = d.get("trip") if isinstance(d.get("trip"), int) else None
        new = engine.collect(b["id"], g.user["username"], trip)
        return jsonify(id=new, bin=engine.bin(b["id"]))

    @app.post("/api/collect/undo")
    def api_undo():
        try:
            done = engine.undo(int(body().get("id")))
        except (TypeError, ValueError):
            abort(400)
        return (jsonify(ok=True), 200) if done else (jsonify(error="Too late to undo"), 409)

    @app.post("/api/report")
    def api_report():
        d = body()
        b = find(str(d.get("bin_id"))) or abort(404)
        key, now = (request.remote_addr, b["id"]), time.monotonic()
        if now - last_report.get(key, -REPORT_GAP) < REPORT_GAP:
            return jsonify(error="wait"), 429
        try:
            new = storage.add_report(b["id"], str(d.get("kind")), d.get("note", ""))
        except ValueError:
            abort(400)
        if len(last_report) > 5000:
            last_report.clear()
        last_report[key] = now
        engine.changed()
        return jsonify(id=new), 201

    @app.post("/api/report/close")
    def api_close():
        try:
            done = storage.close_report(int(body().get("id")))
        except (TypeError, ValueError):
            abort(400)
        engine.changed()
        return jsonify(ok=done), 200 if done else 404

    @app.post("/api/notices/seen")
    def api_seen():
        try:
            storage.seen_notices(g.user["username"], int(body().get("id")))
        except (TypeError, ValueError):
            abort(400)
        return jsonify(ok=True)

    @app.post("/api/ask")
    def api_ask():
        d = body()
        return jsonify(questions.answer(engine, str(d.get("text", ""))[:200],
                                        "ms" if d.get("lang") == "ms" else "en", d.get("area")))

    @app.post("/api/timetable")
    @manager
    def api_timetable():
        try:
            hours = sorted({int(h) for h in body()["hours"]})
            if not 1 <= len(hours) <= 4 or hours[0] < 0 or hours[-1] > 23:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            return jsonify(error="Choose 1 to 4 round times."), 400
        return jsonify(engine.timetable(hours))

    # ---- the Manage page ------------------------------------------------------------

    def change(run):
        """Run one change and turn its message into an answer for the form."""
        try:
            done = run()
        except ValueError as e:
            return jsonify(error=str(e)), 400
        engine.changed()
        return jsonify(ok=True, id=done)

    @app.post("/api/bins")
    @manager
    def api_save_bin():
        d = body()
        return change(lambda: registry.save_bin(d, d.get("id") or None))

    @app.post("/api/bins/remove")
    @manager
    def api_remove_bin():
        d = body()
        return change(lambda: registry.remove_bin(str(d.get("id"))))

    @app.post("/api/users")
    @manager
    def api_save_user():
        d = body()
        name = str(d.get("name", "")).strip()

        def save():
            if name.lower() == g.user["username"].lower() and d.get("role") != "manager":
                raise ValueError("You cannot take the manager role from yourself.")
            return accounts.create(name, d.get("password"), d.get("role"))
        return change(save)

    @app.post("/api/users/remove")
    @manager
    def api_remove_user():
        name = str(body().get("name"))

        def remove():
            if name.lower() == g.user["username"].lower():
                raise ValueError("You cannot remove your own account.")
            if not storage.delete_user(name):
                raise ValueError("This account does not exist.")
        return change(remove)

    @app.errorhandler(403)
    def forbidden(_):
        if request.path.startswith("/api/"):
            return jsonify(error="Not allowed"), 403
        return render_template("message.html", title="For managers only",
                               text="Your account can use the map and the physical bin pages."), 403

    @app.errorhandler(404)
    def missing(_):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found"), 404
        return render_template("message.html", title="This page does not exist",
                               text="Check the address, or go to the map."), 404

    return app
