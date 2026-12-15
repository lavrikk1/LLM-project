import json
import os
import secrets
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFProtect

from database import initialize_database
from schedule import StudyDay, Topic, build_schedule


TOPIC_ID = "<int(min=1,max=9223372036854775807):topic_id>"
EXAM_ID = "<int(min=1,max=9223372036854775807):exam_id>"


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
        initialize_database(db())

    @app.get("/")
    @app.get(f"/exams/{EXAM_ID}")
    def index(exam_id=1):
        connection = db()
        active_exam = find_exam(connection, exam_id)
        exams = connection.execute("SELECT id, name FROM exams ORDER BY id").fetchall()
        rows = exam_topics(connection, exam_id)
        today = date.today()
        exam = active_exam if active_exam["exam_date"] else None
        skipped_today = was_skipped(connection, exam_id, today)
        pending = pending_topics(rows)
        days, unscheduled = (
            dated_plan(connection, exam, today, skipped_today, pending) if exam else ([], [])
        )
        return render_template(
            "index.html",
            exam=exam,
            exam_id=exam_id,
            exams=exams,
            topics=rows,
            completed_count=len(rows) - len(pending),
            today=today,
            can_skip_today=bool(exam and today.isoformat() < exam["exam_date"]),
            skipped_today=skipped_today,
            days=days,
            unscheduled=unscheduled,
        )

    @app.post("/exam")
    @app.post(f"/exams/{EXAM_ID}/settings")
    def save_exam(exam_id=1):
        connection = db()
        find_exam(connection, exam_id)
        try:
            fields = exam_fields()
        except ValueError as error:
            flash(str(error), "error")
            return back_to_exam(exam_id)

        with connection:
            connection.execute(
                "UPDATE exams SET name = ?, exam_date = ?, daily_minutes = ? WHERE id = ?",
                (*fields, exam_id),
            )
            clear_plan(connection, exam_id)
        flash("Настройки экзамена сохранены.", "success")
        return back_to_exam(exam_id)

    @app.post("/exams")
    @app.post(f"/exams/{EXAM_ID}/new")
    def add_exam(exam_id=1):
        connection = db()
        find_exam(connection, exam_id)
        try:
            fields = exam_fields()
        except ValueError as error:
            flash(str(error), "error")
            return back_to_exam(exam_id)
        with connection:
            result = connection.execute(
                "INSERT INTO exams (name, exam_date, daily_minutes) VALUES (?, ?, ?)", fields
            )
        return back_to_exam(result.lastrowid)

    @app.post("/topics")
    @app.post(f"/exams/{EXAM_ID}/topics")
    def add_topic(exam_id=1):
        connection = db()
        find_exam(connection, exam_id)
        try:
            name, minutes = topic_fields()
        except ValueError as error:
            flash(str(error), "error")
            return back_to_exam(exam_id)
        with connection:
            connection.execute(
                "INSERT INTO topics (name, minutes, exam_id) VALUES (?, ?, ?)", (name, minutes, exam_id)
            )
            clear_plan(connection, exam_id)
        return back_to_exam(exam_id, "topics")

    @app.post(f"/topics/{TOPIC_ID}/edit")
    @app.post(f"/exams/{EXAM_ID}/topics/{TOPIC_ID}/edit")
    def edit_topic(topic_id, exam_id=1):
        connection = db()
        find_topic(connection, exam_id, topic_id)
        try:
            name, minutes = topic_fields()
        except ValueError as error:
            flash(str(error), "error")
            return back_to_exam(exam_id)
        with connection:
            updated = connection.execute(
                "UPDATE topics SET name = ?, minutes = ? WHERE id = ? AND exam_id = ?",
                (name, minutes, topic_id, exam_id),
            )
            if updated.rowcount == 0:
                abort(404)
            clear_plan(connection, exam_id)
        return back_to_exam(exam_id, f"topic-{topic_id}")

    @app.post(f"/topics/{TOPIC_ID}/delete")
    @app.post(f"/exams/{EXAM_ID}/topics/{TOPIC_ID}/delete")
    def delete_topic(topic_id, exam_id=1):
        connection = db()
        with connection:
            deleted = connection.execute(
                "DELETE FROM topics WHERE id = ? AND exam_id = ?", (topic_id, exam_id)
            )
            if deleted.rowcount == 0:
                abort(404)
            clear_plan(connection, exam_id)
        return back_to_exam(exam_id, "topics")

    @app.post(f"/topics/{TOPIC_ID}/progress")
    @app.post(f"/exams/{EXAM_ID}/topics/{TOPIC_ID}/progress")
    def update_progress(topic_id, exam_id=1):
        completed = request.form.get("completed")
        if completed not in {"0", "1"}:
            abort(400)
        connection = db()
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            find_topic(connection, exam_id, topic_id)
            if completed == "1":
                remember_plan(connection, find_exam(connection, exam_id), date.today(), topic_id)
                connection.execute(
                    "INSERT INTO completed_topics (topic_id) VALUES (?) ON CONFLICT(topic_id) DO NOTHING",
                    (topic_id,),
                )
            else:
                restored = connection.execute("DELETE FROM completed_topics WHERE topic_id = ?", (topic_id,))
                if restored.rowcount:
                    clear_plan(connection, exam_id)
        return back_to_exam(exam_id, "schedule")

    @app.post("/schedule/today")
    @app.post(f"/exams/{EXAM_ID}/schedule/today")
    def update_today(exam_id=1):
        connection = db()
        today = date.today()
        skip = request.form.get("skip")
        if skip not in {"0", "1"}:
            abort(400)
        if request.form.get("day") != today.isoformat():
            flash("Дата изменилась. План обновлён на текущий день.", "error")
            return back_to_exam(exam_id)

        with connection:
            connection.execute("BEGIN IMMEDIATE")
            exam = find_exam(connection, exam_id)
            if skip == "1":
                pending = pending_topics(exam_topics(connection, exam_id))
                days, _ = dated_plan(connection, exam, today, False, pending) if exam["exam_date"] else ([], [])
                if not days or days[0].date != today:
                    return back_to_exam(exam_id, "schedule")
                changed = connection.execute(
                    "INSERT INTO skipped_days (exam_id, study_date) VALUES (?, ?) "
                    "ON CONFLICT(exam_id, study_date) DO NOTHING",
                    (exam_id, today.isoformat()),
                )
            else:
                changed = connection.execute(
                    "DELETE FROM skipped_days WHERE exam_id = ? AND study_date = ?",
                    (exam_id, today.isoformat()),
                )
            if changed.rowcount:
                clear_plan(connection, exam_id)
        return back_to_exam(exam_id, "schedule")

    return app


