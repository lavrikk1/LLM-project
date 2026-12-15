import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from app import create_app


class StablePlanTests(unittest.TestCase):
    def test_completion_and_restart_keep_remaining_topics_on_their_original_days(self):
        with tempfile.TemporaryDirectory() as directory:
            config = {
                "TESTING": True,
                "DATABASE": str(Path(directory) / "test.sqlite3"),
                "WTF_CSRF_ENABLED": False,
            }
            client = create_app(config).test_client()
            with patch("app.date", wraps=date) as clock:
                clock.today.return_value = date(2027, 1, 10)
                client.post("/exam", data={"name": "Алгебра", "exam_date": "2027-01-14", "daily_minutes": "60"})
                for name, minutes in [("Матрицы", "20"), ("Уравнения", "50"), ("Минусы", "60"), ("Плюсы", "20")]:
                    client.post("/topics", data={"name": name, "minutes": minutes})
                client.post("/topics/1/progress", data={"completed": "1"})
                restarted = create_app(config).test_client()
                schedule = restarted.get("/").get_data(as_text=True).split('id="schedule"', 1)[1]
                today, tomorrow = schedule.split('datetime="2027-01-11"', 1)
                self.assertIn("Плюсы", today)
                self.assertNotIn("Матрицы", schedule)
                self.assertNotIn("Уравнения", today)
                self.assertIn("Уравнения", tomorrow)
                restarted.post("/topics/4/progress", data={"completed": "1"})
                page = restarted.get("/").get_data(as_text=True).split('id="schedule"', 1)[1]
                self.assertNotIn('datetime="2027-01-10"', page)
                self.assertIn('datetime="2027-01-11"', page)

    def test_stale_skip_does_not_skip_an_empty_today_with_work_tomorrow(self):
        with tempfile.TemporaryDirectory() as directory:
            config = {
                "TESTING": True,
                "DATABASE": str(Path(directory) / "test.sqlite3"),
                "WTF_CSRF_ENABLED": False,
            }
            client = create_app(config).test_client()
            with patch("app.date", wraps=date) as clock:
                clock.today.return_value = date(2027, 1, 10)
                client.post("/exam", data={"name": "Алгебра", "exam_date": "2027-01-14", "daily_minutes": "60"})
                client.post("/topics", data={"name": "Первая тема", "minutes": "60"})
                client.post("/topics", data={"name": "Вторая тема", "minutes": "60"})
                client.post("/topics/1/progress", data={"completed": "1"})
                client.post("/schedule/today", data={"skip": "1", "day": "2027-01-10"})
                schedule = client.get("/").get_data(as_text=True).split('id="schedule"', 1)[1]
                self.assertIn('datetime="2027-01-11"', schedule)
                self.assertNotIn("Сегодня пропущено.", schedule)
