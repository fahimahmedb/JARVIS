"""DEV only: reuse the exact certificate with the stronger exact DEV reference."""
from astra2.strategy import require, natural
from astra3.learning import estimate
from astra3.variant import best_value as reference


def certified_value(rows,budget,*,cell_limit,confirmed,current,running):
    """Strict VALUE_ONLY contract; not a new solver or a production replacement."""
    base=dict(execution_authorized=False)
    if running is False:
        return dict(base,status='STOP')
    if running is not True or confirmed is not True or current is not True:
        return dict(base,status='UNKNOWN')
    try:
        require(type(rows) is dict and 1<=len(rows)<=14 and natural(cell_limit) and cell_limit<=4096)
        snapshot=rows.copy()
        cheap=estimate(snapshot,budget)
        if cheap['upper']!=cheap['value']:
            return reference(snapshot,budget,cell_limit=cell_limit,confirmed=confirmed,current=current,running=running)
        plan=cheap['plan']
        require(len(set(plan))==len(plan) and sum(snapshot[k][0] for k in plan)<=budget
                and sum(snapshot[k][1] for k in plan)==cheap['value'])
        return dict(base,status='VALUE_ONLY',scope=cheap['scope'],method='certificate',value=cheap['value'],plan=plan)
    except (ValueError,TypeError,AttributeError,IndexError,KeyError,OverflowError):
        return dict(base,status='UNKNOWN')
