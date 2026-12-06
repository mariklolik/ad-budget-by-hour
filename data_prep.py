import argparse
import csv
import math
from datetime import date
from io import TextIOWrapper
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile


def half_hour_kwh(rows):
    power = {}
    for row in rows:
        try:
            hour, minute, second = map(int, row["Time"].split(":"))
            kw = float(row["Global_active_power"])
        except (ValueError, TypeError):
            return None
        slot = 60 * hour + minute
        if not (0 <= hour < 24 and 0 <= minute < 60 and second == 0):
            return None
        if slot in power or not math.isfinite(kw) or kw < 0:
            return None
        power[slot] = kw
    if len(power) != 1440:
        return None
    return [sum(power[i] for i in range(start, start + 30)) / 60
            for start in range(0, 1440, 30)]


def convert(archive: Path, output: Path):
    with ZipFile(archive) as source, source.open("household_power_consumption.txt") as raw:
        rows = csv.DictReader(TextIOWrapper(raw, encoding="ascii"), delimiter=";")
        with output.open("w", newline="", encoding="utf-8") as target:
            writer = csv.writer(target)
            writer.writerow(["date", *(f"kwh_{i:02}" for i in range(48))])
            for stamp, readings in groupby(rows, key=lambda row: row["Date"]):
                day, month, year = map(int, stamp.split("/"))
                if 2007 <= year <= 2010:
                    values = half_hour_kwh(readings)
                    if values is not None:
                        writer.writerow([date(year, month, day).isoformat(),
                                         *(f"{value:.8f}" for value in values)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    convert(args.archive, args.output)
