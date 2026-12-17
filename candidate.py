import os
import sys

from database import open_receipts


def main() -> None:
    args = sys.argv[1:]
    if len(args) < 3 or len(args) > 4:
        raise SystemExit(2)

    db = args[0]
    job_id = args[1]
    payload = args[2]

    before = False
    after = False
    if len(args) == 4:
        flag = args[3]
        if flag == "--before":
            before = True
        elif flag == "--after":
            after = True
        else:
            raise SystemExit(2)

    try:
        conn = open_receipts(db)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2) from error
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS receipts (job_id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
        )
        conn.commit()

        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT payload FROM receipts WHERE job_id = ?", (job_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO receipts (job_id, payload) VALUES (?, ?)",
                (job_id, payload),
            )
            if before:
                os._exit(75)
            conn.commit()
        else:
            conn.rollback()
            if row[0] == payload:
                print("ACK")
                return
            raise SystemExit(65)
    finally:
        conn.close()

    if after:
        raise SystemExit(75)
    print("ACK")


if __name__ == "__main__":
    main()
