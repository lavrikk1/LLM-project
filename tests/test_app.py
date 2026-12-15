import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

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

    def test_completed_topic_stays_out_of_plan_and_skipped_work_moves(self):
        with patch("app.date", wraps=date) as clock:
            clock.today.return_value = date(2027, 1, 12)
            self.save_exam()
            self.add_topic("Матрицы", "40")
            self.add_topic("Определители", "40")

            response = self.client.post(
                "/topics/1/progress", data={"completed": "1"}, follow_redirects=True
            )
            page = response.get_data(as_text=True)
            self.assertIn("Изучено 1 из 2", page)
            schedule = page.split('id="schedule"', 1)[1]
            self.assertNotIn("Матрицы", schedule)
            self.assertIn("Определители", schedule)
            self.assertIn('datetime="2027-01-12"', schedule)

            response = self.client.post(
                "/schedule/today", data={"skip": "1", "day": "2027-01-12"}, follow_redirects=True
            )
            schedule = response.get_data(as_text=True).split('id="schedule"', 1)[1]
            self.assertNotIn("Матрицы", schedule)
            self.assertIn("Определители", schedule)
            self.assertNotIn('datetime="2027-01-12"', schedule)
            self.assertIn('datetime="2027-01-13"', schedule)

            self.client.post("/schedule/today", data={"skip": "0", "day": "2027-01-12"})
            schedule = self.client.get("/").get_data(as_text=True).split('id="schedule"', 1)[1]
            self.assertIn('datetime="2027-01-12"', schedule)

            clock.today.return_value = date(2027, 1, 13)
            schedule = self.client.get("/").get_data(as_text=True).split('id="schedule"', 1)[1]
            self.assertNotIn('datetime="2027-01-12"', schedule)
            self.assertIn('datetime="2027-01-13"', schedule)
            self.assertIn("Определители", schedule)

            self.client.post("/topics/1/progress", data={"completed": "0"})
            schedule = self.client.get("/").get_data(as_text=True).split('id="schedule"', 1)[1]
            self.assertIn("Матрицы", schedule)

    def test_skipping_last_study_day_moves_remaining_topic_to_unscheduled(self):
        with patch("app.date", wraps=date) as clock:
            clock.today.return_value = date(2027, 1, 14)
            self.save_exam()
            self.add_topic("Матрицы", "40")
            page = self.client.post(
                "/schedule/today", data={"skip": "1", "day": "2027-01-14"}, follow_redirects=True
            ).get_data(as_text=True)
            unscheduled = page.split("Не поместилось", 1)[1]
            self.assertIn("Матрицы", unscheduled)

    def test_stale_skip_does_not_skip_the_current_day(self):
        with patch("app.date", wraps=date) as clock:
            clock.today.return_value = date(2027, 1, 13)
            self.save_exam()
            self.add_topic("Матрицы", "40")
            page = self.client.post(
                "/schedule/today", data={"skip": "1", "day": "2027-01-12"}, follow_redirects=True
            ).get_data(as_text=True)
            self.assertIn("Дата изменилась.", page)
            self.assertIn('datetime="2027-01-13"', page)
