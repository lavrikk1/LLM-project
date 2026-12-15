import unittest
from datetime import date, timedelta

from schedule import Topic, build_schedule


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.today = date(2027, 1, 10)
        self.tomorrow = self.today + timedelta(days=1)
        self.exam = self.today + timedelta(days=2)

    def test_two_forty_minute_topics_need_two_days_at_sixty_minute_limit(self):
        topics = [Topic(1, "Матрицы", 40), Topic(2, "Определители", 40)]
        days, unscheduled = build_schedule(topics, self.today, self.exam, 60)
        self.assertEqual([(day.date, day.minutes) for day in days], [(self.today, 40), (self.tomorrow, 40)])
        self.assertEqual([day.topics for day in days], [[topics[0]], [topics[1]]])
        self.assertEqual(unscheduled, [])

    def test_fills_remaining_time_and_reports_all_topics_that_do_not_fit(self):
        long, first, last, short = [
            Topic(1, "Длинная", 70),
            Topic(2, "Первая", 40),
            Topic(3, "Следующая", 40),
            Topic(4, "Короткая", 20),
        ]
        days, unscheduled = build_schedule([long, first, last, short], self.today, self.tomorrow, 60)
        self.assertEqual([day.topics for day in days], [[first, short]])
        self.assertEqual(unscheduled, [long, last])

    def test_never_schedules_on_exam_day(self):
        topic = Topic(1, "Тема", 20)
        self.assertEqual(build_schedule([topic], self.exam, self.exam, 60), ([], [topic]))
