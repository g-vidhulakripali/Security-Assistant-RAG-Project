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
