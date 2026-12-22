import json
import runpy
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from werkzeug.security import generate_password_hash

seed = runpy.run_path(str(Path(__file__).with_name("03-seed-tickets.py")))
LEGACY = ("Alex Morgan", "Sam Patel", "Jordan Lee", "Riya Sharma", "Chris Walker")

