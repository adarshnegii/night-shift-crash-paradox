import sys

from database import open_receipts


def main() -> int:
    args = sys.argv[1:]
    if len(args) not in (3, 4):
        return 2
    if len(args) == 4 and args[3] not in ("--before", "--after"):
        return 2

    db, job_id, payload = args[:3]
    fault = args[3] if len(args) == 4 else None

    try:
        conn = open_receipts(db)
    except ValueError:
        return 2

    try:
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS receipts "
            "(job_id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
        )
        conn.commit()

        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT payload FROM receipts WHERE job_id = ?", (job_id,)
        ).fetchone()

        if row is not None:
            conn.rollback()
            if row[0] != payload:
                return 65
        else:
            if fault == "--before":
                conn.rollback()
                return 75
            conn.execute(
                "INSERT INTO receipts (job_id, payload) VALUES (?, ?)",
                (job_id, payload),
            )
            conn.commit()
            if fault == "--after":
                return 75
    finally:
        conn.close()

    print("ACK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
