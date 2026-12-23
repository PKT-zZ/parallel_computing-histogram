"""Analyze the separate MI4364 D/E thread sweeps (Python 3.10+, standard library).

The sampling unit is a fresh process, represented by the median of five
algorithm timings and one wall time. Compare only matched rounds within one
input. Inclusive quartiles describe variation across processes. A/C are read
only for comparison.csv, never as baselines for D/E.

Times are in ms, efficiency is a fraction and *_pct fields are percentages.
Strictly faster means '<'. Tied minima each count as fastest. The smaller
thread count breaks ties in p_fast. The recommendation is within the given
parallel mode, even if Serial is preferable. An empty field is inapplicable.
"""

import argparse
import csv
from collections import defaultdict
from fractions import Fraction as F
from pathlib import Path
from statistics import median, quantiles


THREADS = (1, 2, 4, 6, 8, 10, 12, 16)
SIZES = (10**6, 10**7, 10**8)
SERIAL = ("serial", 1)
MODES = {"D": ("atomic", "local"), "E": ("omp",)}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def format_value(value):
    # All decisions use exact values. Convert to decimal only for export.
    return format(float(value), ".15g") if isinstance(value, F) else value


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: format_value(v) for k, v in row.items()})


def read_blocks(path, exp, partial):
    """Index complete group-rounds and require the full design for final export."""
    configs = [SERIAL] + [(m, q) for m in MODES[exp] for q in THREADS]
    rounds = len(configs)
    inputs = [(n, d) for d in (("uniform", "skewed") if exp == "D" else ("NA",))
              for n in SIZES]
    bins = "256" if exp == "D" else "NA"
    groups = {exp + str(i): key for i, key in enumerate(inputs, 1)}
    samples = defaultdict(dict)
    for row in read(path):
        g, r = row["group"], int(row["round"])
        cfg = row["mode"], int(row["threads_req"])
        key = g, r, cfg
        if (groups.get(g) != (int(row["n"]), row["dist"]) or row["bins"] != bins
                or not 1 <= r <= rounds or cfg not in configs or cfg in samples[g, r]
                or int(row["threads_actual"]) != cfg[1] or row["exit_code"] != "0"
                or (row["seed"], row["warmup"], row["reps"]) != ("42", "1", "5")):
            raise ValueError(f"Unexpected or duplicate process: {key}")
        times = [F(row[f"t{i}"]) for i in range(1, 6)]
        mid, wall = median(times), F(row["wall_ms"])
        if min(times) <= 0 or mid != F(row["median_ms"]) or wall < sum(times):
            raise ValueError(f"Invalid timing: {key}")
        samples[g, r][cfg] = mid, wall
    for g, (n, dist) in groups.items():
        valid = [samples[g, r] for r in range(1, rounds + 1)
                 if len(samples[g, r]) == rounds]
        if len(valid) != rounds and not partial:
            raise ValueError(f"{g}: only {len(valid)} of {rounds} complete rounds")
        if valid:
            yield dict(group=g, n=n, bins=bins, dist=dist, seed=42,
                       rounds=len(valid)), configs, valid


def wins(a, b):
    return sum(x < y for x, y in zip(a, b, strict=True))


def stats_by_scope(times, modes, prefix):
    """times[(mode, p)] contains one value per round, ordered by round ID."""
    med = {k: median(v) for k, v in times.items()}
    serial = times[SERIAL]
    overall = list(map(min, zip(*times.values())))
    needed = (2 * len(serial) + 2) // 3
    summary, recs = {}, {}

    for mode in ("serial", *modes):
        keys = [k for k in times if k[0] == mode]
        by_round = list(zip(*(times[k] for k in keys)))
        previous = None
        for k in keys:
            t, p = times[k], k[1]
            q1, _, q3 = quantiles(t, method="inclusive") if len(t) > 1 else t * 3
            s = median(x / y for x, y in zip(serial, t))
            stats = dict(median_ms=med[k], q1_ms=q1, q3_ms=q3, iqr_ms=q3-q1,
                         iqr_pct=100*(q3-q1)/med[k], speedup=s,
                         gain_prev_pct=100*(1-med[k]/previous) if previous else "",
                         vs_serial_wins=wins(t, serial),
                         vs_6_wins=wins(t, times[mode, 6]) if k != SERIAL else "",
                         fastest_rounds=sum(x == y for x, y in zip(t, overall)),
                         mode_fastest_rounds=sum(x == min(v) for x, v in zip(t, by_round)),
                         mode_median_rank=median(1 + sum(y < x for y in v)
                                                 for x, v in zip(t, by_round)))
            if not prefix:
                stats["efficiency"] = s / p
            summary[k] = {prefix + name: val for name, val in stats.items()}
            previous = med[k]

        if mode == "serial":
            continue
        best, second = sorted(keys, key=lambda k: (med[k], k[1]))[:2]

        def near(k, pct):
            return sum(100*x <= (100+pct)*y for x, y in zip(times[k], times[best]))

        def choose(pct):
            return min((k for k in keys if 100*med[k] <= (100+pct)*med[best]
                        and near(k, pct) >= needed), key=lambda k: k[1])

        rec = choose(5)
        stats = dict(p_fast=best[1], p_rec=rec[1], p_rec_2pct=choose(2)[1],
                     p_rec_10pct=choose(10)[1], fast_ms=med[best], rec_ms=med[rec],
                     serial_ms=med[SERIAL], gain_vs_6_pct=100*(1-med[best]/med[mode, 6]),
                     rec_near_rounds=near(rec, 5), rec_cost_pct=100*(med[rec]/med[best]-1),
                     fast_vs_serial_wins=wins(times[best], serial),
                     rec_vs_serial_wins=wins(times[rec], serial),
                     fast_vs_6_wins=wins(times[best], times[mode, 6]),
                     fastest_rounds=summary[best][prefix+"fastest_rounds"],
                     mode_fastest_rounds=summary[best][prefix+"mode_fastest_rounds"],
                     p_second=second[1], second_gap_pct=100*(med[second]/med[best]-1),
                     fast_vs_second_wins=wins(times[best], times[second]))
        recs[mode] = {prefix + name: val for name, val in stats.items()}
    return summary, recs


