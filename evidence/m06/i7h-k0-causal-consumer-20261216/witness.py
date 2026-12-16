from fractions import Fraction

def rate(correct, total):
    return Fraction(correct, total)

def did(treated_before, treated_after, control_before, control_after):
    return (treated_after - treated_before) - (control_after - control_before)

treated = (rate(8, 10), rate(6, 10), rate(8, 10))
control_a = (rate(8, 10), rate(6, 10), rate(8, 10))
control_b = (rate(8, 10), rate(8, 10), rate(8, 10))

change_a = did(treated[0], treated[1], control_a[0], control_a[1])
change_b = did(treated[0], treated[1], control_b[0], control_b[1])
restore_a = did(treated[0], treated[2], control_a[0], control_a[2])
restore_b = did(treated[0], treated[2], control_b[0], control_b[2])

assert change_a == Fraction(0, 1)
assert change_b == Fraction(-1, 5)
assert restore_a == Fraction(0, 1)
assert restore_b == Fraction(0, 1)
assert treated[2] == treated[0]

print("TREATED=8/10->6/10->8/10")
print("WORLD_A_CONTROL=8/10->6/10->8/10")
print("WORLD_B_CONTROL=8/10->8/10->8/10")
print(f"DID_CHANGE_WORLD_A={change_a * 100} pp")
print(f"DID_CHANGE_WORLD_B={change_b * 100} pp")
print(f"RESTORE_ADJUSTED_GAP_WORLD_A={restore_a * 100} pp")
print(f"RESTORE_ADJUSTED_GAP_WORLD_B={restore_b * 100} pp")
print("PASS_SCOPE_K0_SYNTHETIC_CAUSAL_IDENTIFIABILITY_ARITHMETIC")
