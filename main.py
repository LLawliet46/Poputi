import os
import secrets
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from datetime import date, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field, StrictInt, field_validator

from catalog import ROOT, MSK, initialize, render, schedule

ON_RAILWAY = bool(os.getenv("RAILWAY_PROJECT_ID"))
SECURE_COOKIE = ON_RAILWAY or os.getenv("POPUTI_HTTPS") == "1"
CHECK_MODE = not SECURE_COOKIE and os.getenv("POPUTI_CHECK") == "1"
DB_PATH = os.getenv("POPUTI_DB", str(ROOT / ("check.sqlite3" if CHECK_MODE else "poputi.sqlite3")))
hasher = PasswordHasher()


def connect():
    db = sqlite3.connect(DB_PATH, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def database():
    with closing(connect()) as db:
        yield db


@asynccontextmanager
async def lifespan(app):
    with closing(connect()) as db:
        initialize(db)
        if CHECK_MODE:
            # Отдельная локальная база для проверки через START.cmd.
            with db:
                db.execute(
                    "INSERT INTO users(email, password_hash) VALUES (?, ?) ON CONFLICT(email) DO NOTHING",
                    ("check17@example.org",
                     "$argon2id$v=19$m=65536,t=3,p=4$8IE4L30/5yGwp9oWZK3HAQ"
                     "$zWTFtVlAFf6R0ubpnO3/c8n6jvk7QHrhYCXWc2eOu0k")
                )
    yield


app = FastAPI(title="Попути · Автобусные билеты", version="1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"))


@app.get("/health", summary="Готовность сервиса")
def health(db=Depends(database)):
    db.execute("SELECT id FROM trips LIMIT 1").fetchone()
    return {"status": "ok"}


@app.exception_handler(RequestValidationError)
async def invalid(request, error):
    field = error.errors()[0]["loc"][-1]
    return JSONResponse({"detail": f"Проверьте значение поля «{field}»."}, status_code=422)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Booking(BaseModel):
    trip_id: StrictInt = Field(gt=0)
    day: date
    seat: StrictInt = Field(ge=1, le=32)
    passenger: str = Field(max_length=90)

    @field_validator("passenger")
    @classmethod
    def full_name(cls, value):
        names = value.split()
        if len(names) < 2 or not all(n.replace("-", "").isalpha() for n in names):
            raise ValueError("Укажите имя и фамилию")
        return " ".join(names)


class Message(BaseModel):
    sender: str = Field(max_length=70)
    email: EmailStr
    message: str = Field(max_length=1000)

    @field_validator("sender", "message")
    @classmethod
    def meaningful(cls, value, info):
        if len(value.strip()) < (2 if info.field_name == "sender" else 10):
            raise ValueError("Слишком короткий текст")
        return value.strip()


def session_user(sid: str | None = Cookie(None), db=Depends(database)):
    return db.execute("""
        SELECT users.id, email FROM users JOIN sessions ON users.id=sessions.user_id
        WHERE token=? AND expires>?
    """, (sid, int(time.time()))).fetchone()


def current_user(user=Depends(session_user)):
    if not user:
        raise HTTPException(401, "Войдите в личный кабинет.")
    return user


@app.get("/api/session", summary="Состояние входа")
def session(user=Depends(session_user)):
    return {"email": user["email"] if user else None}


@app.post("/api/register", status_code=201, summary="Регистрация")
def register(data: Credentials, db=Depends(database)):
    try:
        with db:
            db.execute("INSERT INTO users(email,password_hash) VALUES (?,?)",
                       (data.email.lower(), hasher.hash(data.password)))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Эта почта уже зарегистрирована. Выберите «Войти».")
    return {"created": True}


