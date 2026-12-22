"""Finite DEV read-only trial clock, not a network route or a permission grant."""

from datetime import datetime, timezone
import hmac
import re
import math
import threading
import time


class PrivateTrialWindow:
    """Open one window only if the existing verified bounds cover its duration."""
    def __init__(self, *, seconds, receipt_created, receipt_max_age, verified_read_expires,
                 authorization_started_utc, authorization_started_ticks, authorization_boot, current_boot,
                 authorized_browser_subject, authorized_recipient, authorized_task_id, authorized_receipt_sha256,
                 wall=time.time, ticks=time.monotonic):
        # The trusted operator records these stamps once before activation.
        # They are not derived from this constructor's time or a browser input:
        # another process must inherit them or decline the window.
        now, current_tick=wall(),ticks()
        start, first_tick=authorization_started_utc,authorization_started_ticks
        if (type(seconds) is not int or not 1<=seconds<=900
                or type(verified_read_expires) is not int
                or type(authorization_boot) is not str or type(current_boot) is not str
                or not 1<=len(authorization_boot)<=128 or authorization_boot!=current_boot
                or not all(isinstance(s,str) and 1<=len(s)<=256 for s in
                           (authorized_browser_subject,authorized_recipient))
                or not all(type(s) is str and re.fullmatch(r"[a-f0-9]{64}",s) for s in
                           (authorized_task_id,authorized_receipt_sha256))
                or not all(type(v) in (float,int) and math.isfinite(v)
                           for v in (start,first_tick,now,current_tick,receipt_created,receipt_max_age))
                or not 0<receipt_max_age<=3600 or not 0<receipt_created<=start
                or not start<=now<start+seconds or not 0<=first_tick<=current_tick<first_tick+seconds
                or start+seconds>verified_read_expires
                or start+seconds>receipt_created+receipt_max_age):
            raise ValueError("the original authorization, read right and receipt must cover this trial")
        self._wall,self._ticks=wall,ticks
        self._opened,self._first_tick=start,first_tick
        self._wall_until,self._ticks_until=start+seconds,first_tick+seconds
        # No serialization or URL accepts these server-side authorization pins.
        self._subject,self._recipient=authorized_browser_subject,authorized_recipient
        self._task,self._receipt=authorized_task_id,authorized_receipt_sha256
        self._closed=threading.Event()

    @staticmethod
    def _same(a,b):
        return type(b) is str and len(a)==len(b) and hmac.compare_digest(a.encode(),b.encode())

    def matches_route(self, subject, recipient):
        return self._same(self._subject,subject) and self._same(self._recipient,recipient)

    def permits_result(self, recipient, task, receipt):
        return (self._same(self._recipient,recipient) and self._same(self._task,task)
                and self._same(self._receipt,receipt) and self.active())

    @property
    def expires_utc(self):
        return datetime.fromtimestamp(self._wall_until,timezone.utc).isoformat()

    def close(self):
        """End disclosure locally; the transport operator still closes the route."""
        self._closed.set()

    def active(self):
        if self._closed.is_set():
            return False
        wall_now,tick_now=self._wall(),self._ticks()
        if not (self._opened<=wall_now<self._wall_until
                and self._first_tick<=tick_now<self._ticks_until):
            self.close()
            return False
        return not self._closed.is_set()
