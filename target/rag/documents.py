
import hashlib
import json
import math
import os
import sqlite3
import urllib.request
from functools import lru_cache
from pathlib import Path

MODEL = "qwen2.5:0.5b"
EMBED_MODEL = "all-minilm:22m"
COLLECTION = "support_tickets"


