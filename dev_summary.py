import argparse
import csv
import hashlib
import json
from pathlib import Path
from statistics import mean

from experiment import CAPACITIES, METHODS, group, load_days, run_day


def summarize(path, out):
    frozen = json.loads((out / "frozen.json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != frozen["input_sha256"]:
        raise ValueError("Input file differs from frozen manifest")
    rows = []
    manifest = []
    for split, years in [("train", (2007, 2008)), ("validation", (2009,)), ("test", (2010,))]:
        days = load_days(path, years)
        manifest.extend((day, split) for day in days)
        if split == "test":
            with (out / "daily.csv").open() as stream:
                evaluated = {row["day"] for row in csv.DictReader(stream)}
            if evaluated != {str(day) for day in days}:
                raise ValueError("Test manifest mismatch")
            continue
        if len(days) != frozen[f"{split}_days"]:
            raise ValueError("Development manifest mismatch")
        for capacity in CAPACITIES:
            oracle = {d: run_day(load, capacity, "oracle")[0] for d, load in days.items()}
            for method in METHODS:
                runs = []
                for day, load in days.items():
                    reserve = 0.0
                    if method in ("calendar", "pooled"):
                        model = frozen["models"][f"{method}-{capacity}"]
                        reserve = model["reserve"][group(day, method)]
                    benefit, used = run_day(load, capacity, method, reserve)
                    runs.append((benefit, used / capacity, max(0, used-capacity), oracle[day]-benefit))
                benefits, utilizations, violations, gaps = zip(*runs)
                rows.append((split, capacity, method, len(runs), mean(benefits),
                             mean(utilizations), max(violations), mean(gaps)))
    with (out / "development.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("split", "capacity", "method", "days", "mean_benefit",
                         "mean_utilization", "max_budget_violation", "mean_oracle_gap"))
        writer.writerows(rows)
    with (out / "split.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("day", "split"))
        writer.writerows(manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    summarize(args.data, args.out)
