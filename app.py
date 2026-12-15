import json
import os
import secrets
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFProtect

from schedule import StudyDay, Topic, build_schedule


SCHEMA = """
CREATE TABLE IF NOT EXISTS exam (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    exam_date TEXT NOT NULL,
    daily_minutes INTEGER NOT NULL CHECK (daily_minutes BETWEEN 1 AND 1440)
);
CREATE TABLE IF NOT EXISTS topics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    minutes INTEGER NOT NULL CHECK (minutes > 0)
);
CREATE TABLE IF NOT EXISTS completed_topics (
    topic_id INTEGER PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS plan_snapshot (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    plan_date TEXT NOT NULL,
    assignments TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS skipped_days (
    study_date TEXT PRIMARY KEY
);
"""


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.getenv("EXAM_DATABASE") or str(Path(app.instance_path) / "exam.sqlite3"),
        SECRET_KEY=secrets.token_hex(32),
        TRUSTED_HOSTS=["127.0.0.1", "localhost", "::1"],
    )
    if test_config:
        app.config.update(test_config)

    CSRFProtect(app)

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        if connection := g.pop("db", None):
            connection.close()

    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    with app.app_context():
        db().executescript(SCHEMA)

    @app.get("/")
    def index():
        exam = db().execute("SELECT * FROM exam WHERE id = 1").fetchone()
        rows = db().execute(
            """
            SELECT topics.*, completed_topics.topic_id IS NOT NULL AS completed
            FROM topics LEFT JOIN completed_topics ON completed_topics.topic_id = topics.id
            ORDER BY topics.id
            """
        ).fetchall()
        pending = [Topic(row["id"], row["name"], row["minutes"]) for row in rows if not row["completed"]]
        today = date.today()
        skipped_today = db().execute(
            "SELECT 1 FROM skipped_days WHERE study_date = ?", (today.isoformat(),)
        ).fetchone() is not None

        days, unscheduled = [], []
        if exam:
            days, unscheduled = dated_plan(db(), exam, today, skipped_today, pending)
        return render_template(
            "index.html",
            exam=exam,
            topics=rows,
            completed_count=len(rows) - len(pending),
            today=today,
            can_skip_today=bool(exam and today.isoformat() < exam["exam_date"]),
            skipped_today=skipped_today,
            days=days,
            unscheduled=unscheduled,
        )

    @app.post("/exam")
    def save_exam():
        name = request.form.get("name", "").strip()
        if not name:
            flash("Введите название экзамена.", "error")
            return redirect(url_for("index"), code=303)
        try:
            raw_date = request.form.get("exam_date", "")
            exam_date = date.fromisoformat(raw_date).isoformat()
            if raw_date != exam_date:
                raise ValueError("Expected YYYY-MM-DD")
        except ValueError:
            flash("Укажите дату экзамена.", "error")
            return redirect(url_for("index"), code=303)
        try:
            daily_minutes = int(request.form.get("daily_minutes", ""))
        except ValueError:
            daily_minutes = 0
        if not 1 <= daily_minutes <= 1440:
            flash("Дневной лимит должен составлять от 1 до 1440 минут.", "error")
            return redirect(url_for("index"), code=303)

        connection = db()
        with connection:
            connection.execute(
                """
                INSERT INTO exam (id, name, exam_date, daily_minutes) VALUES (1, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    exam_date = excluded.exam_date,
                    daily_minutes = excluded.daily_minutes
                """,
                (name, exam_date, daily_minutes),
            )
            clear_plan(connection)
        flash("Настройки экзамена сохранены.", "success")
        return redirect(url_for("index"), code=303)

    @app.post("/topics")
    def add_topic():
        try:
            name, minutes = topic_fields()
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("index"), code=303)
        connection = db()
        with connection:
            connection.execute("INSERT INTO topics (name, minutes) VALUES (?, ?)", (name, minutes))
            clear_plan(connection)
        return redirect(url_for("index", _anchor="topics"), code=303)

    @app.post("/topics/<int(min=1,max=9223372036854775807):topic_id>/edit")
    def edit_topic(topic_id):
        try:
            name, minutes = topic_fields()
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("index"), code=303)
        connection = db()
        with connection:
            updated = connection.execute(
                "UPDATE topics SET name = ?, minutes = ? WHERE id = ?", (name, minutes, topic_id)
            )
            if updated.rowcount == 0:
                abort(404)
            clear_plan(connection)
        return redirect(url_for("index", _anchor=f"topic-{topic_id}"), code=303)

    @app.post("/topics/<int(min=1,max=9223372036854775807):topic_id>/delete")
    def delete_topic(topic_id):
        connection = db()
        with connection:
            deleted = connection.execute("DELETE FROM topics WHERE id = ?", (topic_id,))
            if deleted.rowcount:
                clear_plan(connection)
        return redirect(url_for("index", _anchor="topics"), code=303)

    @app.post("/topics/<int(min=1,max=9223372036854775807):topic_id>/progress")
    def update_progress(topic_id):
        completed = request.form.get("completed")
        if completed not in {"0", "1"}:
            abort(400)
        connection = db()
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            if completed == "1":
                remember_plan(connection, date.today(), topic_id)
                connection.execute(
                    """
                    INSERT INTO completed_topics (topic_id)
                    SELECT id FROM topics WHERE id = ?
                    ON CONFLICT(topic_id) DO NOTHING
                    """,
                    (topic_id,),
                )
            else:
                restored = connection.execute("DELETE FROM completed_topics WHERE topic_id = ?", (topic_id,))
                if restored.rowcount:
                    clear_plan(connection)
        return redirect(url_for("index", _anchor="schedule"), code=303)

    @app.post("/schedule/today")
    def update_today():
        today = date.today()
        skip = request.form.get("skip")
        if skip not in {"0", "1"}:
            abort(400)
        if request.form.get("day") != today.isoformat():
            flash("Дата изменилась. План обновлён на текущий день.", "error")
            return redirect(url_for("index"), code=303)

        connection = db()
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            if skip == "1":
                exam = connection.execute("SELECT * FROM exam WHERE id = 1").fetchone()
                pending = read_pending_topics(connection)
                days, _ = dated_plan(connection, exam, today, False, pending) if exam else ([], [])
                if not days or days[0].date != today:
                    return redirect(url_for("index", _anchor="schedule"), code=303)
                changed = connection.execute(
                    "INSERT INTO skipped_days (study_date) VALUES (?) ON CONFLICT(study_date) DO NOTHING",
                    (today.isoformat(),),
                )
            else:
                changed = connection.execute(
                    "DELETE FROM skipped_days WHERE study_date = ?", (today.isoformat(),)
                )
            if changed.rowcount:
                clear_plan(connection)
        return redirect(url_for("index", _anchor="schedule"), code=303)

    return app