@app.post("/api/login", summary="Вход")
def login(data: Credentials, response: Response, db=Depends(database)):
    user = db.execute("SELECT * FROM users WHERE email=?", (data.email.lower(),)).fetchone()
    try:
        if not user:
            raise VerifyMismatchError()
        hasher.verify(user["password_hash"], data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Неверная почта или пароль.")
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with db:
        db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
        db.execute("INSERT INTO sessions VALUES (?,?,?)", (token, user["id"], now + 86400))
    response.set_cookie("sid", token, httponly=True, secure=SECURE_COOKIE,
                        samesite="lax", max_age=86400)
    return {"email": user["email"]}


@app.post("/api/logout", summary="Выход")
def logout(response: Response, sid: str | None = Cookie(None), db=Depends(database)):
    with db:
        db.execute("DELETE FROM sessions WHERE token=?", (sid,))
    response.delete_cookie("sid", secure=SECURE_COOKIE, httponly=True)
    return {"ok": True}


@app.get("/api/trips", summary="Расписание автобусов")
def trips(db=Depends(database)):
    return schedule(db)


@app.get("/api/trips/{trip_id}", summary="Сведения о рейсе")
def detail(trip_id: int, db=Depends(database)):
    rows = schedule(db, trip_id)
    if not rows:
        raise HTTPException(404, "Такого рейса нет в расписании.")
    return rows[0]


def check_day(day, trip):
    now = datetime.now(MSK)
    departure = datetime.strptime(trip["departure"], "%H:%M").time()
    if day < now.date() or (day == now.date() and departure <= now.time()):
        raise HTTPException(422, "Рейс уже отправился. Выберите другую дату.")
    if day > now.date() + timedelta(days=90):
        raise HTTPException(422, "Продажа открыта на 90 дней вперёд.")


@app.get("/api/trips/{trip_id}/seats", summary="Занятые места на дату")
def occupied(trip_id: int, day: date, db=Depends(database)):
    check_day(day, detail(trip_id, db))
    rows = db.execute("SELECT seat FROM tickets WHERE trip_id=? AND day=?",
                      (trip_id, day.isoformat()))
    return [row[0] for row in rows]


@app.post("/api/tickets", status_code=201, summary="Оформить билет")
def buy(data: Booking, user=Depends(current_user), db=Depends(database)):
    trip = detail(data.trip_id, db)
    check_day(data.day, trip)
    try:
        with db:
            ticket = db.execute("""
                INSERT INTO tickets(user_id,trip_id,day,seat,passenger,amount)
                VALUES (?,?,?,?,?,?)
            """, (user["id"], data.trip_id, data.day.isoformat(),
                  data.seat, data.passenger, trip["price"]))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Место только что заняли. Выберите другое.")
    return {"id": ticket.lastrowid, "amount": trip["price"]}


@app.get("/api/tickets", summary="Мои билеты")
def mine(user=Depends(current_user), db=Depends(database)):
    rows = db.execute("""
        SELECT k.id, k.day, k.seat, k.amount, k.passenger, t.departure,
               a.name AS start, b.name AS finish
        FROM tickets k JOIN trips t ON t.id=k.trip_id
        JOIN cities a ON a.id=t.origin JOIN cities b ON b.id=t.destination
        WHERE k.user_id=? ORDER BY k.id DESC
    """, (user["id"],))
    return {"email": user["email"], "tickets": [dict(row) for row in rows]}


@app.post("/api/feedback", status_code=201, summary="Принять обращение")
def feedback(data: Message, db=Depends(database)):
    with db:
        row = db.execute("INSERT INTO feedback(sender,email,message) VALUES (?,?,?)",
                         (data.sender, data.email, data.message))
    return {"id": row.lastrowid}


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def home(db=Depends(database)):
    return render(db, "index")


@app.get("/{page}.html", response_class=HTMLResponse, include_in_schema=False)
def page_view(page: str, id: int = 1, day: date | None = None, db=Depends(database)):
    if page not in ("index", "catalog", "trip", "order", "contacts"):
        raise HTTPException(404, "Страница не найдена.")
    trip = detail(id, db) if page in ("trip", "order") else None
    return render(db, page, trip=trip, day=day)
