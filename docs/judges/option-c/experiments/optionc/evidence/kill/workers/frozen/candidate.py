import sys

from database import open_receipts


def main() -> None:
    if len(sys.argv) < 4:
        raise SystemExit(2)

    db = sys.argv[1]
    job_id = sys.argv[2]
    payload = sys.argv[3]

    fault = None
    if len(sys.argv) == 5 and sys.argv[4] == "--before":
        fault = "before"
    elif len(sys.argv) == 5 and sys.argv[4] == "--after":
        fault = "after"
    elif len(sys.argv) != 4:
        raise SystemExit(2)

    try:
        conn = open_receipts(db)
    except ValueError as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(2) from error

    try:
        conn.execute("CREATE TABLE IF NOT EXISTS receipts (job_id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        conn.execute("BEGIN IMMEDIATE")

        row = conn.execute(
            "SELECT payload FROM receipts WHERE job_id = ?", (job_id,)
        ).fetchone()

        if row is not None:
            if row[0] != payload:
                conn.rollback()
                conn.close()
                raise SystemExit(65)
            conn.rollback()
            conn.close()
            print("ACK")
            return

        conn.execute(
            "INSERT INTO receipts (job_id, payload) VALUES (?, ?)", (job_id, payload)
        )

        if fault == "before":
            conn.rollback()
            conn.close()
            raise SystemExit(75)

        conn.commit()
        conn.close()

        if fault == "after":
            raise SystemExit(75)

        print("ACK")
    except SystemExit:
        raise
    except Exception:
        conn.rollback()
        conn.close()
        raise


if __name__ == "__main__":
    main()
