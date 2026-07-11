import sqlite3

def save_audit(payload, filename, db_path="audit.db"):
    with sqlite3.connect(db_path) as conn:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audits(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_name TEXT,
                score REAL,
                file_path TEXT,
                created_at TEXT
            )
            """
        )
        project_name = payload.get("project_info", {}).get("name", "Unknown")
        score = payload.get("final_score", 0)
        cur.execute(
            """
            INSERT INTO audits(project_name, score, file_path, created_at)
            VALUES (?, ?, ?, datetime('now'))
            """,
            (project_name, score, filename)
        )
        conn.commit()
