"""Small grade-report script. It has bugs: run it, read the error, fix it."""


def average(scores: list[int]) -> float:
    total = 0
    for s in scores:
        total += s
    return total / len(score)


def letter_grade(avg: float) -> str:
    if avg >= 90:
        return "A"
    if avg >= 80:
        return "B"
    if avg > 70:
        return "C"
    return "F"


students = {"ana": [92, 88, 95], "ben": [70, 70, 70], "cy": [81, 79, 85]}

for name, scores in students.items():
    print(f"{name}: {average(scores):.1f} -> {letter_grade(average(scores))}")

# Self-checks: the script passes only when all of these hold.
assert average([90, 100]) == 95
assert letter_grade(70) == "C", "a score of exactly 70 should be a C"
assert letter_grade(95) == "A"
print("ALL CHECKS PASSED")
