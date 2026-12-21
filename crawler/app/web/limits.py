"""Bounded, process-local request limits for the loopback pilot."""

import math
import time
from collections import OrderedDict, deque
from threading import Lock

from sqlalchemy import text


class Windows:
    """Track a rolling minute by authenticated workspace or local client address."""

    def __init__(self, max_keys=1024):
        self.keys = OrderedDict()
        self.lock = Lock()
        self.max_keys = max_keys

    def retry_after(self, key, limit, now=None):
        now = time.monotonic() if now is None else now
        with self.lock:
            recent = self.keys.setdefault(key, deque())
            self.keys.move_to_end(key)
            if len(self.keys) > self.max_keys:
                self.keys.popitem(last=False)
            while recent and recent[0] <= now - 60:
                recent.popleft()
            if len(recent) >= limit:
                return max(1, math.ceil(60 - (now - recent[0])))
            recent.append(now)
            return 0

    @staticmethod
    def rule(address, owner, path, method):
        if path == "/auth/callback":
            return ("callback", address), 24
        if method == "POST" and path in ("/login", "/auth/start"):
            return ("login", address), 12
        if path == "/account/export":
            return ("export", owner or address), 3
        if path == "/logout":
            return None
        if method == "POST":
            return ("write", owner or address), 120
        if path.endswith(("/events", "/activity")):
            return ("stream", owner or address), 30
        if path.endswith(("/compare", "/report")):
            return ("compare", owner or address), 24
        return None

    def check(self, address, owner, path, method, store=None):
        rule = self.rule(address, owner, path, method)
        if not rule:
            return 0
        key, limit = rule
        if not store or not store.restricted:
            return self.retry_after(key, limit)
        if key[0] in ("login", "callback"):
            delay = self.retry_after(key, limit)
            if delay:
                return delay
        with store.sessions.begin() as s:
            return s.scalar(text("SELECT public.ryvex_retry_after(:kind)"), {"kind": key[0]})