def clear_plan(connection):
    connection.execute("DELETE FROM plan_snapshot")


def dated_plan(connection, exam, today, skipped, pending):
    snapshot = connection.execute(
        "SELECT assignments FROM plan_snapshot WHERE plan_date = ?", (today.isoformat(),)
    ).fetchone()
    if snapshot:
        by_id = {topic.id: topic for topic in pending}
        days = []
        for study_date, topic_ids in json.loads(snapshot["assignments"]):
            topics = [by_id.pop(topic_id) for topic_id in topic_ids if topic_id in by_id]
            if topics:
                days.append(StudyDay(date.fromisoformat(study_date), topics, sum(t.minutes for t in topics)))
        return days, list(by_id.values())

    exam_date = date.fromisoformat(exam["exam_date"])
    start = today + timedelta(days=1) if skipped and today < exam_date else today
    return build_schedule(pending, start, exam_date, exam["daily_minutes"])


def read_pending_topics(connection):
    return [
        Topic(**row)
        for row in connection.execute(
            """
            SELECT topics.id, topics.name, topics.minutes FROM topics
            LEFT JOIN completed_topics ON completed_topics.topic_id = topics.id
            WHERE completed_topics.topic_id IS NULL ORDER BY topics.id
            """
        )
    ]


def remember_plan(connection, today, topic_id):
    existing = connection.execute(
        "SELECT 1 FROM plan_snapshot WHERE plan_date = ?", (today.isoformat(),)
    ).fetchone()
    exam = connection.execute("SELECT * FROM exam WHERE id = 1").fetchone()
    if existing or not exam:
        return

    pending = read_pending_topics(connection)
    if all(topic.id != topic_id for topic in pending):
        return
    skipped = connection.execute(
        "SELECT 1 FROM skipped_days WHERE study_date = ?", (today.isoformat(),)
    ).fetchone()
    days, _ = dated_plan(connection, exam, today, skipped, pending)
    assignments = [[day.date.isoformat(), [topic.id for topic in day.topics]] for day in days]
    connection.execute(
        "INSERT OR REPLACE INTO plan_snapshot (id, plan_date, assignments) VALUES (1, ?, ?)",
        (today.isoformat(), json.dumps(assignments)),
    )


def topic_fields() -> tuple[str, int]:
    name = request.form.get("name", "").strip()
    if not name:
        raise ValueError("Введите название темы.")
    try:
        minutes = int(request.form.get("minutes", ""))
    except ValueError:
        minutes = 0
    if not 1 <= minutes < 2**63:
        raise ValueError("Укажите положительное целое число минут.")
    return name, minutes


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8000)
