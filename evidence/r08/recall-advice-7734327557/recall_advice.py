"""DEV seam: distinguish a historical net report from a current recalled context."""
from astra3.learning import recall
from effort_stability import stability


def assess_recalled(locked, *, expected, receipt, current, observations,
                    effort_args, observations_attested, running):
    """The caller already holds the historical observations; no store read here.
    Recheck the same frozen locator after analysis. This is not a lease, atomic
    snapshot of a remote grant, or authority to use a revoked context.
    """
    base = dict(execution_authorized=False, promotion=False, historical=None,
                recall_at_end='NOT_CHECKED')
    if running is False:
        return dict(base, status='STOP')
    if running is not True or observations_attested is not True:
        return dict(base, status='UNKNOWN')
    try:
        if (type(locked) is not dict or type(receipt) is not dict
                or type(effort_args) is not dict or type(expected) is not tuple
                or len(expected) != 4 or any(type(v) is not str for v in expected)):
            return dict(base, status='UNKNOWN')
        rule, frozen_receipt, args = locked.copy(), receipt.copy(), effort_args.copy()
        if args.get('signature') != rule.get('pin'):
            return dict(base, status='UNKNOWN')
        first = recall(rule, expected=expected, receipt=frozen_receipt, current=current)
        if first['status'] != 'RECALLED_ONLY':
            return dict(base, status='UNCONFIRMED')
        report = stability(observations, **args)
        last = recall(rule, expected=expected, receipt=frozen_receipt, current=current)
        return dict(base, status=('DEV_DIAGNOSTIC_ONLY' if last['status']=='RECALLED_ONLY'
                                  else 'UNCONFIRMED'), historical=report,
                    recall_at_end=last['status'])
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return dict(base, status='UNKNOWN')
