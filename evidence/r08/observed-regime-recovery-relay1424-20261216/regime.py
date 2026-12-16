"""DEV only: observation-only advisory policy, no external action."""
from collections import deque


class Adviser:
    def __init__(self):
        self.history = deque(maxlen=4)
        self.cooldown = 0
        self.probe = False
        self.pending = None

    def decide(self):
        if self.pending is not None:
            raise ValueError("previous decision unresolved")
        self.pending = self.cooldown == 0
        return self.pending

    def complete(self, utility=None):
        if self.pending is None:
            raise ValueError("no pending decision")
        if self.pending:
            if type(utility) is not int:
                raise ValueError("active feedback must be integer")
            if self.probe:
                if utility <= 0:
                    self.cooldown = 3
                else:
                    self.probe = False
                    self.history.append(utility)
            else:
                self.history.append(utility)
                if len(self.history) == 4 and sum(self.history) <= 0:
                    self.history.clear()
                    self.cooldown = 3
                    self.probe = True
        else:
            if utility is not None:
                raise ValueError("abstention must not reveal feedback")
            self.cooldown -= 1
        self.pending = None


def run_fixture(utilities):
    if type(utilities) is not tuple or any(type(u) is not int for u in utilities):
        raise ValueError("fixture must be tuple of integers")
    adviser = Adviser()
    trace = []
    for utility in utilities:
        active = adviser.decide()
        observed = utility if active else None
        adviser.complete(observed)
        trace.append((active, observed))
    return tuple(trace)
