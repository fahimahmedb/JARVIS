"""Mobile switch-control reconnect scan resume and rollback gate (M05 / F14).

Models the mobile switch-control accessibility caller: a scan walks a set of
controls with a moving focus and a caller-issued activation per focused
control. If the connection drops mid-scan the caller must be able to
reconnect and resume at the prior focus:

* the reconnect receipt records the scan epoch and the focus index;
* replaying the same reconnect is idempotent: an identical receipt, no
  second activation and no duplicate confirm;
* a reconnect attempted while the scan is still active is refused without
  activating the focused control and without emitting a confirm;
* malformed scan epochs and stale focus indexes are rejected with no state
  mutation at all;
* a failed resume hook triggers a rollback that restores the prior focus
  and the disconnected state, so a later reconnect can still succeed.

Stdlib-only, pure in-memory state machine. No network, no external effects,
no production mutation, no secrets.
"""

from __future__ import annotations

import copy


class ScanError(Exception):
    """Raised for an illegal switch-control scan transition."""


class ReconnectRejected(ScanError):
    """Reconnect refused before any state was touched."""


class ReconnectFailed(ScanError):
    """Resume hook failed or misbehaved; prior focus restored by rollback."""


class MobileSwitchScanReconnectGate:
    """Scan lifecycle: idle -> scanning -> disconnected -> reconnect -> scanning.

    ``resume_hook(gate)`` is the caller-side resume routine. It runs only
    after every reconnect argument has been validated and only when no
    stored receipt already answers the request. If it raises, or if it
    mutates the scan state without raising, the gate rolls back to the
    snapshot taken at reconnect entry (state ``disconnected``, prior focus,
    unchanged epoch) and raises :class:`ReconnectFailed`.
    """

    IDLE = "idle"
    SCANNING = "scanning"
    DISCONNECTED = "disconnected"

    def __init__(self, controls, resume_hook=None):
        if not isinstance(controls, (list, tuple)) or not controls:
            raise ValueError("controls must be a non-empty sequence")
        checked = []
        for control in controls:
            if not isinstance(control, str) or not control:
                raise ValueError("every control must be a non-empty string")
            checked.append(control)
        if len(set(checked)) != len(checked):
            raise ValueError("control ids must be distinct")
        if resume_hook is not None and not callable(resume_hook):
            raise ValueError("resume_hook must be callable")
        self._controls = tuple(checked)
        self._resume_hook = resume_hook
        self._epoch = 0
        self._focus = -1
        self._state = self.IDLE
        self._activations = []
        self._confirms = []
        self._activated_keys = set()
        self._receipts = {}
        self._replay_counts = {}

    # ---- read-only surface ---------------------------------------------
    @property
    def state(self):
        return self._state

    @property
    def controls(self):
        return self._controls

    @property
    def scan_epoch(self):
        return self._epoch

    @property
    def focus_index(self):
        return self._focus

    @property
    def focus_control(self):
        if self._focus < 0:
            return None
        return self._controls[self._focus]

    @property
    def activation_count(self):
        return len(self._activations)

    @property
    def confirm_count(self):
        return len(self._confirms)

    @property
    def receipt_count(self):
        return len(self._receipts)

    def activation_history(self):
        return copy.deepcopy(self._activations)

    def confirm_history(self):
        return copy.deepcopy(self._confirms)

    def receipts(self):
        return copy.deepcopy(list(self._receipts.values()))

    def replay_count(self, scan_epoch, focus_index):
        return self._replay_counts.get((scan_epoch, focus_index), 0)

    def snapshot(self):
        """Full observable state, used by tests to prove no mutation."""
        return {
            "state": self._state,
            "scan_epoch": self._epoch,
            "focus_index": self._focus,
            "activations": copy.deepcopy(self._activations),
            "confirms": copy.deepcopy(self._confirms),
            "activated_keys": sorted(self._activated_keys),
            "receipts": copy.deepcopy(list(self._receipts.values())),
            "replay_counts": dict(self._replay_counts),
        }

    # ---- scan lifecycle --------------------------------------------------
    def start_scan(self):
        """Open a new scan epoch. Only reachable from the idle state."""
        if self._state != self.IDLE:
            raise ScanError("cannot start scan from state %s" % self._state)
        self._epoch += 1
        self._focus = -1
        self._state = self.SCANNING
        return self._epoch

    def step(self):
        """Move the focus to the next control, wrapping at the end."""
        if self._state != self.SCANNING:
            raise ScanError("cannot step while %s" % self._state)
        self._focus = (self._focus + 1) % len(self._controls)
        return self._controls[self._focus]

    def activate(self):
        """Activate the focused control exactly once per (epoch, focus).

        A repeat call -- for example the caller re-activating the same focus
        right after a reconnect -- returns the stored receipt flagged
        ``duplicate`` and emits no second activation and no confirm.
        """
        if self._state != self.SCANNING:
            raise ScanError("cannot activate while %s" % self._state)
        if self._focus < 0:
            raise ScanError("scan has not reached a control yet")
        key = (self._epoch, self._focus)
        control = self._controls[self._focus]
        if key in self._activated_keys:
            return {
                "control": control,
                "scan_epoch": self._epoch,
                "focus_index": self._focus,
                "duplicate": True,
            }
        self._activated_keys.add(key)
        self._activations.append(control)
        self._confirms.append(
            {
                "event": "confirm",
                "control": control,
                "scan_epoch": self._epoch,
                "focus_index": self._focus,
            }
        )
        return {
            "control": control,
            "scan_epoch": self._epoch,
            "focus_index": self._focus,
            "duplicate": False,
        }

    def end_scan(self):
        """Close the current scan and return to idle (epoch is kept)."""
        if self._state != self.SCANNING:
            raise ScanError("cannot end scan while %s" % self._state)
        self._state = self.IDLE
        return {"scan_epoch": self._epoch, "focus_index": self._focus}

    def disconnect(self):
        """Drop the connection mid-scan; focus and epoch are preserved."""
        if self._state != self.SCANNING:
            raise ScanError("cannot disconnect while %s" % self._state)
        self._state = self.DISCONNECTED
        return {"scan_epoch": self._epoch, "focus_index": self._focus}

    # ---- reconnect -------------------------------------------------------
    def reconnect(self, scan_epoch, focus_index):
        """Resume the interrupted scan at the prior focus.

        Returns the reconnect receipt; replaying the same
        ``(scan_epoch, focus_index)`` pair returns an identical receipt.
        """
        epoch = self._validate_epoch(scan_epoch)
        focus = self._validate_focus(focus_index)
        if focus != self._focus:
            raise ReconnectRejected(
                "stale focus index %r for prior focus %r" % (focus_index, self._focus)
            )
        key = (epoch, focus)
        if key in self._receipts:
            self._replay_counts[key] += 1
            return copy.deepcopy(self._receipts[key])
        if self._state == self.SCANNING:
            raise ReconnectRejected("reconnect refused while scan is active")
        if self._state != self.DISCONNECTED:
            raise ReconnectRejected(
                "reconnect refused outside a disconnected scan (state %s)"
                % self._state
            )

        snapshot = (self._state, self._focus, self._epoch)
        self._state = self.SCANNING
        try:
            if self._resume_hook is not None:
                self._resume_hook(self)
            if self._focus != focus or self._epoch != epoch:
                raise RuntimeError("resume hook mutated scan state")
        except Exception as exc:
            self._state, self._focus, self._epoch = snapshot
            raise ReconnectFailed(
                "resume failed and rolled back to focus %r: %s" % (snapshot[1], exc)
            ) from exc

        receipt = {
            "scan_epoch": epoch,
            "focus_index": focus,
            "control": self._controls[focus],
            "status": "resumed",
            "receipt_id": "reconnect-%d-%d" % (epoch, focus),
        }
        self._receipts[key] = receipt
        self._replay_counts[key] = 1
        return copy.deepcopy(receipt)

    # ---- validation ------------------------------------------------------
    def _validate_epoch(self, value):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ReconnectRejected("malformed scan epoch: %r" % (value,))
        if value <= 0:
            raise ReconnectRejected("malformed scan epoch: %r" % (value,))
        if value > self._epoch:
            raise ReconnectRejected(
                "unknown scan epoch %r (active epoch %d)" % (value, self._epoch)
            )
        if value != self._epoch:
            raise ReconnectRejected(
                "stale scan epoch %r (active epoch %d)" % (value, self._epoch)
            )
        return value

    def _validate_focus(self, value):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ReconnectRejected("malformed focus index: %r" % (value,))
        if value < 0 or value >= len(self._controls):
            raise ReconnectRejected(
                "malformed focus index %r out of range 0..%d"
                % (value, len(self._controls) - 1)
            )
        return value
