"""M02 consumer arithmetic; no M03 script imported or replayed."""


def frontier(vectors):
    def dominates(a, b):
        return all(x >= y for x, y in zip(a, b)) and any(x > y for x, y in zip(a, b))
    return sorted(k for k, v in vectors.items()
                  if not any(dominates(w, v) for j, w in vectors.items() if j != k))


def main():
    # Illustrative normalized values: maximize verified value, negative CPU,
    # negative person-time, negative intervention count. Not M03 measured data.
    known = {'D': (10, -5, -5, 0), 'F': (10, -5, -5, 0)}
    assert frontier(known) == ['D', 'F']
    # Same observed subset; hypothetical verified A completions differ.
    completions = {
        'A_DOMINATES': ((10, -4, -5, 0), ['A']),
        'A_DOMINATED': ((10, -6, -5, 0), ['D', 'F']),
        'A_TRADEOFF': ((10, -4, -6, 0), ['A', 'D', 'F']),
        'A_TIES': ((10, -5, -5, 0), ['A', 'D', 'F']),
    }
    for name, (a, expected) in completions.items():
        got = frontier(dict(known, A=a))
        assert got == expected, (name, got, expected)
        print(name, got)
    print('ELIGIBLE_SUBSET_FRONTIER=D,F; COMPLETE_FRONTIER=UNKNOWN')
    print('COMPATIBLE_COMPLETION_CONTROLS=4/4; MODEL_AND_RUNTIME=NOT_EXECUTED; C2=STOP')


if __name__ == '__main__':
    main()
