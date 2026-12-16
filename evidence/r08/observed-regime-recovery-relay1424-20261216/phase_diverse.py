"""DEV only: phase-diverse advisory variant, reusing the fixed protocol."""
from regime import Adviser


class DiverseAdviser(Adviser):
    def __init__(self):
        super().__init__()
        self.next_failed_cooldown = 2

    def complete(self, utility=None):
        was_probe = self.pending is True and self.probe
        super().complete(utility)
        if was_probe:
            if utility <= 0:
                self.cooldown = self.next_failed_cooldown
                self.next_failed_cooldown = 5 - self.next_failed_cooldown
            else:
                self.next_failed_cooldown = 2


def run(utilities, policy=DiverseAdviser):
    if type(utilities) is not tuple or any(type(u) is not int for u in utilities):
        raise ValueError("fixture must be tuple of integers")
    adviser = policy()
    trace = []
    for utility in utilities:
        active = adviser.decide()
        observed = utility if active else None
        adviser.complete(observed)
        trace.append((active, observed))
    return tuple(trace)
