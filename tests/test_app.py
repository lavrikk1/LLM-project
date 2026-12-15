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

    def test_invalid_exam_fields_preserve_saved_settings(self):
        self.save_exam()
        fields = {"name": "Алгебра", "exam_date": "2027-01-15", "daily_minutes": "60"}
        cases = [
            ({"name": " "}, "Введите название экзамена."),
            ({"exam_date": "2027-W02-6"}, "Укажите дату экзамена."),
            ({"exam_date": "2027-02-29"}, "Укажите дату экзамена."),
            ({"daily_minutes": "60.5"}, "Дневной лимит должен составлять"),
        ]
        for change, message in cases:
            with self.subTest(change=change):
                page = self.client.post("/exam", data=fields | change, follow_redirects=True)
                self.assertIn(message, page.get_data(as_text=True))
                for value in fields.values():
                    self.assertIn(f'value="{value}"', page.get_data(as_text=True))


    def test_rejects_out_of_range_topic_identifier(self):
        fields = {"name": "Матрицы", "minutes": "30"}
        for action in ("edit", "delete"):
            response = self.client.post(f"/topics/{2**63}/{action}", data=fields)
            self.assertEqual(response.status_code, 404)

    def test_invalid_topic_duration_cannot_create_or_replace_topic(self):
        page = self.add_topic("Матрицы", "много")
        self.assertIn("Укажите положительное целое число минут.", page)
        self.add_topic("Матрицы", "40")
        response = self.client.post(
            "/topics/1/edit", data={"name": "Другое", "minutes": "0"}, follow_redirects=True
        )
        self.assertIn("Укажите положительное целое число минут.", response.get_data(as_text=True))
        self.assertIn("Матрицы", response.get_data(as_text=True))
        missing = self.client.post("/topics/99/edit", data={"name": "Матрицы", "minutes": "30"})
        self.assertEqual(missing.status_code, 404)


    def test_schedule_displays_daily_capacity_and_oversized_topic(self):
        from datetime import date
        from unittest.mock import patch

        with patch("app.date", wraps=date) as clock:
            clock.today.return_value = date(2027, 1, 13)
            self.save_exam()
            self.add_topic("Матрицы", "40")
            self.add_topic("Определители", "40")
            page = self.add_topic("Длинная тема", "90")
        schedule = page.split('id="schedule"', 1)[1]
        self.assertEqual(schedule.count("40 / 60 мин"), 2)
        self.assertIn('datetime="2027-01-13"', schedule)
        self.assertIn('datetime="2027-01-14"', schedule)
        self.assertNotIn('datetime="2027-01-15"', schedule)
        unscheduled = schedule.split("Не поместилось", 1)[1]
        self.assertIn("Длинная тема", unscheduled)
        self.assertIn("больше дневного лимита", unscheduled)
