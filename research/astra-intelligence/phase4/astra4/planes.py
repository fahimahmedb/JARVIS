"""Private implementation detail of the validated Astra II portfolio function.
One bit represents a subset. Plane i stores the i-th bit of every subset's sum.
"""


def _columns(terms, universe):
    """Add indicator * signed coefficient in parallel, carrying into higher planes."""
    offset = 0
    planes = []
    for indicator, value in terms:
        if value < 0:
            offset += value
            indicator, value = universe ^ indicator, -value
        while value:
            low = value & -value
            index = low.bit_length()-1
            value -= low
            carry = indicator
            while carry:
                if index >= len(planes):
                    planes.extend([0]*(index+1-len(planes)))
                carry, planes[index] = carry & planes[index], carry ^ planes[index]
                index += 1
    return offset, planes


def _at_most(planes, threshold, universe):
    if threshold < 0:
        return 0
    if threshold.bit_length() > len(planes):
        return universe
    # Compare from low to high. A new unequal high bit overrides the prior result.
    ok = universe
    for i, mask in enumerate(planes):
        if threshold & (1 << i):
            ok |= universe ^ mask
        else:
            ok &= ~mask
    return ok


def _extreme(planes, survivors, maximize):
    """Find an extremum and all ties in a nonempty population of subset masks."""
    value=0
    for i in reversed(range(len(planes))):
        with_bit = survivors & planes[i]
        if with_bit and (maximize or with_bit == survivors):
            survivors = with_bit
            value += 1 << i
        else:
            survivors ^= with_bit
    return value, survivors


def _sliced(bit, eligible, done, conflicts, bonus, need, due, start, available, identity):
    # bit[x] is a single bit in a subset. A column here spans ALL 2**n subsets.
    universe = (1 << (1 << len(bit))) - 1
    present = {b:(universe // ((1 << b)+1)) << b for b in bit.values()}

    def contains(mask):
        result=universe
        while mask:
            one=mask & -mask
            result &= present[one]
            mask ^= one
        return result

    allowed = contains(done)
    usable = done | sum(b for _,b,*_ in eligible)
    for b,col in present.items():
        if not usable & b:
            allowed &= ~col
    for mask in conflicts:
        allowed &= ~contains(mask)
    for _,b,_,_,deps in eligible:
        if deps:
            allowed &= ~present[b] | contains(deps)

    _, durations = _columns(((present[b],d) for _,b,d,_,_ in eligible),universe)
    allowed &= _at_most(durations,available,universe)
    arrivals = [(b,allowed & present[b] &
                 (_at_most(durations,due[x]-start,universe) if x in due else universe))
                for x,b,*_ in eligible]
    if due:
        # A subset is reachable iff at least one reachable predecessor can finish
        # its last task on time. Shift by the bit value, not by the task ordinal.
        reachable = layer = 1 << done
        for _ in eligible:
            added = 0
            for b,valid in arrivals:
                added |= (layer << b) & valid
            if not added:
                break
            layer = added
            reachable |= layer
    else:
        # Acyclic, fixed completed rows, budget monotone, no deadline.
        reachable = allowed
    result = dict(scope=identity,execution_authorized=False,states=reachable.bit_count())
    feasible = reachable & contains(need)
    if not feasible:
        return dict(result,status="INFEASIBLE")

    gains = [(present[b],v) for _,b,_,v,_ in eligible]
    gains.extend((contains(mask),v) for mask,v in bonus)
    offset, values = _columns(gains,universe)
    top, winners = _extreme(values,feasible,True)
    elapsed, shortest = _extreme(durations,winners,False)

    # In the original DP the first reachable predecessor wins and
    # later ones are skipped. Remove the largest viable last bit.
    def witness(subset):
        backwards=[]
        while subset != done:
            target = 1 << subset
            for (name,b,*_),(_,valid) in zip(reversed(eligible),reversed(arrivals)):
                if target & valid and (target >> b) & reachable:
                    backwards.append(name)
                    subset ^= b
                    break
            else:
                raise ValueError("unreachable predecessor")
        return tuple(reversed(backwards))

    if shortest.bit_count() == 1:
        plan = witness(shortest.bit_length()-1)
    else:
        # Project the canonical predecessor forest backwards once. This shares
        # ancestors even when thousands of equally short plans tie for first.
        unclaimed = reachable
        arcs = {}
        for b,valid in reversed(arrivals):
            mask = unclaimed & valid & (reachable << b)
            arcs[b] = mask
            unclaimed ^= mask
        ancestors = layer = shortest
        while layer:
            previous=0
            for b,arc in arcs.items():
                previous |= (layer & arc) >> b
            layer = previous & ~ancestors
            ancestors |= previous
        node = 1 << done
        chosen = []
        while not node & shortest:
            for name,b,*_ in eligible:
                child = (node << b) & ancestors & arcs[b]
                if child:
                    chosen.append(name)
                    node = child
                    break
            else:
                raise ValueError("unreachable shortest plan")
        plan = tuple(chosen)

    def loss(group):
        if not group:
            return None
        return 0 if winners & group else top-_extreme(values,group,True)[0]

    pending = {x:present[b] for x,b in bit.items() if not done & b}
    return dict(result,status="DEV_ADVICE",value=top+offset,plan=plan,
                elapsed=elapsed,tied_subsets=winners.bit_count(),remaining=available-elapsed,
                force_cost={x:loss(feasible & col) for x,col in pending.items()},
                omit_cost={x:loss(feasible & ~col) for x,col in pending.items()})
