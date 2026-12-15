import os
import secrets
import sqlite3
from datetime import date
from pathlib import Path

from flask import Flask, abort, flash, g, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFProtect

from schedule import Topic, build_schedule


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
        topics = [Topic(**row) for row in db().execute("SELECT * FROM topics ORDER BY id")]
        today = date.today()
        days, unscheduled = (
            build_schedule(topics, today, date.fromisoformat(exam["exam_date"]), exam["daily_minutes"])
            if exam
            else ([], [])
        )
        return render_template(
            "index.html", exam=exam, topics=topics, today=today, days=days, unscheduled=unscheduled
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
        flash("Настройки экзамена сохранены.", "success")
        return redirect(url_for("index"), code=303)

    @app.post("/topics")
    def add_topic():
        try:
            name, minutes = topic_fields()
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("index", _anchor="topics"), code=303)
        connection = db()
        with connection:
            connection.execute("INSERT INTO topics (name, minutes) VALUES (?, ?)", (name, minutes))
        return redirect(url_for("index", _anchor="topics"), code=303)

    @app.post("/topics/<int(min=1,max=9223372036854775807):topic_id>/edit")
    def edit_topic(topic_id):
        try:
            name, minutes = topic_fields()
        except ValueError as error:
            flash(str(error), "error")
            return redirect(url_for("index", _anchor=f"topic-{topic_id}"), code=303)
        connection = db()
        with connection:
            updated = connection.execute(
                "UPDATE topics SET name = ?, minutes = ? WHERE id = ?", (name, minutes, topic_id)
            )
            if updated.rowcount == 0:
                abort(404)
        return redirect(url_for("index", _anchor=f"topic-{topic_id}"), code=303)

    @app.post("/topics/<int(min=1,max=9223372036854775807):topic_id>/delete")
    def delete_topic(topic_id):
        connection = db()
        with connection:
            connection.execute("DELETE FROM topics WHERE id = ?", (topic_id,))
        return redirect(url_for("index", _anchor="topics"), code=303)

    return app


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
