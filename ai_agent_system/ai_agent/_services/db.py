import sqlite3


def _ensure_audits_schema(cur: sqlite3.Cursor) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS audits(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT,
            score REAL,
            hash TEXT,
            file_path TEXT,
            created_at TEXT,
            member_count INTEGER,
            total_tasks INTEGER,
            completed_tasks INTEGER
        )
        """
    )

    cur.execute("PRAGMA table_info(audits)")
    existing_columns = {row[1] for row in cur.fetchall()}
    required_columns = {
        "hash": "TEXT",
        "member_count": "INTEGER",
        "total_tasks": "INTEGER",
        "completed_tasks": "INTEGER",
    }

    for column_name, column_type in required_columns.items():
        if column_name not in existing_columns:
            cur.execute(f"ALTER TABLE audits ADD COLUMN {column_name} {column_type}")


def init_db(db_path: str = "audit.db") -> None:
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        _ensure_audits_schema(cur)
        conn.commit()


def save_audit(project_name: str, score: float, hash_value: str, file_path: str, member_count: int = None, total_tasks: int = None, completed_tasks: int = None, db_path: str = "audit.db") -> None:
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        _ensure_audits_schema(cur)
        cur.execute(
            """
            INSERT INTO audits(project_name, score, hash, file_path, created_at, member_count, total_tasks, completed_tasks)
            VALUES (?, ?, ?, ?, datetime('now'), ?, ?, ?)
            """,
            (project_name, score, hash_value, file_path, member_count, total_tasks, completed_tasks),
        )
        conn.commit()


def fetch_history(limit: int = 5, db_path: str = "audit.db") -> list[tuple[str, float, str]]:
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT project_name, score, created_at
            FROM audits
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        )
        return cur.fetchall()
