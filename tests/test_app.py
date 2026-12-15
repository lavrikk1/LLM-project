import tempfile
import unittest
from pathlib import Path

from app import create_app


class PlannerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE": str(Path(directory.name) / "planner.sqlite3"),
                "WTF_CSRF_ENABLED": False,
            }
        )
        self.client = self.app.test_client()

    def save_exam(self, daily_minutes="60"):
        return self.client.post(
            "/exam",
            data={"name": "Алгебра", "exam_date": "2027-01-15", "daily_minutes": daily_minutes},
            follow_redirects=True,
        ).get_data(as_text=True)

    def test_saves_and_reloads_exam_settings(self):
        self.save_exam()
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('value="Алгебра"', page)
        self.assertIn('value="2027-01-15"', page)
        self.assertIn('value="60"', page)

    def test_rejects_zero_daily_limit(self):
        self.save_exam()
        page = self.save_exam("0")
        self.assertIn("Дневной лимит должен составлять от 1 до 1440 минут.", page)
        self.assertIn('value="60"', page)

    def add_topic(self, name, minutes):
        return self.client.post(
            "/topics", data={"name": name, "minutes": minutes}, follow_redirects=True
        ).get_data(as_text=True)

    def test_creates_edits_and_deletes_topic(self):
        page = self.add_topic("Матрицы", "40")
        self.assertIn("Матрицы", page)
        page = self.client.post(
            "/topics/1/edit", data={"name": "Определители", "minutes": "55"}, follow_redirects=True
        ).get_data(as_text=True)
        self.assertIn("Определители", page)
        self.assertIn("55 мин", page)
        self.assertNotIn("Матрицы", page)
        page = self.client.post("/topics/1/delete", follow_redirects=True).get_data(as_text=True)
        self.assertIn("Тем пока нет.", page)

    def test_rejects_blank_topic_name(self):
        page = self.add_topic("  ", "40")
        self.assertIn("Введите название темы.", page)
        self.assertIn("Тем пока нет.", page)
