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
