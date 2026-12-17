"""Global alignment of heard phonemes against the reference (Needleman-Wunsch).

Near sounds a native ear accepts (reduced vowels, r variants, flapped t/d) cost a
quarter; i/ɪ stay distinct because leave/live depends on them.
"""

from dataclasses import dataclass

NEAR = [set("əɐʌɚɜ"), {"ʊ", "u"}, set("ɔɑɒoa"), set("eɛæ"), {"ɹ", "r"}, {"ɾ", "t", "d"}]
NEAR_COST = 0.25
DELETE = 1.0  # a reference sound that was not heard
INSERT = 0.5  # an extra sound


@dataclass(frozen=True)
class Match:
    expected: str
    heard: str | None  # None: the sound was not heard at all
    cost: float


def sub_cost(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if any(a in group and b in group for group in NEAR):
        return NEAR_COST
    return 1.0


def align(ref: list[str], hyp: list[str]) -> list[Match]:
    """One Match per reference phoneme."""
    n, m = len(ref), len(hyp)
    d = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        d[i][0] = i * DELETE
    for j in range(1, m + 1):
        d[0][j] = j * INSERT
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(
                d[i - 1][j] + DELETE,
                d[i][j - 1] + INSERT,
                d[i - 1][j - 1] + sub_cost(ref[i - 1], hyp[j - 1]),
            )
    out: list[Match] = []
    i, j = n, m
    while i > 0:
        if j > 0 and d[i][j] == d[i - 1][j - 1] + sub_cost(ref[i - 1], hyp[j - 1]):
            out.append(Match(ref[i - 1], hyp[j - 1], sub_cost(ref[i - 1], hyp[j - 1])))
            i, j = i - 1, j - 1
        elif d[i][j] == d[i - 1][j] + DELETE:
            out.append(Match(ref[i - 1], None, DELETE))
            i -= 1
        else:
            j -= 1
    out.reverse()
    return out
