"""Local examiner/demo sessions, not real-user authentication or production IAM."""
import secrets
import hashlib
import time
import threading
from .runs import RunError

COOKIE='mac_examiner'
SESSION_TTL_S=8*3600
MAX_SESSIONS=16

def guest_owner(token):
    return 'guest:'+hashlib.sha256(token.encode()).hexdigest()

class Sessions:
    def __init__(self,on_expire):
        self.lock=threading.RLock(); self.tokens={}; self.on_expire=on_expire

    def _prune(self):
        now=time.monotonic()
        for token,expiry in list(self.tokens.items()):
            if expiry<=now:
                self.tokens.pop(token,None); self.on_expire(token)

    def create(self,existing=None):
        with self.lock:
            self._prune()
            if existing in self.tokens: self.tokens.pop(existing); self.on_expire(existing)
            if len(self.tokens)>=MAX_SESSIONS: raise RunError('demo session capacity reached',429)
            token=secrets.token_urlsafe(32); self.tokens[token]=time.monotonic()+SESSION_TTL_S
            return token

    def valid(self,token):
        with self.lock:
            self._prune(); return token in self.tokens

    def delete(self,token):
        with self.lock:
            if token in self.tokens: self.tokens.pop(token); self.on_expire(token)
