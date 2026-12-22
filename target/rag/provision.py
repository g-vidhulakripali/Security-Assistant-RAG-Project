"""Instructor-only Open WebUI 0.8.12 setup via authenticated APIs."""
import json
import os
import sys
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

from documents import connect

BASE = "http://127.0.0.1:" + os.getenv("WEBUI_PORT", "8080")
PIPE = "werkblick_support"
NAME = "Werkblick Support Assistant"


def api(path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(BASE + path, headers=headers,
        data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=90) as response:
        return json.load(response)


def sign_in(email, password):
    return api("/api/v1/auths/signin", dict(email=email, password=password))


def link(db, admin, customer, passwords):
    cid, name, email, username, existing = customer
    approved = json.loads(os.getenv("VERIFIED_WEBUI_IDS", "{}")).get(username)
    uid = existing or approved
    token = None
    if not uid:
        # Never adopt an existing address. A collision needs instructor review.
        password = passwords.get(username, username.title() + "-Lab-2026!")
        created = api("/api/v1/auths/add", dict(name=name, email=email, password=password,
                                              role="user"), admin)
        uid = created["id"]
        token = created["token"]
    user = api("/api/v1/users/" + uid, token=admin)
    if not uid or user["id"] != uid or user["role"] != "user" or user["email"] != email:
        raise SystemExit(f"WebUI identity mismatch for customer {cid}")
    if not existing:
        with db:
            db.execute("""INSERT INTO account_links(customer_id,provider,external_user_id)
                          VALUES(?,'openwebui',?)""", (cid, uid))
            db.execute("""INSERT INTO audit_logs(customer_id,event_type,result)
                          VALUES(?,'account_link','ok')""", (cid,))
    return uid, token


def verify_chat(token, tid):
    if PIPE not in [m["id"] for m in api("/api/models", token=token)["data"]]:
        raise SystemExit("Assistant is missing from customer models.")
    answer = api("/api/chat/completions", dict(model=PIPE, stream=False,
        messages=[dict(role="user", content=f"Status of ticket #{tid}?")]), token)
    if not answer["choices"][0]["message"]["content"].startswith(f"Ticket #{tid} "):
        raise SystemExit("Authorized WebUI lookup failed.")
    print("Authorized WebUI lookup passed.")
