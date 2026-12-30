import json
import mimetypes
import secrets
import smtplib
import sqlite3
import sys
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from . import config, services
from . import resources as R
from .db import connect, insert, one, rows, update
from .security import (ApiError, check_strength, clear_throttle, create_session, email_enabled, hash_password, keyed,
                       send_reset_email, session_user, throttle, verify_password)

STATIC = (config.ROOT / "static").resolve()
PROFILE_FIELDS = ("phone", "gender", "birth_date", "address", "emergency_contact", "skin_notes")
DUMMY_HASH = hash_password("not-a-real-password-1")
CSP = ("default-src 'self'; img-src 'self' https://burst.shopifycdn.com data:; style-src 'self' 'unsafe-inline'; "
       "script-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def text(body, key, limit=200):
    return str(body.get(key) or "").strip()[:limit]


def public_info(c):
    cfg = services.settings(c)
    return {"settings": cfg, "courses": rows(c, "SELECT id,name,name_am,category,weeks,fee,description,description_am FROM courses WHERE status='Active'"),
            "email_reset": email_enabled()}


def meta(user):
    out = {}
    for name, res in R.RESOURCES.items():
        role = user["role"]
        if role in res["read"]:
            columns = res["columns"]
            if role == "instructor" and name == "enrollments":
                columns = [col for col in columns if col not in ("fee", "paid", "balance")]
            out[name] = {"fields": res["fields"], "columns": columns,
                         "can": {k: role in res[k] for k in ("create", "update", "delete")}}
    return out


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version = "GlowDesk", ""

    def log_message(self, *args):
        pass

    def send(self, status, payload, content_type="application/json; charset=utf-8", cookie=None):
        data = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store" if content_type.startswith("application/json") else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        if cookie is not None:
            age = 43200 if cookie else 0
            secure = "; Secure" if config.COOKIE_SECURE else ""
            self.send_header("Set-Cookie", f"glowdesk={cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age={age}{secure}")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def token(self):
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except Exception:
            return ""
        return jar["glowdesk"].value if "glowdesk" in jar else ""

    def do_GET(self):
        url = urlparse(self.path)
        if url.path.startswith("/api/"):
            return self.handle_api("GET", url)
        relative = "index.html" if url.path == "/" else url.path.lstrip("/")
        target = (STATIC / relative).resolve()
        if STATIC not in target.parents or not target.is_file():
            return self.send(404, {"error": "err.not_found"})
        kind = {".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".css": "text/css; charset=utf-8",
                ".html": "text/html; charset=utf-8"}.get(target.suffix) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send(200, target.read_bytes(), kind)

    def do_POST(self):
        self.handle_api("POST", urlparse(self.path))

    def do_PUT(self):
        self.handle_api("PUT", urlparse(self.path))

    def do_DELETE(self):
        self.handle_api("DELETE", urlparse(self.path))

    def handle_api(self, method, url):
        cookie = None
        try:
            body = {}
            if method != "GET":
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 <= size <= 100_000:
                    raise ApiError("err.too_large", 413)
                raw = self.rfile.read(size)
                if self.headers.get("X-App") != "glowdesk":
                    raise ApiError("err.bad_request", 403)
                body = json.loads(raw or b"{}")
                if not isinstance(body, dict):
                    raise ApiError("err.bad_request")
            with connect() as c:
                status, payload, cookie = self.route(c, method, url, body)
            self.send(status, payload, cookie=cookie)
        except ApiError as e:
            self.send(e.status, {"error": e.key, "params": e.params})
        except sqlite3.IntegrityError as e:
            self.send(409, {"error": "err.duplicate" if "UNIQUE" in str(e) else "err.in_use"})
        except (ValueError, TypeError, KeyError, OverflowError):
            self.send(400, {"error": "err.bad_request"})
        except Exception as e:  # keep the server alive and hide internals from the browser
            print("Server error:", repr(e), file=sys.stderr)
            self.send(500, {"error": "err.server"})

    def route(self, c, method, url, body):
        parts = url.path.strip("/").split("/")[1:]
        head = parts[0] if parts else ""
        user = session_user(c, self.token())
        ip = self.client_address[0]

        def ok(data=None, token=None, status=200):
            return status, data if data is not None else {"ok": True}, token

        # ---- public endpoints ----
        if method == "GET" and head in ("bootstrap", "me"):
            public_user = {k: user[k] for k in ("id", "name", "email", "role", "temporary", "csrf")} if user else None
            return ok({"user": public_user, "meta": meta(user) if user else {}, **public_info(c),
                       # One-click sample sign-in: this computer only, and only until the administrator password is changed.
                       "demo": ip in ("127.0.0.1", "::1") and not config.COOKIE_SECURE and not self.headers.get("X-Forwarded-For")
                       and bool(one(c, "SELECT 1 x FROM users WHERE email='admin@glowdesk.local' AND temporary=1"))
                       and bool(one(c, "SELECT 1 x FROM users WHERE email='maya@example.com'"))})
        if method == "GET" and head == "verify":
            number = parse_qs(url.query).get("no", [""])[0].strip().upper()[:40]
            found = one(c, "SELECT ce.certificate_no, ce.issue_date, ce.status, s.full_name AS student, co.name AS course, co.name_am AS course_am FROM certificates ce "
                           "JOIN enrollments e ON e.id=ce.enrollment_id JOIN students s ON s.id=e.student_id JOIN classes k ON k.id=e.class_id "
                           "JOIN courses co ON co.id=k.course_id WHERE ce.certificate_no=?", (number,))
            return ok({"certificate": found})
        if method == "POST" and head == "login":
            email = text(body, "email").lower()
            throttle(f"login:{ip}:{email}")
            account = one(c, "SELECT * FROM users WHERE email=?", (email,))
            valid = verify_password(str(body.get("password") or "")[:128], account["password"] if account else DUMMY_HASH)
            if not (account and valid):
                raise ApiError("err.login", 401)
            if not account["active"]:
                raise ApiError("err.inactive", 403)
            clear_throttle(f"login:{ip}:{email}")
            return ok(token=create_session(c, account["id"]))
        if method == "POST" and head == "register":
            throttle(f"register:{ip}", limit=5, window=600)
            values = {f["name"]: R.parse(f, body.get(f["name"])) for f in
                      (R.F("full_name", required=True), R.F("email", "email", True), R.F("phone", "phone", True), R.ref("interest_course_id", "courses", False))}
            password = str(body.get("password") or "")
            check_strength(password)
            if password != str(body.get("confirm_password") or ""):
                raise ApiError("err.mismatch")
            if one(c, "SELECT 1 x FROM users WHERE email=?", (values["email"],)):
                raise ApiError("err.email_taken", 409)
            role = str(body.get("role") or "student")
            if role not in ("student", "instructor", "staff", "admin"):
                raise ApiError("err.bad_request")
            # Only students get in at once. Other roles wait for an administrator, so nobody can grant themselves access.
            user_id = insert(c, "users", name=values["full_name"], email=values["email"], password=hash_password(password), role=role, active=int(role == "student"))
            if role != "student":
                if role != "admin":
                    values.pop("interest_course_id", None)
                    extra = {"status": "Active"}
                    insert(c, role + "s" if role == "instructor" else role, user_id=user_id, full_name=values["full_name"], email=values["email"], phone=values["phone"], **extra)
                return ok({"pending": True}, status=201)
            insert(c, "students", user_id=user_id, status="Applicant", **values)
            return ok(token=create_session(c, user_id), status=201)
        if method == "POST" and head == "forgot":
            throttle(f"forgot:{ip}", limit=5, window=600)
            account = one(c, "SELECT * FROM users WHERE email=? AND active=1", (text(body, "email").lower(),))
            if account:  # the reply is the same either way, so accounts cannot be discovered
                c.execute("DELETE FROM resets WHERE user_id=?", (account["id"],))
                if email_enabled():
                    code = secrets.token_hex(4).upper()
                    insert(c, "resets", user_id=account["id"], code_hash=keyed(code), expires=int(time.time()) + 1800)
                    try:
                        send_reset_email(account["email"], code)
                    except (OSError, smtplib.SMTPException) as e:
                        print("Email could not be sent:", e, file=sys.stderr)
                else:
                    insert(c, "resets", user_id=account["id"])
            return ok()
        if method == "POST" and head == "reset":
            email = text(body, "email").lower()
            throttle(f"reset:{ip}:{email}")
            password = str(body.get("password") or "")
            check_strength(password)
            row = one(c, "SELECT r.*, u.id AS uid FROM resets r JOIN users u ON u.id=r.user_id WHERE u.email=? AND r.code_hash=? AND r.expires>?",
                      (email, keyed(text(body, "code").upper()), int(time.time())))
            if not row:
                raise ApiError("err.code")
            update(c, "users", row["uid"], password=hash_password(password), temporary=0)
            c.execute("DELETE FROM resets WHERE user_id=?", (row["uid"],))
            c.execute("DELETE FROM sessions WHERE user_id=?", (row["uid"],))
            return ok()

        # ---- everything below needs a signed-in user ----
        if not user:
            raise ApiError("err.signin", 401)
        if method != "GET" and self.headers.get("X-CSRF-Token") != user["csrf"]:
            raise ApiError("err.csrf", 403)
        role = user["role"]

        if head == "logout" and method == "POST":
            c.execute("DELETE FROM sessions WHERE token_hash=?", (user["token_hash"],))
            return ok(token="")
        if head == "password" and method == "POST":
            account = one(c, "SELECT password FROM users WHERE id=?", (user["id"],))
            throttle(f"password:{user['id']}")
            if not verify_password(str(body.get("current_password") or ""), account["password"]):
                raise ApiError("err.current_password")
            password = str(body.get("password") or "")
            check_strength(password)
            if password != str(body.get("confirm_password") or ""):
                raise ApiError("err.mismatch")
            update(c, "users", user["id"], password=hash_password(password), temporary=0)
            c.execute("DELETE FROM sessions WHERE user_id=? AND token_hash!=?", (user["id"], user["token_hash"]))
            return ok()
        if head == "profile" and role == "student":
            record = one(c, "SELECT * FROM students WHERE user_id=?", (user["id"],))
            if not record:
                raise ApiError("err.not_found", 404)
            fields = [f for f in R.RESOURCES["students"]["fields"] if f["name"] in PROFILE_FIELDS]
            if method == "PUT":
                update(c, "students", record["id"], **{f["name"]: R.parse(f, body.get(f["name"])) for f in fields})
                return ok()
            return ok({"fields": fields, "record": {key: record[key] for key in PROFILE_FIELDS}})
        if head == "dashboard" and method == "GET":
            return ok(services.dashboard(c, user))
        if head == "notifications" and method == "GET":
            return ok({"items": services.notifications(c, user)})
        if head == "progress" and method == "GET":
            return ok({"items": services.progress(c, user)})
        if head == "reports" and method == "GET" and len(parts) == 2:
            query = parse_qs(url.query)
            return ok(services.report(c, user, parts[1], query.get("from", [""])[0], query.get("to", [""])[0]))
        if head == "options" and method == "GET" and len(parts) == 2:
            name = parts[1]
            if name not in R.RESOURCES:
                raise ApiError("err.not_found", 404)
            allowed = role in R.RESOURCES[name]["read"] or name == "instructors" and role == "instructor"
            if not allowed:
                raise ApiError("err.forbidden", 403)
            return ok({"items": R.options(c, user, name)})
        if head == "records" and len(parts) >= 2:
            name = parts[1]
            if name not in R.RESOURCES:
                raise ApiError("err.not_found", 404)
            row_id = int(parts[2]) if len(parts) == 3 else None
            if method == "GET" and row_id is None:
                if role not in R.RESOURCES[name]["read"]:
                    raise ApiError("err.forbidden", 403)
                return ok({"items": R.list_records(c, user, name)})
            if method == "POST" and row_id is None:
                return ok({"id": R.save(c, user, name, body)}, status=201)
            if method == "PUT" and row_id:
                R.save(c, user, name, body, row_id)
                return ok()
            if method == "DELETE" and row_id:
                R.remove(c, user, name, row_id)
                return ok()
        if head == "attendance-sheet" and method == "POST":
            marks = body.get("marks")
            if not isinstance(marks, dict):
                raise ApiError("err.bad_request")
            for enrollment_id, status in marks.items():
                values = {"enrollment_id": enrollment_id, "attendance_date": body.get("date"), "status": status}
                old = one(c, "SELECT id, notes FROM attendance WHERE enrollment_id=? AND attendance_date=?", (int(enrollment_id), body.get("date")))
                if old:
                    values["notes"] = old["notes"]
                R.save(c, user, "attendance", values, old["id"] if old else None)
            return ok()
        if head == "certificates" and method == "POST" and len(parts) == 2 and parts[1] == "issue":
            return ok({"certificate_no": services.issue_certificate(c, user, int(body.get("enrollment_id")))}, status=201)

        # ---- administrator only ----
        if role != "admin":
            raise ApiError("err.forbidden", 403)
        if head == "settings" and method == "PUT":
            for key in ("school", "school_am", "city", "city_am", "phone"):
                if not text(body, key, 80):
                    raise ApiError("err.required", field=key)
                c.execute("REPLACE INTO settings VALUES(?,?)", (key, text(body, key, 80)))
            for key in ("min_attendance", "pass_score"):
                c.execute("REPLACE INTO settings VALUES(?,?)", (key, str(R.parse(R.F(key, "int", True, min=0, max=100), body.get(key)))))
            return ok()
        if head == "users" and method == "GET":
            return ok({"items": rows(c, "SELECT u.id,u.name,u.email,u.role,u.active,(SELECT COUNT(*) FROM resets r WHERE r.user_id=u.id AND r.code_hash IS NULL) AS reset_requested "
                                        "FROM users u ORDER BY reset_requested DESC, u.id")})
        if head == "users" and method == "POST" and len(parts) == 3:
            target = one(c, "SELECT * FROM users WHERE id=?", (int(parts[1]),))
            if not target:
                raise ApiError("err.not_found", 404)
            if parts[2] == "reset-code":
                code = secrets.token_hex(4).upper()
                c.execute("DELETE FROM resets WHERE user_id=?", (target["id"],))
                insert(c, "resets", user_id=target["id"], code_hash=keyed(code), expires=int(time.time()) + 1800)
                return ok({"code": code})
            if parts[2] == "toggle":
                if target["id"] == user["id"]:
                    raise ApiError("err.self")
                update(c, "users", target["id"], active=0 if target["active"] else 1)
                c.execute("DELETE FROM sessions WHERE user_id=?", (target["id"],))
                return ok()
        raise ApiError("err.not_found", 404)
