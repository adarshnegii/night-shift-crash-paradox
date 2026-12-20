"""Review example: local message-inbox adapter, NOT a Tirion repair or mail server."""
import sys
from database import open_receipts

def deliver(args):
    if len(args) not in (3, 4):
        return 2
    path, delivery_id, body = args[:3]
    fault = args[3] if len(args) == 4 else None
    if fault not in (None, "--before", "--after"):
        return 2
    db = open_receipts(path)
    try:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS inbox_events (
            delivery_key TEXT PRIMARY KEY NOT NULL,
            body_text TEXT NOT NULL
        ) WITHOUT ROWID;
        CREATE VIEW IF NOT EXISTS receipts AS
            SELECT delivery_key AS job_id, body_text AS payload FROM inbox_events;
        """)
        # One inbox entry is the entire durable effect. No external mail is sent.
        with db:
            added = db.execute(
                "INSERT INTO inbox_events(delivery_key, body_text) VALUES(?, ?) "
                "ON CONFLICT(delivery_key) DO NOTHING", (delivery_id, body)
            ).rowcount
            if not added:
                original = db.execute(
                    "SELECT body_text FROM inbox_events WHERE delivery_key=?", (delivery_id,)
                ).fetchone()
                if original != (body,):
                    return 65
            if added and fault == "--before":
                db.rollback()
                return 75
        if added and fault == "--after":
            return 75
        print("ACK")
        return 0
    finally:
        db.close()

if __name__ == "__main__":
    raise SystemExit(deliver(sys.argv[1:]))
