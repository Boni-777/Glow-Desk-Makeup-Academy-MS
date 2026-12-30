import hashlib
import hmac
import secrets
import smtplib
import time
from email.message import EmailMessage

from . import config
from .db import insert, one

ITERATIONS = 240_000
SECRET = config.app_secret()
_attempts = {}


class ApiError(Exception):
    """Error carrying a translation key; the browser shows it in the chosen language."""

    def __init__(self, key, status=400, **params):
        super().__init__(key)
        self.key, self.status, self.params = key, status, params


def hash_password(password):
    salt = secrets.token_bytes(16)
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS).hex() + ":" + salt.hex()


def verify_password(password, stored):
    try:
        digest, salt = stored.split(":")
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
        return hmac.compare_digest(digest, actual)
    except ValueError:
        return False


def check_strength(password):
    if len(password) < 8 or len(password) > 128 or not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise ApiError("err.weak_password")


def keyed(value):
    return hmac.new(SECRET, value.encode(), hashlib.sha256).hexdigest()


def throttle(key, limit=5, window=60):
    now = time.time()
    recent = [t for t in _attempts.get(key, []) if t > now - window]
    if len(recent) >= limit:
        raise ApiError("err.too_many", 429)
    recent.append(now)
    _attempts[key] = recent


def clear_throttle(key):
    _attempts.pop(key, None)


def create_session(c, user_id):
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM sessions WHERE expires<?", (int(time.time()),))
    insert(c, "sessions", token_hash=keyed(token), user_id=user_id, csrf=secrets.token_urlsafe(24), expires=int(time.time()) + 12 * 3600)
    return token


def session_user(c, token):
    if not token:
        return None
    return one(c, "SELECT u.id,u.name,u.email,u.role,u.temporary,s.csrf,s.token_hash FROM sessions s JOIN users u ON u.id=s.user_id "
                  "WHERE s.token_hash=? AND s.expires>? AND u.active=1", (keyed(token), int(time.time())))


def email_enabled():
    return bool(config.SMTP["host"] and config.SMTP["from"])


def send_reset_email(address, code):
    msg = EmailMessage()
    msg["Subject"] = "GlowDesk password reset / የይለፍ ቃል ዳግም ማስጀመሪያ"
    msg["From"], msg["To"] = config.SMTP["from"], address
    msg.set_content(f"Your reset code: {code}\nIt expires in 30 minutes.\n\nየዳግም ማስጀመሪያ ኮድዎ: {code}\nኮዱ ከ30 ደቂቃ በኋላ ያበቃል።")
    with smtplib.SMTP(config.SMTP["host"], int(config.SMTP["port"] or 587), timeout=15) as server:
        server.starttls()
        if config.SMTP["user"]:
            server.login(config.SMTP["user"], config.SMTP["password"])
        server.send_message(msg)
