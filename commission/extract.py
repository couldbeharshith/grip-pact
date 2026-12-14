"""Recreate the attributed CSV from the authors' ZIP without executing HTML."""

import argparse
import base64
import csv
import json
import struct
import sys
import zipfile
from pathlib import Path

SUFFIX = "_horizontal_228g_0.1v_0.2a_low_plot.html"


def extract(name, raw, output):
    # Each plot embeds the same time axis for pressure, pose and force.
    data = raw.decode().rsplit("Plotly.newPlot(", 1)[1]
    traces = json.JSONDecoder().raw_decode(data[data.index("[") :])[0]
    (trace,) = [r for r in traces if r["name"] == "Suction"]
    if trace["y"]["dtype"] != "f8":
        raise ValueError("Unexpected plot encoding")
    readings = struct.iter_unpack(
        "<d", base64.b64decode(trace["y"]["bdata"], validate=True)
    )
    for t, (value,) in zip(trace["x"], readings, strict=True):
        output.writerow([Path(name).name.removesuffix(SUFFIX), round(t * 1e9), value])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["surface", "elapsed_ns", "suction"])

    with zipfile.ZipFile(args.archive) as z:
        names = sorted(
            n
            for n in z.namelist()
            if n.startswith("fera_piab/dynamic_test/") and n.endswith(SUFFIX)
        )

        if len(names) != 10:
            raise ValueError("Expected all ten matching surfaces")
        for name in names:
            extract(name, z.read(name), writer)


if __name__ == "__main__":
    main()
