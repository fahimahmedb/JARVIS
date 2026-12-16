"""DEV advice: fixed price of one signal, not authority to acquire it."""
def information_price(recourse, utilities, costs, signal, price, *, confirmed, current, running):
    if running is False:
        return {'status':'STOP','execution_authorized':False}
    unknown = {'status':'UNKNOWN','execution_authorized':False}
    if not (confirmed is True and current is True and running is True):
        return unknown
    if type(price) is not int or not 0 <= price <= 10**9:
        return unknown
    try:
        informed = recourse(utilities, costs, signal, confirmed=True, current=True, running=True)
        blind = recourse(utilities, costs, ('?',)*len(signal), confirmed=True, current=True, running=True)
        a = {k:v['guarantee'] for k,v in informed['by_commitment'].items()}
        b = {k:v['guarantee'] for k,v in blind['by_commitment'].items()}
        def row(before, after):
            gross = after-before
            net = gross-price
            return {'blind':before,'informed':after,'gross':gross,'net':net,
                    'advice':'POSITIVE' if net>0 else 'TIE' if net==0 else 'NEGATIVE'}
        return {'status':'DEV_ADVICE','execution_authorized':False,
                'by_commitment':{k:row(b[k],a[k]) for k in b},
                'free_choice':row(max(b.values()),max(a.values()))}
    except (ValueError,TypeError,KeyError):
        return unknown
