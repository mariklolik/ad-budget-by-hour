import argparse
import csv
import hashlib
import json
import math
import random
from collections import defaultdict
from datetime import date
from pathlib import Path
from statistics import mean

PRICES = (1,) * 14 + (2,) * 20 + (4,) * 8 + (2,) * 6
CAPACITIES = (1, 2, 4)
QUANTILES = (0.1, 0.5, 0.9)
METHODS = ("greedy", "evening", "wait_then_drain", "pooled", "calendar", "oracle")
TOL = 1e-8


def load_days(path, years):
    days = {}
    with path.open(newline="") as stream:
        rows = csv.reader(stream)
        next(rows)
        for day_string, *values in rows:
            day = date.fromisoformat(day_string)
            if day.year not in years:
                continue
            load = tuple(map(float, values))
            if day in days or len(load) != 48 or not all(math.isfinite(x) and x >= 0 for x in load):
                raise ValueError(f"Invalid load for {day}")
            days[day] = load
    if {day.year for day in days} != set(years):
        raise ValueError(f"Missing data for years {years}")
    return dict(sorted(days.items()))


def quantile(values, q):
    ordered = sorted(values)
    position = (len(ordered) - 1) * q
    low = math.floor(position)
    return ordered[low] + (ordered[math.ceil(position)] - ordered[low]) * (position - low)


def group(day, method):
    if method == "pooled":
        return "all"
    return "weekend" if day.weekday() >= 5 else "weekday"


def run_day(load, capacity, method, reserve=0.0, trace=None):
    remaining = float(capacity)
    benefit = 0.0
    slots = range(48)
    if method == "oracle":
        slots = sorted(slots, key=PRICES.__getitem__, reverse=True)
    for t in slots:
        available = remaining
        if method == "evening" and PRICES[t] != 4:
            continue
        if method == "wait_then_drain" and t < 34:
            continue
        if method in ("calendar", "pooled") and t < 34:
            if PRICES[t] == 1:
                continue
            available = max(0.0, remaining - reserve)
        amount = min(available, load[t], 0.5)
        if trace is not None:
            trace[t] = amount
        remaining -= amount
        benefit += amount * PRICES[t]
    used = capacity - remaining
    return benefit, used


def check_model():
    high = [1.0] * 48
    assert run_day(high, 2, "evening") == (8, 2)
    assert run_day(high, 2, "greedy") == (2, 2)
    assert run_day(high, 2, "calendar", 2) == (8, 2)
    late = [0.0] * 42 + [1.0] * 6
    assert run_day(late, 2, "evening") == (0, 0)
    assert run_day(late, 2, "wait_then_drain") == (4, 2)
    assert run_day(late, 2, "oracle") == (4, 2)
    for method in METHODS[:-1]:
        left, right = [0.0] * 48, [0.0] * 48
        run_day(high, 2, method, 1, left)
        run_day(high[:30] + [0.0] * 18, 2, method, 1, right)
        assert left[:30] == right[:30]


def tune(path, out):
    train = load_days(path, (2007, 2008))
    val = load_days(path, (2009,))
    if max(train) >= min(val):
        raise ValueError("Nonchronological split")
    models = {}
    trials_by_model = {}
    for method in ("calendar", "pooled"):
        samples = defaultdict(list)
        for day, load in train.items():
            samples[group(day, method)].append(sum(min(0.5, x) for x in load[34:42]))
        for capacity in CAPACITIES:
            trials = []
            for q in QUANTILES:
                reserve = {key: quantile(values, q) for key, values in samples.items()}
                score = mean(run_day(load, capacity, method, reserve[group(day, method)])[0]
                             for day, load in val.items())
                train_score = mean(run_day(load, capacity, method, reserve[group(day, method)])[0]
                                   for day, load in train.items())
                trials.append(dict(q=q, reserve=reserve, validation_mean=score, train_mean=train_score))
            trials_by_model[f"{method}-{capacity}"] = trials
            models[f"{method}-{capacity}"] = max(trials, key=lambda x: x["validation_mean"])
    frozen = dict(train_days=len(train), validation_days=len(val), validation_end=str(max(val)),
                  implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  trials=trials_by_model, models=models)
    (out / "frozen.json").write_text(json.dumps(frozen, indent=2) + "\n")


def block_interval(gains):
    rng = random.Random(20261206)
    n = len(gains)
    bootstrap = []
    for _ in range(5000):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample.extend(gains[(start + j) % n] for j in range(7))
        bootstrap.append(mean(sample[:n]))
    return [quantile(bootstrap, q) for q in (.025, .975)]


def evaluate(path, out):
    frozen = json.loads((out / "frozen.json").read_text())
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != frozen["implementation_sha256"]:
        raise ValueError("Implementation changed since tuning")
    if hashlib.sha256(path.read_bytes()).hexdigest() != frozen["input_sha256"]:
        raise ValueError("Input file changed since tuning")
    test = load_days(path, (2010,))
    if min(test) <= date.fromisoformat(frozen["validation_end"]):
        raise ValueError("Nonchronological split")
    records = []
    for day, load in test.items():
        for capacity in CAPACITIES:
            oracle, _ = run_day(load, capacity, "oracle")
            for method in METHODS:
                reserve = 0.0
                if method in ("calendar", "pooled"):
                    model = frozen["models"][f"{method}-{capacity}"]
                    reserve = model["reserve"][group(day, method)]
                benefit, used = run_day(load, capacity, method, reserve)
                if benefit > oracle + TOL or used > capacity + TOL:
                    raise ValueError(f"Infeasible result: {day} {capacity} {method}")
                records.append(dict(day=str(day), capacity=capacity, method=method,
                                    benefit=benefit, utilization=used / capacity,
                                    violation=max(0, used-capacity), oracle_gap=oracle-benefit))
    summary = []
    for capacity in CAPACITIES:
        for method in METHODS:
            rows = [r for r in records if r["capacity"] == capacity and r["method"] == method]
            summary.append(dict(capacity=capacity, method=method,
                                mean_benefit=mean(r["benefit"] for r in rows),
                                mean_utilization=mean(r["utilization"] for r in rows),
                                max_budget_violation=max(r["violation"] for r in rows),
                                mean_oracle_gap=mean(r["oracle_gap"] for r in rows)))
    selected = {(r["day"], r["method"]): r["benefit"] for r in records if r["capacity"] == 2}
    contrasts = {}
    for method in ("evening", "wait_then_drain", "pooled", "greedy"):
        differences = [selected[str(day), "calendar"] - selected[str(day), method] for day in test]
        contrasts[method] = dict(mean=mean(differences), ci95=block_interval(differences))
    result = dict(test_days=len(test), first=str(min(test)), last=str(max(test)),
                  methods=summary, calendar_minus_comparator_B2=contrasts)
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    with (out / "daily.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("tune", "evaluate"))
    parser.add_argument("data", type=Path)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    check_model()
    if args.stage == "tune":
        tune(args.data, args.out)
    else:
        evaluate(args.data, args.out)
