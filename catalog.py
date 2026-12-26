"""Расписание автобусов. Все рейсы ежедневные, время московское."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parent
templates = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
MSK = timezone(timedelta(hours=3))

CITIES = [
    (0, "Санкт-Петербург", "Автовокзал на Обводном канале", 59.93, 30.32),
    (1, "Казань", "Центральный автовокзал", 55.79, 49.12),
    (2, "Нижний Новгород", "Автовокзал «Щербинки»", 56.33, 44.00),
    (3, "Ярославль", "Автовокзал на Московском проспекте", 57.63, 39.89),
    (4, "Владимир", "Автовокзал на Вокзальной площади", 56.13, 40.41),
    (5, "Тверь", "Автовокзал на улице Коминтерна", 56.86, 35.92),
    (6, "Москва", "Центральный автовокзал", 55.75, 37.62),
]
TRIPS = [
    (1, 6, 0, "21:30", 540, 1890, "Тверь, Великий Новгород"),
    (2, 6, 1, "19:00", 780, 2490, "Владимир, Нижний Новгород, Чебоксары"),
    (3, 6, 2, "08:15", 375, 1250, "Покров, Владимир, Гороховец"),
    (4, 6, 3, "09:30", 255, 990, "Переславль-Залесский, Ростов Великий"),
    (5, 6, 4, "11:20", 180, 790, "Покров, Петушки"),
    (6, 6, 5, "13:45", 165, 690, "Клин, Завидово"),
    (7, 0, 6, "22:00", 555, 1950, "Великий Новгород, Тверь"),
    (8, 1, 6, "18:15", 805, 2350, "Чебоксары, Нижний Новгород, Владимир"),
    (9, 2, 6, "10:00", 390, 1290, "Гороховец, Владимир, Покров"),
    (10, 3, 6, "08:00", 250, 950, "Ростов Великий, Переславль-Залесский"),
    (11, 4, 6, "07:45", 190, 810, "Петушки, Покров"),
    (12, 5, 6, "16:10", 160, 650, "Завидово, Клин"),
    (13, 5, 0, "12:00", 430, 1490, "Вышний Волочёк, Валдай"),
    (14, 0, 5, "10:20", 440, 1590, "Валдай, Вышний Волочёк"),
    (15, 2, 1, "14:00", 385, 1350, "Лысково, Чебоксары"),
    (16, 1, 2, "07:30", 395, 1390, "Чебоксары, Лысково"),
    (17, 4, 3, "09:15", 270, 840, "Суздаль, Иваново"),
    (18, 3, 4, "15:30", 280, 890, "Иваново, Суздаль"),
]


def initialize(db):
    db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
    with db:
        db.executemany("INSERT OR IGNORE INTO cities VALUES (?,?,?,?,?)", CITIES)
        db.executemany("INSERT OR IGNORE INTO trips VALUES (?,?,?,?,?,?,?)", TRIPS)


def schedule(db, trip_id=None):
    rows = db.execute("""
        SELECT t.*, a.name AS start, b.name AS finish,
               a.station AS boarding, b.station AS arrival, b.lat, b.lon
        FROM trips t JOIN cities a ON a.id=t.origin
                     JOIN cities b ON b.id=t.destination
        WHERE (? IS NULL OR t.id=?) ORDER BY t.id
    """, (trip_id, trip_id))
    result = []
    for row in rows:
        trip = dict(row)
        end = datetime.strptime(trip["departure"], "%H:%M") + timedelta(minutes=trip["minutes"])
        h, m = divmod(trip["minutes"], 60)
        trip["duration"] = f"{h} ч" + (f" {m} мин" if m else "")
        trip["end"] = end.strftime("%H:%M") + (" (+1 день)" if end.day > 1 else "")
        result.append(trip)
    return result


def render(db, page, level=3, trip=None, day=None):
    cities = db.execute("SELECT name FROM cities ORDER BY name").fetchall()
    trips = schedule(db) if page in ("index", "catalog") else []
    tomorrow = datetime.now(MSK).date() + timedelta(days=1)
    return templates.get_template(page + ".html").render(
        cities=[c[0] for c in cities], trips=trips, t=trip, page=page,
        level=level, day=day or tomorrow, seats=range(1, 33))
