import os
import secrets
import sqlite3
from datetime import date
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, url_for
from flask_wtf.csrf import CSRFProtect


SCHEMA = """
CREATE TABLE IF NOT EXISTS exam (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
    exam_date TEXT NOT NULL,
    daily_minutes INTEGER NOT NULL CHECK (daily_minutes BETWEEN 1 AND 1440)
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
        return render_template("index.html", exam=exam)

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

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8000)
