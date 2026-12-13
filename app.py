import hmac
import logging
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, session, url_for

SECRET_KEY = os.environ.get("SECRET_KEY")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
DB_PATH = os.environ.get("DB_PATH", "data/app.db")

if not SECRET_KEY or not ADMIN_PASSWORD:
    raise RuntimeError("SECRET_KEY and ADMIN_PASSWORD are required")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    MAX_CONTENT_LENGTH=16 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "1") != "0",
)
app.logger.setLevel(logging.INFO)

PROFILE = {
    "name": "Abhishek Pathak",
    "role": "developer",
    "bio": "demo",
}

SKILLS = ["HTML", "CSS", "JavaScript", "Python"]

PROJECTS = [
    {"title": "Project 1", "desc": "demo"},
    {"title": "Project 2", "desc": "demo"},
    {"title": "Project 3", "desc": "demo"},
]


def query(sql, args=()):
    """Execute a SQLite query, commit changes, and return all rows."""
    with closing(sqlite3.connect(DB_PATH)) as con, con:
        con.row_factory = sqlite3.Row
        return con.execute(sql, args).fetchall()


Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
query(
    """
    CREATE TABLE IF NOT EXISTS requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
        email TEXT NOT NULL CHECK (length(email) BETWEEN 3 AND 120),
        message TEXT NOT NULL CHECK (length(message) BETWEEN 1 AND 500),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
    """
)


@app.get("/")
def index():
    """Render the public profile page and connect form."""
    return render_template(
        "index.html",
        profile=PROFILE,
        skills=SKILLS,
        projects=PROJECTS,
    )


@app.post("/connect")
def connect():
    """Validate and save a visitor connect request."""
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip()
    message = request.form.get("message", "").strip()
    valid = (
        1 <= len(name) <= 60
        and 3 <= len(email) <= 120
        and "@" in email
        and 1 <= len(message) <= 500
    )

    if not valid:
        flash("Please fill all fields correctly", "danger")
        return redirect(url_for("index") + "#connect")

    query(
        "INSERT INTO requests (name, email, message) VALUES (?, ?, ?)",
        (name, email, message),
    )
    app.logger.info("Request saved")
    flash("Request sent", "success")
    return redirect(url_for("index") + "#connect")


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate the owner and start a signed session."""
    if request.method == "POST":
        user_ok = request.form.get("username", "").strip() == "admin"
        pwd = request.form.get("password", "")
        pwd_ok = hmac.compare_digest(
            pwd.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")
        )
        if user_ok and pwd_ok:
            session["owner"] = True
            return redirect(url_for("requests_list"))
        app.logger.warning("Failed login attempt")
        flash("Wrong password", "danger")
        return render_template("login.html"), 401
    return render_template("login.html")


@app.get("/requests")
def requests_list():
    """Show all connect requests newest first to the owner."""
    if not session.get("owner"):
        return redirect(url_for("login"))
    rows = query(
        "SELECT id, name, email, message, created_at FROM requests ORDER BY id DESC"
    )
    return render_template("requests.html", requests=rows)


@app.post("/requests/<int:request_id>/delete")
def delete_request(request_id):
    """Delete a connect request when requested by the owner."""
    if not session.get("owner"):
        return redirect(url_for("login"))
    query("DELETE FROM requests WHERE id = ?", (request_id,))
    app.logger.info("Request deleted")
    flash("Request deleted", "success")
    return redirect(url_for("requests_list"))


@app.post("/logout")
def logout():
    """Clear the owner session and return to the profile page."""
    session.clear()
    return redirect(url_for("index"))
