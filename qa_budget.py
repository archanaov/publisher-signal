"""Conservative temporary anonymous-use ceiling for public QA only.

A process-local lock is shared across Streamlit sessions. A restart clears this
local allowance but never authorizes paid requests or use of a configured key.
The research engine independently enforces per-analysis free provider limits
and a shared provider circuit breaker. Private workspace limits are unchanged.
"""
from collections import deque
from contextlib import contextmanager
from threading import Lock
from time import monotonic


class PublicBudget:
    def __init__(self, cap=12, period=86400, gap=15, clock=monotonic):
        self.cap=cap
        self.period=period
        self.gap=gap
        self.clock=clock
        self._lock=Lock()
        self._starts=deque()
        self._active=False

    @contextmanager
    def research(self):
        with self._lock:
            now=self.clock()
            while self._starts and now-self._starts[0]>=self.period:
                self._starts.popleft()
            if self._active:
                raise ValueError("Another public QA analysis is running. Please try later.")
            if len(self._starts)>=self.cap:
                raise ValueError("Public QA research allowance reached. Use the private workspace or try tomorrow.")
            if self._starts and now-self._starts[-1]<self.gap:
                raise ValueError("Please wait briefly before starting another public QA analysis.")
            # Count all starts, including failures. Do not recycle the quota.
            self._starts.append(now)
            self._active=True
        try:
            yield
        finally:
            with self._lock:
                self._active=False


PUBLIC_BUDGET=PublicBudget()
