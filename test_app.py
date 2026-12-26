import secrets
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import main


class TicketTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        original = main.DB_PATH
        self.addCleanup(setattr, main, "DB_PATH", original)
        main.DB_PATH = str(Path(temp.name) / "test.sqlite3")
        self.a = self.enterContext(TestClient(main.app))
        self.b = self.enterContext(TestClient(main.app))
        self.date = datetime.now(main.MSK).date() + timedelta(days=1)
        self.data = dict(trip_id=1, day=str(self.date), seat=17, passenger="Анна Петрова")

    def login(self, client, name):
        data = {"email": name + "@example.org", "password": secrets.token_hex(12)}
        self.assertEqual(client.post("/api/register", json=data).status_code, 201)
        self.assertEqual(client.post("/api/login", json=data).status_code, 200)
        with closing(main.connect()) as db:
            row = db.execute("SELECT password_hash FROM users WHERE email=?", (data["email"],)).fetchone()
            self.assertTrue(row[0].startswith("$argon2id$"))
            self.assertTrue(main.hasher.verify(row[0], data["password"]))

    def test_schedule(self):
        self.assertEqual(len(self.a.get("/api/trips").json()), 18)
        self.assertEqual(self.a.get("/api/trips/1").json()["finish"], "Санкт-Петербург")
        self.assertEqual(self.a.get("/api/trips/100").status_code, 404)
        for page in ("index", "catalog", "trip", "order", "contacts"):
            self.assertEqual(self.a.get("/" + page + ".html").text.count("<h1>"), 1)

    def test_https_and_restart(self):
        data = {"email": "traveler@example.org", "password": secrets.token_hex(12)}
        with patch.object(main, "SECURE_COOKIE", True):
            with TestClient(main.app, base_url="https://testserver") as client:
                self.assertEqual(client.get("/health").json(), {"status": "ok"})
                self.assertEqual(client.post("/api/register", json=data).status_code, 201)
                login = client.post("/api/login", json=data)
                self.assertIn("Secure", login.headers["set-cookie"])
                self.assertEqual(client.post("/api/tickets", json=self.data).status_code, 201)
            with TestClient(main.app, base_url="https://testserver") as client:
                self.assertEqual(client.post("/api/login", json=data).status_code, 200)
                self.assertEqual(client.get("/api/tickets").json()["tickets"][0]["seat"], 17)
                client.post("/api/logout")
                self.assertEqual(client.get("/api/tickets").status_code, 401)

    def test_account(self):
        self.assertEqual(self.a.get("/api/tickets").status_code, 401)
        self.assertEqual(self.a.post("/api/tickets", json=self.data).status_code, 401)
        self.login(self.a, "anna")
        self.assertEqual(self.a.post("/api/tickets", json=self.data).status_code, 201)
        self.login(self.b, "boris")
        self.assertEqual(self.b.get("/api/tickets").json()["tickets"], [])
        self.assertEqual(self.a.get("/api/tickets").json()["tickets"][0]["amount"], 1890)
        self.a.post("/api/logout")
        self.assertEqual(self.a.get("/api/tickets").status_code, 401)

    def test_same_seat(self):
        self.login(self.a, "anna")
        self.login(self.b, "boris")
        with ThreadPoolExecutor(2) as pool:
            codes = pool.map(lambda client: client.post("/api/tickets", json=self.data).status_code,
                             [self.a, self.b])
            self.assertEqual(sorted(codes), [201, 409])
        self.assertEqual(self.a.get(f"/api/trips/1/seats?day={self.date}").json(), [17])
        for changes in ({"day": str(self.date + timedelta(days=1))}, {"trip_id": 2}):
            self.assertEqual(self.b.post("/api/tickets", json=self.data | changes).status_code, 201)

    def test_invalid_booking(self):
        self.login(self.a, "anna")
        for changes in ({"day": "2000-01-01"}, {"day": str(self.date + timedelta(days=90))},
                        {"seat": 0}, {"seat": 33}, {"passenger": "А"}):
            self.assertEqual(self.a.post("/api/tickets", json=self.data | changes).status_code, 422)

    def test_feedback(self):
        data = dict(sender="Анна", email="anna@example.org", message="Где находится остановка?")
        self.assertEqual(self.a.post("/api/feedback", json=data).status_code, 201)
        self.assertEqual(self.a.post("/api/feedback", json=data | {"message": "?"}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
