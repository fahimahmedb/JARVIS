"""DEV advisory correlation only; no durable authority, dispatch or retry."""
from regime import Adviser


class BoundAdviser:
    def __init__(self, epoch):
        if type(epoch) is not str or not epoch:
            raise ValueError("nonempty external epoch required")
        self.epoch = epoch
        self.sequence = 0
        self.pending = None
        self.adviser = Adviser()

    def decide(self):
        if self.pending is not None:
            raise ValueError("previous observation unresolved")
        active = self.adviser.decide()
        self.sequence += 1
        self.pending = (self.epoch, self.sequence)
        return self.pending, active

    def complete(self, identity, utility=None):
        if (type(identity) is not tuple or len(identity) != 2
                or type(identity[0]) is not str
                or type(identity[1]) is not int
                or self.pending is None or identity != self.pending):
            raise ValueError("observation identity mismatch")
        self.adviser.complete(utility)
        self.pending = None
