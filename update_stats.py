
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

DB_FILE = Path("nexus_data.db")
OUTPUT_FILE = Path("data/stats.json")


def main():
    if not DB_FILE.exists():
        raise FileNotFoundError("nexus_data.db was not found")

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row

    try:
        columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(signal_history)"
            ).fetchall()
        }

        required = {
            "match", "market", "selection",
            "odd", "created_at"
        }

        missing = required - columns
        if missing:
            raise RuntimeError(
                f"Missing database columns: {', '.join(sorted(missing))}"
            )

        if "settlement_status" in columns:
            status_column = "settlement_status"
        elif "result" in columns:
            status_column = "result"
        else:
            status_column = None

        query = """
            SELECT *
            FROM signal_history
            ORDER BY id DESC
        """

        rows = connection.execute(query).fetchall()

        signals = []
        won = 0
        lost = 0
        pending = 0

        for row in rows:
            item = dict(row)

            status = (
                str(item.get(status_column) or "PENDING").upper()
                if status_column else "PENDING"
            )

            if status in ("WON", "WIN", "SUCCESS"):
                status = "WON"
                won += 1
            elif status in ("LOST", "LOSS", "FAILED"):
                status = "LOST"
                lost += 1
            else:
                status = "PENDING"
                pending += 1

            signals.append({
                "date": item.get("created_at"),
                "match": item.get("match"),
                "market": item.get("market"),
                "selection": item.get("selection"),
                "odds": item.get("odd"),
                "result": status
            })

        stats = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "total_alerts": len(rows),
            "won": won,
            "lost": lost,
            "pending": pending,
            "signals": signals[:50]
        }

        OUTPUT_FILE.write_text(
            json.dumps(stats, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

        print("NEXUS WEBSITE STATISTICS UPDATED")
        print(f"Total alerts: {len(rows)}")
        print(f"WON: {won}")
        print(f"LOST: {lost}")
        print(f"PENDING: {pending}")

    finally:
        connection.close()


if __name__ == "__main__":
    main()