def back_to_exam(exam_id, anchor=None):
    return redirect(url_for("index", exam_id=exam_id, _anchor=anchor), code=303)


def find_exam(connection, exam_id):
    exam = connection.execute("SELECT * FROM exams WHERE id = ?", (exam_id,)).fetchone()
    if exam is None:
        abort(404)
    return exam


def find_topic(connection, exam_id, topic_id):
    topic = connection.execute(
        "SELECT 1 FROM topics WHERE id = ? AND exam_id = ?", (topic_id, exam_id)
    ).fetchone()
    if topic is None:
        abort(404)


def exam_topics(connection, exam_id):
    return connection.execute(
        """
        SELECT topics.id, topics.name, topics.minutes, completed_topics.topic_id IS NOT NULL AS completed
        FROM topics LEFT JOIN completed_topics ON completed_topics.topic_id = topics.id
        WHERE topics.exam_id = ?
        ORDER BY topics.id
        """,
        (exam_id,),
    ).fetchall()


def pending_topics(rows):
    return [Topic(row["id"], row["name"], row["minutes"]) for row in rows if not row["completed"]]


def was_skipped(connection, exam_id, today):
    return connection.execute(
        "SELECT 1 FROM skipped_days WHERE exam_id = ? AND study_date = ?", (exam_id, today.isoformat())
    ).fetchone() is not None


def clear_plan(connection, exam_id):
    connection.execute("DELETE FROM plan_snapshot WHERE exam_id = ?", (exam_id,))


def dated_plan(connection, exam, today, skipped, pending):
    snapshot = connection.execute(
        "SELECT assignments FROM plan_snapshot WHERE exam_id = ? AND plan_date = ?",
        (exam["id"], today.isoformat()),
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


def remember_plan(connection, exam, today, topic_id):
    exam_id = exam["id"]
    existing = connection.execute(
        "SELECT 1 FROM plan_snapshot WHERE exam_id = ? AND plan_date = ?", (exam_id, today.isoformat())
    ).fetchone()
    if existing or not exam["exam_date"]:
        return
    pending = pending_topics(exam_topics(connection, exam_id))
    if all(topic.id != topic_id for topic in pending):
        return
    days, _ = dated_plan(connection, exam, today, was_skipped(connection, exam_id, today), pending)
    assignments = [[day.date.isoformat(), [topic.id for topic in day.topics]] for day in days]
    connection.execute(
        "INSERT OR REPLACE INTO plan_snapshot (exam_id, plan_date, assignments) VALUES (?, ?, ?)",
        (exam_id, today.isoformat(), json.dumps(assignments)),
    )


def exam_fields():
    name = request.form.get("name", "").strip()
    if not name:
        raise ValueError("Введите название экзамена.")
    raw_date = request.form.get("exam_date", "")
    try:
        exam_date = date.fromisoformat(raw_date).isoformat()
        if raw_date != exam_date:
            raise ValueError("Expected YYYY-MM-DD")
    except ValueError:
        raise ValueError("Укажите дату экзамена.") from None
    try:
        daily_minutes = int(request.form.get("daily_minutes", ""))
    except ValueError:
        daily_minutes = 0
    if not 1 <= daily_minutes <= 1440:
        raise ValueError("Дневной лимит должен составлять от 1 до 1440 минут.")
    return name, exam_date, daily_minutes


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
