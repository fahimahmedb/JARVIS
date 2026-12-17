"""Finite DEV read-only trial clock, not a network route or a permission grant."""

from datetime import datetime, timezone
import math
import threading
import time


class PrivateTrialWindow:
    """Open one window only if the existing verified bounds cover its duration."""
    def __init__(self, *, seconds, receipt_created, receipt_max_age, verified_read_expires,
                 wall=time.time, ticks=time.monotonic):
        start, first_tick = wall(), ticks()
        if (type(seconds) is not int or not 1<=seconds<=900
                or type(verified_read_expires) is not int
                or not all(type(v) in (float,int) and math.isfinite(v)
                           for v in (start,first_tick,receipt_created,receipt_max_age))
                or not 0<receipt_max_age<=3600 or not 0<receipt_created<=start
                or start+seconds>verified_read_expires
                or start+seconds>receipt_created+receipt_max_age):
            raise ValueError("the existing read right and receipt must cover the whole requested trial")
        self._wall,self._ticks=wall,ticks
        self._opened,self._first_tick=start,first_tick
        self._wall_until,self._ticks_until=start+seconds,first_tick+seconds
        self._closed=threading.Event()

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
