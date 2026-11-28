
def get_connection():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")

    con.executescript("""
        CREATE TABLE IF NOT EXISTS alert_state (
            item_key TEXT PRIMARY KEY,
            last_alert_volume REAL NOT NULL DEFAULT 0,
            last_alert_at TEXT
        );

        CREATE TABLE IF NOT EXISTS runner_snapshots (
            item_key TEXT PRIMARY KEY,
            odd REAL NOT NULL,
            volume REAL NOT NULL,
            observed_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS signal_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            signal_type TEXT NOT NULL,
            match TEXT NOT NULL,
            country TEXT NOT NULL,
            market TEXT NOT NULL,
            selection TEXT NOT NULL,
            odd REAL,
            volume REAL,
            risk_score INTEGER,
            risk_level TEXT,
            details TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS scanner_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL
        );
    """)

    # Automatic database migration for older versions
    columns = {
        row["name"]
        for row in con.execute(
            "PRAGMA table_info(alert_state)"
        ).fetchall()
    }

    if "last_alert_volume" not in columns:
        con.execute(
            "ALTER TABLE alert_state "
            "ADD COLUMN last_alert_volume REAL NOT NULL DEFAULT 0"
        )

    if "last_alert_at" not in columns:
        con.execute(
            "ALTER TABLE alert_state "
            "ADD COLUMN last_alert_at TEXT"
        )

    con.commit()
    return con
