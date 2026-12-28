"""Keeps the latest answer of a slow web service without making pages wait."""

import threading
import time


class Refresher:
    """
    get() returns the last value at once and renews it in the background when it
    is older than `keep` seconds. `wait` is how long to wait for a renewal that
    is running; `first` is the same, but only while there is no value at all.
    """

    def __init__(self, fetch, keep, empty):
        self._fetch, self.keep, self.value = fetch, keep, empty
        self._at, self._job, self._ready = None, None, False
        self._lock = threading.Lock()

    def _run(self):
        self.value = self._fetch()
        self._ready = True

    def get(self, wait=0.0, first=0.0):
        with self._lock:
            old = self._at is None or time.monotonic() - self._at > self.keep
            if old and not (self._job and self._job.is_alive()):
                self._at = time.monotonic()
                self._job = threading.Thread(target=self._run, daemon=True)
                self._job.start()
            job = self._job
        wait = max(wait, 0 if self._ready else first)
        if wait:
            job.join(wait)
        return self.value

    def clear(self):
        self._at, self._ready = None, False
