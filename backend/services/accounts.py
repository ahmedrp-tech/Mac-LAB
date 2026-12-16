"""Local account identities and hashed, revocable session credentials."""
import hashlib
import hmac
import secrets
import sqlite3
import threading
import time
import uuid

from .runs import RunError
from .sessions import SESSION_TTL_S


class Accounts:
    def __init__(self, database):
        self.database = database
        self.hashing = threading.BoundedSemaphore(1)
        self.lock = threading.Lock()
        self.attempts = []

    def _hash(self, password, salt):
        with self.lock:
            now = time.monotonic()
            self.attempts = [attempt for attempt in self.attempts if now - attempt < 60]
            if len(self.attempts) >= 30 or not self.hashing.acquire(blocking=False):
                raise RunError('Please wait before trying again.', 429)
            self.attempts.append(now)
        try:
            return hashlib.scrypt(password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=160*1024**2)
        finally:
            self.hashing.release()

    def register(self, email, name, password):
        user_id, salt = uuid.uuid4().hex, secrets.token_bytes(16)
        digest = self._hash(password, salt)
        with self.database.connection() as db:
            try:
                db.execute('INSERT INTO users VALUES (?, ?, ?, ?, ?)', (user_id, email, name, salt, digest))
            except sqlite3.IntegrityError as exc:
                raise RunError('An account already uses that email address.', 409) from exc
        return user_id

    def authenticate(self, email, password):
        with self.database.connection() as db:
            row = db.execute('SELECT id, salt, password FROM users WHERE email=?', (email,)).fetchone()
        digest = self._hash(password, row['salt'] if row else bytes(16))
        if not hmac.compare_digest(digest, row['password'] if row else bytes(64)) or row is None:
            raise RunError('Email or password is incorrect.', 401)
        return row['id']

    @staticmethod
    def _digest(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def issue(self, user_id):
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self.database.connection() as db:
            db.execute('DELETE FROM sessions WHERE expires<=?', (now,))
            db.execute('INSERT INTO sessions VALUES (?, ?, ?)', (self._digest(token), user_id, now+SESSION_TTL_S))
        return token

    def identity(self, token):
        if not token or len(token) != 43 or not token.isascii():
            return None
        with self.database.connection() as db:
            row = db.execute('SELECT user_id FROM sessions WHERE digest=? AND expires>?',
                             (self._digest(token), int(time.time()))).fetchone()
        return row['user_id'] if row else None

    def revoke(self, token):
        if token and len(token) == 43 and token.isascii():
            with self.database.connection() as db:
                db.execute('DELETE FROM sessions WHERE digest=?', (self._digest(token),))

    def profile(self, user_id, name=None):
        with self.database.connection() as db:
            if name is not None:
                db.execute('UPDATE users SET name=? WHERE id=?', (name, user_id))
            return dict(db.execute('SELECT id, email, name FROM users WHERE id=?', (user_id,)).fetchone())
