"""Independently expand the target grid against the leak equation."""

import json
import sys
from pathlib import Path


def check(grid):
    if (
        grid["first_leak"],
        grid["last_leak"],
        grid["release_ms"],
        len(grid["rows"]),
    ) != (161, 480, 400, 80):
        raise ValueError("unexpected domain")

    unsafe = [0] * 3
    withheld = [0] * 3
    for lag, row in enumerate(grid["rows"]):
        if len(row) != 3 or any(type(x) is not int or not 161 <= x <= 481 for x in row):
            raise ValueError("invalid threshold")

        for leak in range(161, 481):
            ok = leak >= 340
            expected = [True, leak >= max(260, 340 - lag), ok and lag <= 60]
            if [leak >= first for first in row] != expected:
                raise ValueError((lag, leak, row))
            for i, go in enumerate(expected):
                unsafe[i] += go and not ok
                withheld[i] += not go and ok

    return {"cases": 25600, "unsupported": unsafe, "withheld": withheld}


if __name__ == "__main__":
    print(check(json.loads(Path(sys.argv[1]).read_bytes())))