def analyze(path, exp, partial):
    summary, recs = [], []
    for base, configs, rounds in read_blocks(path, exp, partial):
        data = {k: dict(**base, mode=k[0], threads_req=k[1], threads_actual=k[1])
                for k in configs}
        picks = {mode: dict(**base, mode=mode) for mode in MODES[exp]}
        for idx, prefix in enumerate(("", "wall_")):
            values = {k: [block[k][idx] for block in rounds] for k in configs}
            stats, recommendations = stats_by_scope(values, MODES[exp], prefix)
            for k in configs:
                data[k].update(stats[k])
            for mode in MODES[exp]:
                picks[mode].update(recommendations[mode])
        summary.extend(data.values())
        recs.extend(picks.values())
    return summary, recs


def old_key(row):
    return (int(row["n"]), row["bins"] or "NA", row["dist"] or "NA",
            row["mode"], int(row["threads_req"]))


def compare(root, exp, summary):
    """Match the original A/C and, separately, medians of C balanced rounds."""
    source = "A" if exp == "D" else "C"
    old = root / ("exp_" + source.lower())
    ref = {old_key(r): F(r["batch_wall_ms"]) for r in read(old / "wall.csv")}
    matches = {source: {old_key(r): (F(r["median_ms"]), ref[old_key(r)])
                        for r in read(old / "summary.csv")}}
    if exp == "E":
        grouped = defaultdict(list)
        for row in read(old / "balanced.csv"):
            key = int(row["n"]), "NA", "NA", row["mode"], int(row["threads"])
            mid = median(F(row[f"t{i}"]) for i in range(1, 6))
            grouped[key].append((mid, F(row["wall_ms"])))
        if any(len(v) != 8 for v in grouped.values()):
            raise ValueError("Expected eight rounds in C balanced")
        matches["C_balanced"] = {k: tuple(map(median, zip(*v))) for k, v in grouped.items()}
    output = []
    for label, records in matches.items():
        for row in summary:
            if row["threads_req"] not in (1, 2, 6):
                continue
            before, wall_before = records[old_key(row)]
            now, wall_now = row["median_ms"], row["wall_median_ms"]
            output.append({k: row[k] for k in ("group", "n", "bins", "dist", "seed",
                                               "mode", "threads_req", "threads_actual")}
                          | dict(source=label, old_ms=before, new_ms=now,
                                 change_pct=100*(now/before-1), old_wall_ms=wall_before,
                                 new_wall_ms=wall_now, wall_change_pct=100*(wall_now/wall_before-1)))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--experiment", choices=("D", "E"), help="Process one sweep only")
    parser.add_argument("--partial", action="store_true",
                        help="Preview complete group-rounds only, without writing any files")
    args = parser.parse_args()
    for exp in args.experiment or "DE":
        folder = args.root / f"exp_{exp.lower()}"
        path = folder / "blocks.csv"
        if args.partial and not path.exists():
            continue
        summary, recs = analyze(path, exp, args.partial)
        if not args.partial:
            comparisons = compare(args.root, exp, summary)
            write(folder / "summary.csv", summary)
            write(folder / "recommendations.csv", recs)
            write(folder / "comparison.csv", comparisons)
        print(exp, "PREVIEW" if args.partial else "FINAL", len(summary), "configs")
        for row in recs:
            print(row["group"], row["mode"], row["rounds"], "rounds",
                  "fast/rec", row["p_fast"], row["p_rec"],
                  "fast_ms", format_value(row["fast_ms"]),
                  "wall_fast/rec", row["wall_p_fast"], row["wall_p_rec"])


if __name__ == "__main__":
    main()
