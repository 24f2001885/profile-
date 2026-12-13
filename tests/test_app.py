import os
import subprocess
import sys
import tempfile

import pytest

os.environ["SECRET_KEY"] = "test-secret"
os.environ["ADMIN_PASSWORD"] = "test-pass"
os.environ["COOKIE_SECURE"] = "0"
os.environ["DB_PATH"] = os.path.join(tempfile.gettempdir(), "profileconnect_test.db")

from app import app, query  # noqa: E402


@pytest.fixture(autouse=True)
def clear_requests():
    query("DELETE FROM requests")


def test_profile_page_renders():
    client = app.test_client()
    res = client.get("/")
    assert res.status_code == 200
    body = res.get_data(as_text=True)
    assert "Abhishek Pathak" in body
    assert "Python" in body
    assert "ProfileConnect" in body
    assert "Project 1" in body


def test_missing_secrets_fail_startup():
    env = os.environ.copy()
    env.pop("SECRET_KEY", None)
    env.pop("ADMIN_PASSWORD", None)
    proc = subprocess.run(
        [sys.executable, "-c", "import app"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0


def test_connect_valid_saves_and_flashes():
    client = app.test_client()
    res = client.post(
        "/connect",
        data={
            "name": " Priya ",
            "email": "priya@example.com",
            "message": "Let us connect!",
        },
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/#connect")
    page = client.get("/").get_data(as_text=True)
    assert "Request sent" in page
    rows = query("SELECT name, email, message FROM requests")
    assert len(rows) == 1
    assert rows[0]["name"] == "Priya"


@pytest.mark.parametrize(
    "payload",
    [
        {"name": "", "email": "a@b.com", "message": "hi"},
        {"name": "A", "email": "invalid-email", "message": "hi"},
        {"name": "A" * 61, "email": "a@b.com", "message": "hi"},
        {"name": "A", "email": "a@b.com", "message": "M" * 501},
    ],
)
def test_connect_invalid_rejected(payload):
    client = app.test_client()
    res = client.post("/connect", data=payload, follow_redirects=True)
    assert res.status_code == 200
    assert "Please fill all fields correctly" in res.get_data(as_text=True)
    assert query("SELECT id FROM requests") == []


def test_connect_oversized_body_rejected():
    client = app.test_client()
    res = client.post(
        "/connect",
        data={"name": "A", "email": "a@b.com", "message": "x" * 20000},
    )
    assert res.status_code == 413


def test_requests_requires_login():
    client = app.test_client()
    res = client.get("/requests", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/login")

    del_res = client.post("/requests/1/delete", follow_redirects=False)
    assert del_res.status_code == 302
    assert del_res.headers["Location"].endswith("/login")


def test_login_wrong_password_rejected():
    client = app.test_client()
    res = client.post(
        "/login",
        data={"username": "admin", "password": "wrong-password"},
        follow_redirects=False,
    )
    assert res.status_code == 401
    assert "Wrong password" in res.get_data(as_text=True)
    assert client.get("/requests", follow_redirects=False).status_code == 302


def test_login_inbox_delete_and_logout():
    client = app.test_client()
    client.post(
        "/connect",
        data={"name": "Alice", "email": "alice@example.com", "message": "First"},
    )
    client.post(
        "/connect",
        data={"name": "Bob", "email": "bob@example.com", "message": "Second"},
    )

    login_res = client.post(
        "/login",
        data={"username": "admin", "password": "test-pass"},
        follow_redirects=False,
    )
    assert login_res.status_code == 302
    assert login_res.headers["Location"].endswith("/requests")

    inbox_html = client.get("/requests").get_data(as_text=True)
    assert "Requests (2)" in inbox_html
    assert inbox_html.index("Bob") < inbox_html.index("Alice")

    bob_id = query("SELECT id FROM requests WHERE name = ?", ("Bob",))[0]["id"]
    del_res = client.post(f"/requests/{bob_id}/delete", follow_redirects=True)
    assert del_res.status_code == 200
    del_html = del_res.get_data(as_text=True)
    assert "Request deleted" in del_html
    assert "Requests (1)" in del_html
    assert "Bob" not in del_html
    assert "Alice" in del_html

    logout_res = client.post("/logout", follow_redirects=False)
    assert logout_res.status_code == 302
    assert logout_res.headers["Location"].endswith("/")
    assert client.get("/requests", follow_redirects=False).status_code == 302
