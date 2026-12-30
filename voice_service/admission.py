"""Single-model admission, at most one active and one waiting authenticated request."""
import threading
import time

class VoiceAdmission:
    def __init__(self):
        self._condition=threading.Condition()
        self._active=False
        self._waiting=False

    def acquire(self, timeout=12):
        deadline=time.monotonic()+timeout
        with self._condition:
            if not self._active and not self._waiting:
                self._active=True
                return True
            if self._waiting:
                return False
            self._waiting=True
            try:
                while self._active:
                    remaining=deadline-time.monotonic()
                    if remaining<=0:
                        return False
                    self._condition.wait(remaining)
                if time.monotonic()>deadline:
                    return False
                self._active=True
                return True
            finally:
                self._waiting=False
                self._condition.notify_all()

    def release(self):
        with self._condition:
            self._active=False
            self._condition.notify_all()

    def status(self):
        with self._condition:
            return {"active":int(self._active),"queued":int(self._waiting),"capacity":1,"max_queue":1}
