from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class Topic:
    id: int
    name: str
    minutes: int


@dataclass(frozen=True)
class StudyDay:
    date: date
    topics: list[Topic]
    minutes: int


def build_schedule(
    topics: list[Topic], start: date, exam_date: date, daily_minutes: int
) -> tuple[list[StudyDay], list[Topic]]:
    """Pack whole topics into the earliest available study days."""
    remaining = [topic for topic in topics if topic.minutes <= daily_minutes]
    days = []
    scheduled_ids = set()
    day = start
    while remaining and day < exam_date:
        selected = []
        minutes_left = daily_minutes
        next_day = []
        for topic in remaining:
            if topic.minutes <= minutes_left:
                selected.append(topic)
                scheduled_ids.add(topic.id)
                minutes_left -= topic.minutes
            else:
                next_day.append(topic)
        days.append(StudyDay(day, selected, daily_minutes - minutes_left))
        remaining = next_day
        day += timedelta(days=1)

    return days, [topic for topic in topics if topic.id not in scheduled_ids]
