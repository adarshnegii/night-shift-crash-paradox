import sys
import sqlite3


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit(2)

    db = sys.argv[1]
    job_id = sys.argv[2]

    crash = "--crash" in sys.argv

    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE IF NOT EXISTS receipts (job_id TEXT)")
    conn.execute("INSERT INTO receipts (job_id) VALUES (?)", (job_id,))
    conn.commit()
    conn.close()

    if crash:
        raise SystemExit(75)

    print("ACK")


if __name__ == "__main__":
    main()
