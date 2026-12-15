SCHEMA = """
CREATE TABLE IF NOT EXISTS exams (
    id INTEGER PRIMARY KEY,
    name TEXT CHECK (length(trim(name)) > 0),
    exam_date TEXT,
    daily_minutes INTEGER CHECK (daily_minutes BETWEEN 1 AND 1440)
);
CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    minutes INTEGER NOT NULL CHECK (minutes > 0),
    exam_id INTEGER NOT NULL REFERENCES exams(id)
);
CREATE INDEX IF NOT EXISTS topics_by_exam ON topics(exam_id, id);
CREATE TABLE IF NOT EXISTS completed_topics (
    topic_id INTEGER PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS plan_snapshot (
    exam_id INTEGER PRIMARY KEY REFERENCES exams(id),
    plan_date TEXT NOT NULL,
    assignments TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS skipped_days (
    exam_id INTEGER NOT NULL REFERENCES exams(id),
    study_date TEXT NOT NULL,
    PRIMARY KEY (exam_id, study_date)
);
"""


def initialize_database(connection):
    # SQLite cannot add a non-null foreign key with a default while checks are enabled.
    connection.execute("PRAGMA foreign_keys = OFF")
    try:
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            migrating = table_exists(connection, "exam")
            previous_snapshot = migrating and table_exists(connection, "plan_snapshot")
            if migrating:
                connection.execute(
                    "ALTER TABLE topics ADD COLUMN exam_id INTEGER NOT NULL DEFAULT 1 REFERENCES exams(id)"
                )
                connection.execute("ALTER TABLE skipped_days RENAME TO legacy_skipped_days")
                if previous_snapshot:
                    connection.execute("ALTER TABLE plan_snapshot RENAME TO legacy_plan_snapshot")

            for statement in SCHEMA.strip().rstrip(";").split(";"):
                connection.execute(statement)

            if migrating:
                connection.execute(
                    "INSERT INTO exams (id, name, exam_date, daily_minutes) "
                    "SELECT id, name, exam_date, daily_minutes FROM exam"
                )
                connection.execute(
                    "INSERT INTO skipped_days (exam_id, study_date) SELECT 1, study_date FROM legacy_skipped_days"
                )
                if previous_snapshot:
                    connection.execute(
                        "INSERT INTO plan_snapshot (exam_id, plan_date, assignments) "
                        "SELECT 1, plan_date, assignments FROM legacy_plan_snapshot"
                    )
                    connection.execute("DROP TABLE legacy_plan_snapshot")
                connection.execute("DROP TABLE legacy_skipped_days")
                connection.execute("DROP TABLE exam")

            connection.execute("INSERT OR IGNORE INTO exams (id) VALUES (1)")
    finally:
        connection.execute("PRAGMA foreign_keys = ON")


def table_exists(connection, name):
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone() is not None
