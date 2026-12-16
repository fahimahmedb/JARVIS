"""DEV observer of the pinned regime.Adviser, not a policy or new gate."""
from regime import Adviser


def observe(utilities, factory=Adviser):
    if type(utilities) is not tuple or any(type(u) is not int for u in utilities):
        raise ValueError("fixture must be tuple of integers")
    agent = factory()
    trace, episodes = [], []
    episode = None
    for tick, utility in enumerate(utilities):
        before = agent.probe
        action = agent.decide()
        mode = ("PROBE" if before else "ACTIVE") if action else "WAIT"
        observed = utility if action else None
        agent.complete(observed)
        after = agent.probe
        entered = mode == "PROBE" and not after
        trace.append((mode, observed, entered, after))
        if entered:
            episode = dict(entry_tick=tick, probe_utility=observed,
                           active_count=0, active_net=0, relapse_tick=None,
                           right_censored=True)
            episodes.append(episode)
        elif episode is not None:
            if mode != "ACTIVE":
                raise ValueError("unexpected episode state")
            episode["active_count"] += 1
            episode["active_net"] += observed
            if after:
                episode["relapse_tick"] = tick
                episode["right_censored"] = False
                episode = None
    return dict(trace=tuple(trace), episodes=tuple(episodes),
                execution_authorized=False, promotion=False)
