"""
Accounts with two roles.

  crew      map, routes, emptying bins, live page
  manager   also planning, records, bins and accounts

The public needs no account to report a problem. Passwords are stored as salted
hashes. There is no default password: the first manager is created on the
computer that runs the website.
"""

import re
import secrets
import time
from functools import wraps

from flask import abort, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from SmartBin_Web import storage
from SmartBin_Web.config import DATA

ROLES = ("crew", "manager")
OPEN = {"static", "login", "setup", "report_page", "api_report"}     # no account needed
TRIES, PAUSE = 6, 60                    # wrong passwords per minute from one address
_nobody = generate_password_hash(secrets.token_hex(8))


def secret_key():
    """Key that signs the login cookie. Made once and kept in the data folder."""
    path = DATA / "cookie.key"
    try:
        return path.read_bytes()
    except OSError:
        DATA.mkdir(parents=True, exist_ok=True)
        path.write_bytes(secrets.token_bytes(32))
        return path.read_bytes()


def create(username, password, role):
    username = str(username or "").strip()
    if not re.fullmatch(r"[\w.-]{3,30}", username):
        raise ValueError("The user name needs 3 to 30 letters or numbers, without spaces.")
    if len(str(password or "")) < 8:
        raise ValueError("The password needs at least 8 characters.")
    if role not in ROLES:
        raise ValueError("Choose crew or manager.")
    storage.save_user(username, generate_password_hash(password), role)
    return username


def manager(view):
    """Only managers may use this page or API call."""
    @wraps(view)
    def guarded(*args, **kwargs):
        if g.user["role"] != "manager":
            if request.path.startswith("/api/"):
                return jsonify(error="Only a manager can do this."), 403
            abort(403)
        return view(*args, **kwargs)
    return guarded


def add_to(app):
    app.secret_key = secret_key()
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_HTTPONLY=True,
                      PERMANENT_SESSION_LIFETIME=30 * 24 * 3600)
    wrong = {}

    def local():
        return request.remote_addr in ("127.0.0.1", "::1")

    @app.before_request
    def need_account():
        g.user = storage.user(session["name"]) if "name" in session else None
        if request.endpoint in OPEN or g.user:
            return None
        if request.path.startswith("/api/"):
            return jsonify(error="login"), 401
        if not storage.users():
            return redirect(url_for("setup"))
        return redirect(url_for("login", next=request.full_path.rstrip("?")))

    @app.context_processor
    def who():
        return {"user": g.get("user")}

    def enter(name):
        session.clear()
        session["name"] = name
        session.permanent = True

    def same_site():
        origin = request.headers.get("Origin")
        if origin and origin.split("//")[-1] != request.host:
            abort(403)

    @app.route("/setup", methods=["GET", "POST"])
    def setup():
        if storage.users():
            return redirect(url_for("login"))
        error = None
        if request.method == "POST" and local():
            same_site()
            try:
                enter(create(request.form.get("name"), request.form.get("password"), "manager"))
                return redirect("/")
            except ValueError as e:
                error = str(e)
        return render_template("login.html", first=True, local=local(), error=error)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if not storage.users():
            return redirect(url_for("setup"))
        error = None
        target = request.args.get("next", "/")
        if not re.match(r"/(?![/\\])", target):         # never send people to another website
            target = "/"
        if request.method == "POST":
            same_site()
            now, here = time.monotonic(), request.remote_addr
            recent = [t for t in wrong.get(here, []) if now - t < PAUSE]
            found = storage.user(request.form.get("name", "").strip())
            if len(recent) >= TRIES:
                error = "Too many wrong passwords. Wait one minute."
            elif check_password_hash(found["password"] if found else _nobody,
                                     request.form.get("password", "")) and found:
                wrong.pop(here, None)
                enter(found["username"])
                return redirect(target)
            else:
                recent.append(now)
                error = "The user name or the password is wrong."
            wrong[here] = recent
        return render_template("login.html", first=False, local=True, error=error), 401 if error else 200

    @app.post("/logout")
    def logout():
        same_site()
        session.clear()
        return redirect(url_for("login"))
