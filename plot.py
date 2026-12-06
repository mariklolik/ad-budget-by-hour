import argparse
import csv
from collections import defaultdict
from pathlib import Path
from statistics import mean

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator


def plot(source: Path, output: Path):
    benefits = defaultdict(list)
    paired = defaultdict(dict)
    with source.open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            capacity, method = float(row["capacity"]), row["method"]
            benefit = float(row["benefit"])
            benefits[capacity, method].append(benefit)
            if capacity == 2 and method in ("calendar", "wait_then_drain", "evening"):
                paired[row["day"]][method] = benefit
    monthly = defaultdict(list)
    for day, values in sorted(paired.items()):
        for baseline in ("evening", "wait_then_drain"):
            monthly[int(day[5:7]), baseline].append(values["calendar"] - values[baseline])

    plt.rcParams.update({"font.size": 8, "font.family": "DejaVu Sans", "pdf.fonttype": 42})
    fig, (left, right) = plt.subplots(1, 2, figsize=(6.76, 1.92))
    fig.subplots_adjust(left=.075, right=.985, bottom=.33, top=.85, wspace=.34)
    for ax in (left, right):
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(length=2.5, pad=2)
        ax.grid(axis="y", color="#dce2e5", linewidth=.55)
        ax.set_axisbelow(True)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=4))
        ax.spines[["left", "bottom"]].set_color("#818b93")

    capacities = sorted({capacity for capacity, _ in benefits})
    assert all(abs(mean(benefits[b, "calendar"]) - mean(benefits[b, "wait_then_drain"])) < 1e-8
               for b in capacities)
    for method, name, color, marker, style in (
        ("greedy", "Сразу", "#70777d", "x", "--"),
        ("evening", "Только пик", "#d68126", "s", ":"),
        ("calendar", "С 17:00 / с резервом", "#245d79", "o", "-"),
    ):
        left.plot(capacities, [mean(benefits[b, method]) for b in capacities],
                  label=name, color=color, marker=marker, markersize=3.5,
                  linewidth=1.5, linestyle=style)
    left.set(xticks=capacities, xlabel="Ёмкость батареи, кВт·ч")
    left.set_ylim(bottom=0)
    left.set_title("Замещённая покупка, у.е./день", loc="left", fontsize=9)
    left.legend(loc="upper left", frameon=False, handlelength=1.7,
                handletextpad=.45, borderaxespad=.12, labelspacing=.12, fontsize=6.9)

    months = sorted({month for month, _ in monthly})
    assert months and all(1 <= month <= 12 for month in months)
    right.bar(months, [mean(monthly[m, "evening"]) for m in months], width=.68,
              color="#245d79", label="К правилу «только пик»")
    right.plot(months, [mean(monthly[m, "wait_then_drain"]) for m in months],
               color="#bf6726", marker="o", markersize=2.8, linewidth=1.2,
               label="К правилу «с 17:00»")
    right.set(xticks=months[::2], xlabel="Месяц 2010 года")
    right.margins(y=.10)
    right.set_title("Выигрыш резерва (2 кВт·ч), у.е./день", loc="left", fontsize=9)
    right.legend(loc="upper center", bbox_to_anchor=(.5, -.43), ncol=2, fontsize=6.9,
                 handlelength=1, columnspacing=.7, frameon=False, borderaxespad=0)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(args.source, args.output)
