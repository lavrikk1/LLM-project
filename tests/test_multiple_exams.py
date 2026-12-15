import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch

from app import create_app


class MultipleExamTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "test.sqlite3"
        self.config = {"TESTING": True, "DATABASE": str(self.database), "WTF_CSRF_ENABLED": False}

    def test_exam_switching_and_mutations_are_scoped_to_the_url(self):
        client = create_app(self.config).test_client()
        fields = {"exam_date": "2027-01-15", "daily_minutes": "60"}
        client.post("/exam", data=fields | {"name": "Математика"})
        new_exam = client.post("/exams", data=fields | {"name": "Русский", "daily_minutes": "30"})
        self.assertEqual(new_exam.status_code, 303)
        self.assertEqual(new_exam.location, "/exams/2")
        with patch("app.date", wraps=date) as clock:
            clock.today.return_value = date(2027, 1, 10)
            client.post("/exams/1/topics", data={"name": "Матрицы", "minutes": "20"})
            client.post("/exams/2/topics", data={"name": "Сочинение", "minutes": "20"})
            page = client.get("/exams/1").get_data(as_text=True)
            self.assertIn("20 / 60 мин", page)
            self.assertIn('href="/exams/2"', page)
            client.post("/exams/1/topics", data={"name": "Уравнения", "minutes": "20"})
            client.post("/exams/1/topics/1/progress", data={"completed": "1"})
            client.post("/exams/1/schedule/today", data={"skip": "1", "day": "2027-01-10"})
            for action, data in [
                ("progress", {"completed": "0"}),
                ("edit", {"name": "Чужая тема", "minutes": "25"}),
                ("delete", {}),
            ]:
                response = client.post(f"/exams/2/topics/1/{action}", data=data)
                self.assertEqual(response.status_code, 404)
            russian = client.get("/exams/2").get_data(as_text=True)
            self.assertIn("Сочинение", russian)
            self.assertIn("20 / 30 мин", russian)
            self.assertIn('datetime="2027-01-10"', russian)
            self.assertNotIn("Матрицы", russian)
            self.assertIn("Изучено 0 из 1", russian)
            maths = client.get("/exams/1").get_data(as_text=True)
            self.assertIn("Матрицы", maths)
            self.assertIn("Изучено 1 из 2", maths)
            self.assertIn("Сегодня пропущено.", maths)
            self.assertIn('datetime="2027-01-11"', maths)
            self.assertNotIn("Сегодня пропущено.", russian)
            self.assertNotIn("Сочинение", maths)

    def test_legacy_exam_topics_progress_and_skip_survive_migration(self):
        with closing(sqlite3.connect(self.database)) as database, database:
            database.executescript(
                """
                CREATE TABLE exam (id INTEGER PRIMARY KEY CHECK(id=1), name TEXT, exam_date TEXT, daily_minutes INTEGER);
                CREATE TABLE topics (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, minutes INTEGER);
                CREATE TABLE completed_topics (topic_id INTEGER PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE);
                CREATE TABLE skipped_days (study_date TEXT PRIMARY KEY);
                INSERT INTO exam VALUES (1, 'Математика', '2027-01-15', 60);
                INSERT INTO topics VALUES (1, 'Матрицы', 20), (2, 'Определители', 30);
                INSERT INTO completed_topics VALUES (1);
                INSERT INTO skipped_days VALUES ('2027-01-10');
                """
            )

        with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed database"):
            database.execute("SELECT 1")

        with patch("app.date", wraps=date) as clock:
            clock.today.return_value = date(2027, 1, 10)
            client = create_app(self.config).test_client()
            page = client.get("/exams/1").get_data(as_text=True)
            self.assertIn('value="Математика"', page)
            self.assertIn("Матрицы", page)
            self.assertIn("Изучено 1 из 2", page)
            schedule = page.split('id="schedule"', 1)[1]
            self.assertIn("Сегодня пропущено.", schedule)
            self.assertIn('datetime="2027-01-11"', schedule)
            self.assertIn("Определители", schedule)
            self.assertNotIn("Матрицы", schedule)
            self.assertEqual(create_app(self.config).test_client().get("/exams/1").status_code, 200)

    def test_existing_plan_snapshot_survives_migration(self):
        with closing(sqlite3.connect(self.database)) as database, database:
            database.executescript(
                """
                CREATE TABLE exam (id INTEGER PRIMARY KEY, name TEXT, exam_date TEXT, daily_minutes INTEGER);
                CREATE TABLE topics (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, minutes INTEGER);
                CREATE TABLE completed_topics (topic_id INTEGER PRIMARY KEY REFERENCES topics(id) ON DELETE CASCADE);
                CREATE TABLE skipped_days (study_date TEXT PRIMARY KEY);
                CREATE TABLE plan_snapshot (id INTEGER PRIMARY KEY, plan_date TEXT, assignments TEXT);
                INSERT INTO exam VALUES (1, 'Математика', '2027-01-15', 60);
                INSERT INTO topics VALUES (1, 'Матрицы', 20), (2, 'Уравнения', 50), (3, 'Плюсы', 20);
                INSERT INTO completed_topics VALUES (1);
                INSERT INTO plan_snapshot VALUES (1, '2027-01-10',
                    '[["2027-01-10", [1, 3]], ["2027-01-11", [2]]]');
                """
            )

        with self.assertRaisesRegex(sqlite3.ProgrammingError, "closed database"):
            database.execute("SELECT 1")

        with patch("app.date", wraps=date) as clock:
            clock.today.return_value = date(2027, 1, 10)
            page = create_app(self.config).test_client().get("/exams/1").get_data(as_text=True)
        schedule = page.split('id="schedule"', 1)[1]
        today, tomorrow = schedule.split('datetime="2027-01-11"', 1)
        self.assertIn("Плюсы", today)
        self.assertIn("Уравнения", tomorrow)
        self.assertNotIn("Матрицы", schedule)
