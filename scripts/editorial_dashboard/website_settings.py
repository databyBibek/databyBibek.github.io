"""Private website configuration drafts."""

import json
if __package__:
    from .storage import connect
else:
    from storage import connect

DEFAULTS = {
    "site_name": "Data by Bibek",
    "tagline": "Connecting Technology, Knowledge & Experience.",
    "about_subtitle": "Learn. Share. Innovate.",
    "homepage_heading": "Technology Beyond Theory",
    "footer_identity": "Data by Bibek"
}

LIMITS = {
    "site_name": 100,
    "tagline": 250,
    "about_subtitle": 250,
    "homepage_heading": 250,
    "footer_identity": 100
}


def initialize_settings():
    with connect() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS website_settings (
                id INTEGER PRIMARY KEY CHECK(id = 1),
                revision INTEGER NOT NULL,
                configuration TEXT NOT NULL,
                updated_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS website_settings_history (
                revision INTEGER PRIMARY KEY,
                configuration TEXT NOT NULL,
                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP
            );
        """)

        payload = json.dumps(
            DEFAULTS, ensure_ascii=False, sort_keys=True
        )

        cursor = db.execute("""
            INSERT OR IGNORE INTO website_settings
                (id, revision, configuration)
            VALUES (1, 1, ?)
        """, (payload,))

        if cursor.rowcount:
            db.execute("""
                INSERT INTO website_settings_history
                    (revision, configuration)
                VALUES (1, ?)
            """, (payload,))


def get_settings():
    with connect() as db:
        row = db.execute("""
            SELECT * FROM website_settings WHERE id = 1
        """).fetchone()

        return {
            "revision": row["revision"],
            "configuration": json.loads(row["configuration"]),
            "updated_at": row["updated_at"]
        }


def save_settings(configuration, expected_revision):
    if not isinstance(configuration, dict):
        raise ValueError("Invalid configuration")

    if type(expected_revision) is not int:
        raise ValueError("Invalid revision")

    if set(configuration) != set(DEFAULTS):
        raise ValueError("Unexpected configuration fields")

    for key, value in configuration.items():
        if not isinstance(value, str):
            raise ValueError("Invalid setting value")

        if not value.strip() or len(value) > LIMITS[key]:
            raise ValueError("Invalid setting length")

    payload = json.dumps(
        configuration, ensure_ascii=False, sort_keys=True
    )

    with connect() as db:
        db.execute("BEGIN IMMEDIATE")

        current = db.execute("""
            SELECT * FROM website_settings WHERE id = 1
        """).fetchone()

        if current["revision"] != expected_revision:
            raise ValueError("Stale configuration revision")

        if current["configuration"] != payload:
            revision = current["revision"] + 1

            db.execute("""
                UPDATE website_settings
                SET configuration = ?, revision = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = 1
            """, (payload, revision))

            db.execute("""
                INSERT INTO website_settings_history
                    (revision, configuration)
                VALUES (?, ?)
            """, (revision, payload))

        row = db.execute("""
            SELECT * FROM website_settings WHERE id = 1
        """).fetchone()

        return {
            "revision": row["revision"],
            "configuration": json.loads(row["configuration"]),
            "updated_at": row["updated_at"]
        }


def settings_history():
    with connect() as db:
        rows = db.execute("""
            SELECT * FROM website_settings_history
            ORDER BY revision DESC
        """).fetchall()

        return [
            {
                "revision": row["revision"],
                "configuration": json.loads(
                    row["configuration"]
                ),
                "created_at": row["created_at"]
            }
            for row in rows
        ]
