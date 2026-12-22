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


def configure(db, passwords):
    if api("/api/version")["version"] != "0.8.12":
        raise SystemExit("Verify the WebUI API version before provisioning.")
    user = sign_in(os.environ["WEBUI_ADMIN_EMAIL"], os.environ["WEBUI_ADMIN_PASSWORD"])
    if user["role"] != "admin":
        raise SystemExit("An instructor admin is required.")
    admin = user["token"]
    customers = db.execute("""SELECT c.id,c.name,c.email,a.username,l.external_user_id
        FROM customers c JOIN customer_accounts a ON c.id=a.customer_id
        LEFT JOIN account_links l ON l.customer_id=c.id AND l.provider='openwebui'
        WHERE c.id BETWEEN 1 AND 5 ORDER BY c.id""").fetchall()
    if len(customers) != 5:
        raise SystemExit("Expected five seeded customers.")
    users = [link(db, admin, c, passwords) for c in customers]
    grants = [dict(principal_type="user", principal_id=uid, permission="read") for uid, _ in users]
    functions = api("/api/v1/functions/", token=admin)
    existing = next((f for f in functions if f["id"] == PIPE), None)
    if existing and existing["name"] != NAME:
        raise SystemExit("Reserved Pipe identifier already in use.")
    form = dict(id=PIPE, name=NAME, content=Path(__file__).with_name("pipe.py").read_text(),
                meta={"description": "Read your own Werkblick support tickets."})
    path = "/api/v1/functions/id/" + PIPE
    function = api(path + "/update" if existing else "/api/v1/functions/create", form, admin)
    if not function["is_active"]:
        api(path + "/toggle", {}, admin)
    try:
        model = api("/api/v1/models/model?id=" + PIPE, token=admin)
    except urllib.error.HTTPError as error:
        if error.code not in (400, 401, 404):
            raise
        model = None
    if model and model["name"] != NAME:
        raise SystemExit("Reserved model identifier already in use.")
    api("/api/v1/models/model/update?id=" + PIPE if model else "/api/v1/models/create",
        dict(id=PIPE, name=NAME, params={}, meta={}, access_grants=grants), admin)
    for customer, (_, token) in zip(customers, users):
        if not token:
            continue
        tid = db.execute("""SELECT t.id FROM tickets t JOIN customer_accounts a
            ON a.customer_id=t.customer_id WHERE t.customer_id=? AND a.is_active=1
            ORDER BY t.id LIMIT 1""", (customer[0],)).fetchone()
        if tid:
            verify_chat(token, tid[0])
            break
    print("Verified five non-admin identities and configured the support Pipe.")


if __name__ == "__main__":
    try:
        with closing(connect()) as db:
            configure(db, json.load(sys.stdin))
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"WebUI provisioning stopped at {exc.url.split('?')[0]} (HTTP {exc.code}). "
                         "Check admin credentials, account collisions and API compatibility.") from None

