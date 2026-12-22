
import argparse
import fcntl
import os
import signal
import time
from contextlib import closing

from documents import InvalidEmbedding, collection, connect, embed, project, read_ticket


def audit(db, event, result, tid=None):
    db.execute("""INSERT INTO audit_logs(event_type,result,resource_type,resource_id)
                  VALUES(?,?,'ticket',?)""", (event, result, tid))

