"""DEV only: two explicitly different objectives; reuse Astra recourse."""
from source import recourse


def compare(utilities, switch_costs, signal, *, confirmed, current, running):
    flags = dict(confirmed=confirmed, current=current, running=running)
    robust = recourse(utilities, switch_costs, signal, **flags)
    if robust['status'] != 'DEV_ADVICE':
        return robust
    # Same common clairvoyant benchmark across initial commitments.
    ideal = tuple(map(max, zip(*utilities.values())))
    normalized = {k: tuple(v - i for v, i in zip(row, ideal))
                  for k, row in utilities.items()}
    regret = recourse(normalized, switch_costs, signal, **flags)
    worst = {k: v['guarantee'] for k, v in robust['by_commitment'].items()}
    loss = {k: -v['guarantee'] for k, v in regret['by_commitment'].items()}
    a = tuple(sorted(k for k, v in worst.items() if v == max(worst.values())))
    b = tuple(sorted(k for k, v in loss.items() if v == min(loss.values())))
    return dict(status='DEV_ADVICE', execution_authorized=False, benchmark=ideal,
                maximin=a, minimax_regret=b, worst=worst, regret=loss,
                preference_material=not bool(set(a) & set(b)))
