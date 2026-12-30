"""End-to-end API tests against a real server and a throw-away database.

Run:  python -m unittest discover -s tests -v
"""
import datetime as dt
import http.cookiejar
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

TMP = tempfile.mkdtemp()
os.environ["DB_PATH"] = str(Path(TMP) / "test.sqlite3")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from glowdesk import security                     # noqa: E402
from glowdesk.api import Handler                  # noqa: E402
from glowdesk.db import connect, migrate          # noqa: E402
from glowdesk.seed import ADMIN_EMAIL, ADMIN_PASSWORD, DEMO_ACCOUNTS, DEMO_PASSWORD, seed  # noqa: E402

TODAY = dt.date.today().isoformat()


class Client:
    def __init__(self, base):
        self.base, self.csrf = base, ""
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, path, method="GET", body=None, headers=None):
        h = {"Content-Type": "application/json", "X-App": "glowdesk", "X-CSRF-Token": self.csrf, **(headers or {})}
        data = None if method == "GET" else json.dumps(body or {}).encode()
        try:
            with self.opener.open(urllib.request.Request(self.base + path, data=data, headers=h, method=method)) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def login(self, email, password):
        status, _ = self.call("/api/login", "POST", {"email": email, "password": password})
        if status == 200:
            self.csrf = self.call("/api/bootstrap")[1]["user"]["csrf"]
        return status

    def items(self, resource):
        return self.call("/api/records/" + resource)[1]["items"]


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        migrate()
        seed()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        security._attempts.clear()

    def client(self, role="admin"):
        c = Client(self.base)
        if role:
            email, password = (ADMIN_EMAIL, ADMIN_PASSWORD) if role == "admin" else (DEMO_ACCOUNTS[role], DEMO_PASSWORD)
            self.assertEqual(c.login(email, password), 200)
        return c

    def test_sign_in_required_and_csrf(self):
        anonymous = self.client(None)
        self.assertEqual(anonymous.call("/api/records/students")[0], 401)
        admin = self.client()
        admin.csrf = "wrong"
        self.assertEqual(admin.call("/api/records/inventory", "POST", {})[1]["error"], "err.csrf")

    def test_login_is_rate_limited(self):
        c = self.client(None)
        codes = [c.login(ADMIN_EMAIL, "bad") for _ in range(6)]
        self.assertEqual(codes[-1], 429)

    def test_passwords_are_hashed(self):
        with connect() as db:
            for row in db.execute("SELECT password FROM users"):
                self.assertNotIn("Demo2026", row[0])
                self.assertEqual(len(row[0].split(":")[0]), 64)

    def test_static_files_cannot_escape(self):
        for path in ("/../server.py", "/%2e%2e/server.py", "/instance/academy.sqlite3", "/.env"):
            try:
                self.assertEqual(urllib.request.urlopen(self.base + path).status, 404, path)
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 404, path)

    def test_every_module_crud(self):
        a = self.client()
        course = a.call("/api/records/courses", "POST", {"name": "Test Course", "category": "Makeup", "level": "Beginner", "weeks": 4, "fee": 1000, "status": "Active"})[1]["id"]
        teacher = a.call("/api/records/instructors", "POST", {"full_name": "Test Teacher", "status": "Active"})[1]["id"]
        cases = {
            "students": {"full_name": "Test Student", "phone": "+251 911 222 333", "status": "Active"},
            "instructors": {"full_name": "Second Teacher", "status": "Active"},
            "staff": {"full_name": "Test Staff", "status": "Active"},
            "modules": {"course_id": course, "name": "Module", "hours": 3},
            "classes": {"name": "Test Class", "course_id": course, "instructor_id": teacher, "start_date": TODAY, "end_date": TODAY, "capacity": 1},
            "inventory": {"item_name": "Sponge", "category": "Tools", "quantity": 5, "unit": "pieces"},
            "announcements": {"title": "Hello", "audience": "all"},
        }
        for name, body in cases.items():
            status, made = a.call(f"/api/records/{name}", "POST", body)
            self.assertEqual(status, 201, (name, made))
            self.assertEqual(a.call(f"/api/records/{name}/{made['id']}", "PUT", body)[0], 200, name)
            self.assertEqual(a.call(f"/api/records/{name}/{made['id']}", "DELETE")[0], 200, name)
        self.assertEqual(a.call(f"/api/records/courses/{course}", "DELETE")[0], 200)

    def test_validation(self):
        a = self.client()
        self.assertEqual(a.call("/api/records/students", "POST", {})[1]["error"], "err.required")
        bad = {"full_name": "X", "phone": "abc", "status": "Active"}
        self.assertEqual(a.call("/api/records/students", "POST", bad)[1]["error"], "err.phone")

    def test_admission_fees_attendance_assessment_certificate(self):
        a = self.client()
        course = a.call("/api/records/courses", "POST", {"name": "Flow", "category": "Makeup", "level": "Beginner", "weeks": 4, "fee": 900, "status": "Active"})[1]["id"]
        module = a.call("/api/records/modules", "POST", {"course_id": course, "name": "Only module"})[1]["id"]
        teacher = a.call("/api/records/instructors", "POST", {"full_name": "Flow Teacher", "status": "Active"})[1]["id"]
        klass = a.call("/api/records/classes", "POST", {"name": "Flow Class", "course_id": course, "instructor_id": teacher, "start_date": TODAY, "end_date": TODAY, "capacity": 1})[1]["id"]
        first, second = (a.call("/api/records/students", "POST", {"full_name": n, "phone": "0911000000", "status": "Applicant"})[1]["id"] for n in ("One", "Two"))
        status, made = a.call("/api/records/enrollments", "POST", {"student_id": first, "class_id": klass, "enrolled_on": TODAY, "installment_count": 3, "status": "Active"})
        self.assertEqual(status, 201, made)
        eid = made["id"]
        full = a.call("/api/records/enrollments", "POST", {"student_id": second, "class_id": klass, "enrolled_on": TODAY, "installment_count": 1, "status": "Active"})
        self.assertEqual(full[1]["error"], "err.class_full")
        plan = [i for i in a.items("installments") if i["enrollment_id"] == eid]
        self.assertEqual((len(plan), sum(i["amount"] for i in plan)), (3, 900))
        self.assertEqual(a.call("/api/certificates/issue", "POST", {"enrollment_id": eid})[1]["error"], "err.not_eligible")
        pay = {"enrollment_id": eid, "amount": 1000, "payment_date": TODAY, "method": "Cash"}
        self.assertEqual(a.call("/api/records/payments", "POST", pay)[1]["error"], "err.overpay")
        self.assertEqual(a.call("/api/records/payments", "POST", {**pay, "amount": 900})[0], 201)
        self.assertEqual(a.call("/api/attendance-sheet", "POST", {"date": TODAY, "marks": {str(eid): "Present"}})[0], 200)
        grade = {"enrollment_id": eid, "module_id": module, "assessment_date": TODAY, "technique": 20, "hygiene": 20, "creativity": 20, "client_care": 20}
        self.assertEqual(a.call("/api/records/assessments", "POST", grade)[0], 201)
        status, cert = a.call("/api/certificates/issue", "POST", {"enrollment_id": eid})
        self.assertEqual(status, 201, cert)
        found = self.client(None).call("/api/verify?no=" + cert["certificate_no"])[1]["certificate"]
        self.assertEqual(found["student"], "One")
        self.assertEqual(next(s for s in a.items("students") if s["id"] == first)["status"], "Graduated")
        self.assertEqual(a.call(f"/api/records/students/{first}", "DELETE")[1]["error"], "err.in_use")

    def test_timetable_clash(self):
        a = self.client()
        session = a.items("timetable")[0]
        body = {k: session[k] for k in ("class_id", "weekday", "start_time", "end_time", "room")}
        self.assertEqual(a.call("/api/records/timetable", "POST", body)[1]["error"], "err.clash")

    def test_roles(self):
        student, instructor, staff = self.client("student"), self.client("instructor"), self.client("staff")
        self.assertEqual({e["student_id_label"] for e in student.items("enrollments")}, {"Maya Bekele"})
        self.assertEqual({p["student_label"] for p in student.items("payments")}, {"Maya Bekele"})
        for path in ("/api/records/students", "/api/records/inventory", "/api/users", "/api/reports/payments"):
            self.assertEqual(student.call(path)[0], 403, path)
        self.assertEqual(instructor.call("/api/records/payments")[0], 403)
        self.assertNotIn("balance", instructor.items("enrollments")[0])
        other = next(e for e in self.client().items("enrollments") if e["class_id_label"] == "Morning Hair Class")
        mark = {"enrollment_id": other["id"], "attendance_date": TODAY, "status": "Present"}
        self.assertEqual(instructor.call("/api/records/attendance", "POST", mark)[0], 403)
        self.assertEqual(staff.call("/api/users")[0], 403)
        self.assertEqual(staff.call("/api/records/courses", "POST", {})[0], 403)
        for c in (student, instructor, staff, self.client()):
            for path in ("/api/dashboard", "/api/notifications", "/api/progress"):
                self.assertEqual(c.call(path)[0], 200, path)

    def test_reports(self):
        a = self.client()
        for name in ("payments", "balances", "attendance", "performance", "enrollment", "stock"):
            status, data = a.call("/api/reports/" + name)
            self.assertEqual(status, 200, name)
            self.assertTrue(data["rows"], name)

    def test_register_recover_and_disable(self):
        new = self.client(None)
        form = {"full_name": "New Person", "email": "new@example.com", "phone": "0911999999", "password": "Secret123", "confirm_password": "Secret123", "role": "student"}
        self.assertEqual(new.call("/api/register", "POST", {**form, "password": "short", "confirm_password": "short"})[1]["error"], "err.weak_password")
        boss = {**form, "email": "boss@example.com", "role": "admin"}
        self.assertTrue(new.call("/api/register", "POST", boss)[1]["pending"])
        self.assertIsNone(new.call("/api/bootstrap")[1]["user"])
        self.assertEqual(new.call("/api/login", "POST", boss)[1]["error"], "err.inactive")
        self.assertEqual(new.call("/api/register", "POST", form)[0], 201)
        self.assertEqual(new.call("/api/bootstrap")[1]["user"]["role"], "student")
        self.assertEqual(new.call("/api/forgot", "POST", {"email": "new@example.com"})[0], 200)
        admin = self.client()
        uid = next(u["id"] for u in admin.call("/api/users")[1]["items"] if u["email"] == "new@example.com")
        code = admin.call(f"/api/users/{uid}/reset-code", "POST")[1]["code"]
        self.assertEqual(new.call("/api/reset", "POST", {"email": "new@example.com", "code": "WRONG", "password": "Changed123"})[1]["error"], "err.code")
        self.assertEqual(new.call("/api/reset", "POST", {"email": "new@example.com", "code": code, "password": "Changed123"})[0], 200)
        self.assertEqual(self.client(None).login("new@example.com", "Changed123"), 200)
        admin.call(f"/api/users/{uid}/toggle", "POST")
        self.assertEqual(self.client(None).login("new@example.com", "Changed123"), 403)


if __name__ == "__main__":
    unittest.main()
