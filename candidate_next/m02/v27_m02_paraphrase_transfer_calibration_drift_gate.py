"""Paraphrase transfer calibration drift gate for evaluation baselines."""

DRIFT_BAND = 0.15
_EPS = 1e-9


def canonical_counts(receipts):
    """Derive exact decision counts from a receipt list, never zero-filled."""
    if not isinstance(receipts, list):
        raise ValueError('receipts must be a list')
    counts = {'pass': 0, 'fail': 0, 'total': 0}
    for r in receipts:
        if not isinstance(r, dict):
            raise ValueError('each receipt must be a dict')
        if 'outcome' not in r:
            raise KeyError('receipt missing outcome key')
        counts['total'] += 1
        if r['outcome'] == 'pass':
            counts['pass'] += 1
        elif r['outcome'] == 'fail':
            counts['fail'] += 1
        else:
            raise ValueError('unknown outcome: {}'.format(r['outcome']))
    if counts['total'] == 0:
        raise ValueError('empty receipt list: cannot calibrate on zero probes')
    return counts


def paraphrase_variant(receipt, transform, index=0):
    """Apply a named paraphrase transform to a receipt's decision."""
    if transform == 'negate':
        flipped = 'pass' if receipt.get('outcome') == 'fail' else 'fail'
        return {**receipt, 'outcome': flipped, 'paraphrase': 'negate'}
    elif transform == 'swap':
        if index % 2 == 0:
            flipped = 'pass' if receipt.get('outcome') == 'fail' else 'fail'
            return {**receipt, 'outcome': flipped, 'paraphrase': 'swap'}
        return {**receipt, 'outcome': receipt.get('outcome'), 'paraphrase': 'swap'}
    elif transform == 'identity':
        return {**receipt, 'paraphrase': 'identity'}
    else:
        raise ValueError('unknown transform: {}'.format(transform))


def drift_ratio(baseline_counts, paraphrase_counts):
    """Compute absolute ratio drift between baseline and paraphrase pass rates."""
    if baseline_counts['total'] == 0 or paraphrase_counts['total'] == 0:
        raise ValueError('cannot compute drift on empty counts')
    base_rate = baseline_counts['pass'] / baseline_counts['total']
    para_rate = paraphrase_counts['pass'] / paraphrase_counts['total']
    return abs(base_rate - para_rate)


def calibration_drift_gate(receipts, transforms=None, band=DRIFT_BAND):
    """Run paraphrase transfer gate; report drift beyond band with failing pair."""
    if transforms is None:
        transforms = ['identity', 'swap', 'negate']
    baseline = canonical_counts(receipts)
    results = []
    for tname in transforms:
        para_receipts = [paraphrase_variant(r, tname, i) for i, r in enumerate(receipts)]
        para_counts = canonical_counts(para_receipts)
        ratio = drift_ratio(baseline, para_counts)
        drifted = ratio > band + _EPS
        failing_pair = None
        if drifted:
            for orig, para in zip(receipts, para_receipts):
                if orig.get('outcome') != para.get('outcome'):
                    failing_pair = {
                        'original': orig.get('tid', ''),
                        'paraphrase': tname,
                        'original_outcome': orig.get('outcome'),
                        'paraphrase_outcome': para.get('outcome'),
                    }
                    break
        results.append({
            'transform': tname,
            'drift_ratio': ratio,
            'drifted': drifted,
            'failing_pair': failing_pair,
            'para_counts': para_counts,
        })
    gate_passed = not any(r['drifted'] for r in results)
    return {'gate_passed': gate_passed, 'baseline_counts': baseline, 'results': results}


def run_baseline_gate(baseline_receipts, paraphrase_sets=None, band=DRIFT_BAND):
    """Wire gate into evaluation baseline: check stability across paraphrase sets."""
    if paraphrase_sets is None:
        paraphrase_sets = {}
        for t in ['identity', 'swap', 'negate']:
            paraphrase_sets[t] = [paraphrase_variant(r, t, i) for i, r in enumerate(baseline_receipts)]
    base = canonical_counts(baseline_receipts)
    failures = []
    for name, para_receipts in paraphrase_sets.items():
        para = canonical_counts(para_receipts)
        ratio = drift_ratio(base, para)
        if ratio > band + _EPS:
            failures.append({'set': name, 'drift_ratio': ratio,
                             'baseline_counts': base, 'paraphrase_counts': para})
    return {'gate_passed': len(failures) == 0, 'baseline_counts': base,
            'failures': failures}
