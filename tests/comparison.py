"""Compare admission policies on the pressure schedules from arena --explore."""

import json
from itertools import product
from pathlib import Path

GRID = Path(__file__).resolve().parents[1] / "console/arena/records/exploration.json"


def require(condition):
    if not condition:
        raise ValueError("Pressure comparison regression")


def sample_study():
    # Reproduce the pressure grid in Pa and extend the modeled remeasurement.
    # Acquire at t=405 ms after an initial refusal at t=400. Vary delivery
    # lag and include it in both the estimate and actual completion time.
    delays = (0, 5, 10, 20, 30, 40)
    rescued = dict.fromkeys(delays, 0)
    supported = blocked = unfit = count = 0

    for rate, bias, action, onset in product(
        (240, 250, 260), (0, 1000), (5, 20, 40), range(161, 481)
    ):

        def true_pa(t):
            return 80000 - rate * max(0, t - onset)

        def reading(t):
            return ((true_pa(t) + 999) // 1000) * 1000 + bias

        good = true_pa(400 + action) >= 65000
        for age in range(80):
            count += 1
            supported += good
            if reading(400 - age) - 2000 - 260 * (age + action) >= 65000:
                unfit += not good
                continue
            blocked += good
            for lag in delays:
                if reading(405) - 2000 - 260 * (lag + action) >= 65000:
                    require(good and true_pa(405 + lag + action) >= 65000)
                    rescued[lag] += 1

    grid = json.loads(GRID.read_bytes())["grid"]
    require(
        (count, supported, blocked, unfit, rescued[0])
        == (460800, *(sum(row[i] for row in grid) for i in (3, 7, 6, 8)))
    )
    require(list(rescued.values()) == [91726, 88186, 84646, 45964, 41344, 16622])

    print(
        "Synthetic schedules / supported / withheld / unsupported grants",
        count,
        supported,
        blocked,
        unfit,
    )

    print("Second reading delivery lag (ms) | reclaimed | % of initially withheld")
    for lag, n in rescued.items():
        print(f"{lag:>4} | {n:>6} | {n / blocked:.1%}")


def static_comparison():
    # Give a fixed pressure threshold + age limit a favorable in-sample fit.
    # Per action duration pick the pair admitting the most supported cases
    # while admitting no unsupported cases anywhere in that duration's grid.
    total = admitted = 0
    grid = json.loads(GRID.read_bytes())["grid"]

    for action in (5, 20, 40):
        cells = [[[0, 0] for _ in range(82)] for _ in range(80)]
        bounded = 0
        for rate, bias, onset, age in product(
            (240, 250, 260), (0, 1), range(161, 481), range(80)
        ):
            good = rate * max(0, 400 + action - onset) <= 15000
            pa = 80000 - rate * max(0, 400 - age - onset)
            kpa = (pa + 999) // 1000 + bias
            cells[age][kpa][int(good)] += 1
            bounded += good and (kpa - 2) * 1000 - 260 * (age + action) >= 65000

        best = (0, 0, 0)
        for minimum in range(65, 82):
            supported = 0
            for age, row in enumerate(cells):
                if any(bad for bad, _ in row[minimum:]):
                    break
                supported += sum(good for _, good in row[minimum:])
                best = max(best, (supported, minimum, age))

        require(bounded == sum(row[3] - row[7] for row in grid if row[2] == action))
        total += best[0]
        admitted += bounded
        print(
            f"{action} ms action, best fixed rule {best[1]} kPa / {best[2]} ms "
            f"admits {best[0]}, projection admits {bounded}"
        )

    require((total, admitted) == (54914, 66722))
    print(
        f"Fixed {total}, bounded {admitted}, additional {admitted - total} ({admitted / total - 1:.1%})"
    )


if __name__ == "__main__":
    sample_study()
    static_comparison()
