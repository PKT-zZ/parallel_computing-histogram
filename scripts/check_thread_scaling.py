"""Audit D/E against the saved CLI output. Never run a benchmark or rewrite data.

From the repo: python scripts/check_thread_scaling.py --root results
Use --measurements-only before the statistics have been generated.
"""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys


LEVELS = (1, 2, 4, 6, 8, 10, 12, 16)
SIZES = (10**6, 10**7, 10**8)
PLAN_FIELDS = "round group position n bins dist mode threads_req seed warmup reps".split()
RUN_FIELDS = ("bin0", "total", "result")


def require(valid, message):
    if not valid:
        raise ValueError(message)


def check(row, expected, context):
    for field, value in expected.items():
        actual = row.get(field)
        require(actual is not None and str(actual) == str(value),
                f"{context} {field}: expected {value!r}, found {actual!r}")


def number(text):
    x = Decimal(str(text))
    require(x.is_finite(), f"Nonfinite value: {text}")
    return x


def near(actual, expected, context, tol="0.00000051"):
    require(abs(number(actual) - expected) <= Decimal(tol),
            f"{context}: expected {expected}, found {actual}")


def rows(folder, name):
    with (folder / name).open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        fields = reader.fieldnames or []
        require(fields and len(fields) == len(set(fields)), f"{name}: missing or duplicate headers")
        for i, row in enumerate(reader, 2):
            require(None not in row and None not in row.values(), f"{name}:{i} malformed row")
            yield row


def records(folder, name):
    with (folder / name).open(encoding="utf-8-sig") as f:
        for line in f:
            yield json.loads(line)


def validate_metadata(folder, exp, build):
    env = json.loads((folder/"environment.json").read_text(encoding="utf-8-sig"))
    prov = json.loads((folder/"provenance.json").read_text(encoding="utf-8-sig"))
    exe = "histogram_bench.exe" if exp == "D" else "dot_product.exe"
    check(prov, dict(exp=exp, executable=exe, data_seed=42, tracked_source_status="",
                     order_seed=4365 if exp == "D" else 4364), "provenance")
    require(prov["threads"] == list(LEVELS) and re.fullmatch("[a-f0-9]{40}", prov["git_head"]),
            "Unexpected thread set or Git ID")
    require(env["omp"]["OMP_DYNAMIC"] == "FALSE" and "omp_dynamic=0" in env["info"].split(),
            "Dynamic teams not disabled")
    hashes = [prov[k+"_sha256"] for k in ("runner", "executable", "compile_commands")]
    require(all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes), "Malformed SHA-256")
    if build:
        script = Path(__file__).resolve().with_name("run_thread_scaling.py")
        files = [script, build/exe, build/"compile_commands.json"]
        for path, h in zip(files, hashes, strict=True):
            require(hashlib.sha256(path.read_bytes()).hexdigest() == h, f"SHA-256 mismatch: {path}")
        for rel, h in prov["algorithm_sources_sha256"].items():
            path = (script.parents[1]/rel).resolve()
            require(path.is_relative_to(script.parents[1]) and
                    hashlib.sha256(path.read_bytes()).hexdigest() == h, f"SHA-256 mismatch: {rel}")
        print(f"{exp}: executable, compile database, runner and sources match recorded SHA-256")
    return prov, env


def inputs(exp):
    dists = ["uniform", "skewed"] if exp == "D" else ["NA"]
    return {f"{exp}{i+1}": (n, dist) for i, (n, dist) in enumerate(
            (n, dist) for dist in dists for n in SIZES)}


def validate_plan(folder, cases, configs):
    plan = list(rows(folder, "schedule.csv"))
    k = len(configs)
    require(len(plan) == len(cases)*k*k, "Wrong length of schedule")
    positions = defaultdict(list)
    for i, job in enumerate(plan):
        group = job["group"]
        n, dist = cases[group]
        mode, p = job["mode"], int(job["threads_req"])
        require((mode, p) in configs, f"Unexpected configuration {mode}/{p}")
        check(job, dict(round=1+i//(len(cases)*k), position=1+i%k, n=n, dist=dist,
                        bins=256 if dist != "NA" else "NA", seed=42, warmup=1, reps=5),
              f"schedule.csv:{i+2}")
        require(job["group"] == plan[i-i%k]["group"], f"Broken group at {i+1}")
        positions[group, mode, p].append((int(job["round"]), int(job["position"])))
    for group in cases:
        for mode, p in configs:
            history = positions[group, mode, p]
            for column, name in enumerate(["round", "position"]):
                require(sorted(t[column] for t in history) == list(range(1, k+1)),
                        f"Unbalanced {name}: {group} {mode} {p}")
    return plan


def parse_line(line):
    tokens = line.split()
    fields = tokens if tokens[0].startswith("run=") else tokens[1:]
    values = dict(token.split("=", 1) for token in fields)
    require(len(values) == len(fields), f"Duplicate field in {line}")
    return values


def validate_command(rec, exp, context):
    job, argv = rec["job"], rec["argv"]
    require(rec["exit_code"] == 0 and not rec["stderr"].strip(), f"{context}: CLI error")
    datetime.fromisoformat(rec["started"])
    exe = "histogram_bench" if exp == "D" else "dot_product"
    name = argv[0].replace(chr(92), "/").split("/")[-1]
    require(name in (exe, exe+".exe"), f"{context}: unexpected executable {name}")
    opts = {f"--{k}": str(job[k]) for k in ["mode", "n", "seed", "warmup", "reps"]}
    opts["--threads"] = str(job["threads_req"])
    if exp == "D":
        opts.update({"--dist": job["dist"], "--bins": str(job["bins"])})
    require(len(argv) == 1+2*len(opts) and dict(zip(argv[1::2], argv[2::2])) == opts,
            f"{context}: unexpected arguments {argv}")


def validate_cli(rec, exp, modes, reference, context):
    """Read the executable's own fields independently of CSV generation."""
    job = rec["job"]
    validate_command(rec, exp, context)
    lines = [s for s in rec["stdout"].splitlines() if s.strip()]
    runs = [parse_line(s) for s in lines if s.startswith("run=")]
    summaries = [parse_line(s) for s in lines if s.startswith("summary ")]
    compares = [parse_line(s) for s in lines if s.startswith("compare ")]
    reps = int(job["reps"])
    require(len(runs) == reps * len(modes) and len(summaries) == len(modes)
            and len(compares) == len(modes)-1
            and len(lines) == len(runs)+len(summaries)+len(compares), f"{context}: bad output size")
    expected = dict(n=job["n"], seed=42)
    if exp == "D":
        expected.update(dist=job["dist"], bins=256)
    all_times = []
    for i, mode in enumerate(modes):
        q = 1 if mode == "serial" else int(job["threads_req"])
        params = dict(expected, mode=mode, threads=q)
        if mode != "serial":
            params.update(threads_req=q)
        times = []
        for j, row in enumerate(runs[i*reps:(i+1)*reps], 1):
            check(row, dict(params, run=j), context)
            if exp == "D":
                check(row, {"total": job["n"]}, context)
                require(0 <= int(row["bin0"]) <= int(row["total"]), f"{context}: invalid bin 0")
            else:
                require(0 <= int(row["result"]) <= 65025*int(row["n"]), f"{context}: invalid dot")
            values = {k: row.get(k, "NA") for k in RUN_FIELDS}
            check(values, reference.setdefault(job["group"], values), f"{context} vs Serial")
            times.append(number(row["time_ms"]))
        all_times.extend(times)
        require(min(times) > 0, f"{context}: nonpositive elapsed time")
        summary = summaries[i]
        count_field = "bin0" if exp == "D" else "result"
        check(summary, dict(params, warmup=job["warmup"], reps=reps,
                            **{count_field: values[count_field]}), context)
        for field, fn in [("median_ms", median), ("min_ms", min), ("max_ms", max)]:
            near(summary[field], fn(times), f"{context} CLI {field}")
        if exp == "D":
            iqr = sorted(times)[3]-sorted(times)[1] if reps == 5 else Decimal(0)
            near(summary["iqr_ms"], iqr, f"{context} CLI IQR", "0.00000151")
        if i:
            if exp == "E":
                params.pop("mode")
            check(compares[i-1], dict(params, match=1), f"{context} compare")
    require(number(rec["wall_ms"]) >= sum(all_times), f"{context}: wall shorter than runs")
    return all_times


def validate_checks(folder, exp, cases, modes):
    seen, reference = Counter(), {}
    lines = []
    for i, rec in enumerate(records(folder, "checks.jsonl"), 1):
        context = f"checks.jsonl:{i}"
        job = rec["job"]
        group = job["group"]
        n, dist = cases[group]
        check(job, dict(round=0, mode="all" if exp == "D" else "both", n=n, dist=dist,
                        bins=256 if exp == "D" else "NA", seed=42, warmup=0, reps=1), context)
        validate_cli(rec, exp, ["serial", *modes], reference, context)
        lines.extend([subprocess.list2cmdline(rec["argv"]), *rec["stdout"].splitlines(), "exit=0"])
        seen[group, int(job["threads_req"])] += 1
    require(seen == {(g, p): 1 for g in cases for p in LEVELS}, "Missing/duplicate checks")
    log = folder / ("bin-checks.log" if exp == "D" else "result-checks.log")
    actual = log.read_text(encoding="utf-8-sig").splitlines()
    require([s for s in actual if s.strip()] == [s for s in lines if s.strip()],
            f"{log.name} disagrees with checks.jsonl")
    print(f"{exp}: {len(seen)} separate prechecks, {len(seen)*len(modes)} matches vs Serial")
    return reference


def validate_pilot(folder, exp, plan, reference, modes):
    small = {}
    for i, (p, rec) in enumerate(zip(LEVELS, records(folder, "smoke.jsonl"), strict=True), 1):
        context = f"smoke.jsonl:{i}"
        check(rec["job"], dict(mode="all" if exp == "D" else "both", n=50021, threads_req=p,
                               warmup=0, reps=1, seed=42, round=0, group=exp+"1", position=i,
                               bins=256 if exp == "D" else "NA",
                               dist="uniform" if exp == "D" else "NA"), context)
        validate_cli(rec, exp, ["serial", *modes], small, context)
    pilot = [j for j in plan if j["round"] == "1"]
    for i, (job, rec) in enumerate(zip(pilot, records(folder, "pilot.jsonl"), strict=True), 1):
        context = f"pilot.jsonl:{i}"
        check(rec["job"], job, context)
        validate_cli(rec, exp, [job["mode"]], reference, context)
    print(f"{exp}: {len(LEVELS)} smoke and {len(pilot)} pilot processes checked separately")


def validate_measurements(folder, exp, plan, reference):
    raw = iter(rows(folder, "raw.csv"))
    samples = defaultdict(list)
    sources = [plan, records(folder, "runs.jsonl"), rows(folder, "blocks.csv"), rows(folder, "wall.csv")]
    for i, (job, rec, block, wall) in enumerate(zip(*sources, strict=True), 1):
        context = f"{exp} process {i}"
        fields = {k: job[k] for k in PLAN_FIELDS}
        check(rec["job"], fields, f"{context} JSON")
        times = validate_cli(rec, exp, [job["mode"]], reference, context)
        fields["threads_actual"] = job["threads_req"]
        check(wall, dict(fields, exit_code=0, command=subprocess.list2cmdline(rec["argv"])),
              f"{context} wall.csv")
        wall_time = number(rec["wall_ms"])
        near(wall["wall_ms"], wall_time, f"{context} W")
        fields.update(reference[job["group"]])
        check(block, dict(fields, exit_code=0), f"{context} blocks.csv")
        near(block["wall_ms"], wall_time, f"{context} block W")
        near(block["median_ms"], median(times), f"{context} M")
        for j, t in enumerate(times, 1):
            r = next(raw, None)
            require(r is not None, f"{context} missing raw run {j}")
            check(r, dict(fields, run=j), f"{context} raw.csv")
            require(number(r["time_ms"]) == number(block[f"t{j}"]) == t,
                    f"{context}: time mismatch at run {j}")
        key = (int(job["n"]), job["dist"], job["mode"], int(job["threads_req"]))
        samples[key].append((median(times), number(block["wall_ms"])))
    require(next(raw, None) is None, "Extra rows in raw.csv")
    print(f"{exp}: {len(samples)} configs, {len(plan)} processes, {5*len(plan)} timed calls, "
          "balanced positions, CLI output and CSV agree")
    return samples


def check_metrics(row, expected, context, prefix=""):
    for name, value in expected.items():
        field = prefix + name
        if isinstance(value, Decimal):
            near(row[field], value, f"{context} {field}")
        else:
            check(row, {field: value}, context)


def config(row):
    return int(row["n"]), row["dist"] or "NA", row["mode"], int(row["threads_req"])


def validate_stats(folder, exp, samples, confirmation=False):
    """Reconstruct the statistics from CLI times, independently of the exporter."""
    groups = {case: label for label, case in inputs(exp).items()}
    summary, picks = {}, {}
    for name, table in [("summary.csv", summary), ("recommendations.csv", picks)]:
        for row in rows(folder, name):
            case = int(row["n"]), row["dist"]
            k = (*case, row["mode"])
            if table is summary:
                k = config(row)
                check(row, {"threads_actual": k[-1]}, k)
            check(row, dict(group=groups[case], seed=42, bins=256 if exp == "D" else "NA",
                            rounds=17 if exp == "D" and not confirmation else 9), k)
            require(k not in table, f"{name}: duplicate {k}")
            table[k] = row
    require(summary.keys() == samples.keys(), "Unexpected summary.csv configurations")
    expected = {k[:3] for k in samples if k[2] != "serial"}
    require(picks.keys() == expected, "Unexpected recommendations.csv configurations")

    for idx, prefix in enumerate(["", "wall_"]):
        series = {k: [v[idx] for v in data] for k, data in samples.items()}
        med = {k: median(t) for k, t in series.items()}

        def wins(x, y):
            return sum(a < b for a, b in zip(series[x], series[y], strict=True))

        def ranks(key, count_serial):
            # A rank of one includes ties. Overall uses Serial and all modes.
            rivals = [v for k, v in series.items() if k[:2] == key[:2]
                      and (count_serial or k[2] == key[2])]
            return [1 + sum(t[i] < x for t in rivals) for i, x in enumerate(series[key])]

        for k, data in series.items():
            values = sorted(data)
            # With R=17 or R=9 inclusive quartiles land exactly on observations.
            q1, q3 = values[len(data)//4], values[3*len(data)//4]
            serial = (*k[:2], "serial", 1)
            p = k[-1]
            gain = ""
            if p > 1:
                before = med[(*k[:3], LEVELS[LEVELS.index(p)-1])]
                gain = 100*(before-med[k])/before
            ratios = [a/b for a, b in zip(series[serial], data, strict=True)]
            mode_ranks = ranks(k, False)
            computed = dict(median_ms=med[k], q1_ms=q1, q3_ms=q3, iqr_ms=q3-q1,
                            iqr_pct=100*(q3-q1)/med[k], speedup=median(ratios),
                            gain_prev_pct=gain, vs_serial_wins=wins(k, serial),
                            vs_6_wins="" if k == serial else wins(k, (*k[:3], 6)),
                            fastest_rounds=ranks(k, True).count(1),
                            mode_fastest_rounds=mode_ranks.count(1),
                            mode_median_rank=median(mode_ranks))
            if not prefix:
                computed["efficiency"] = median(ratios)/p
            check_metrics(summary[k], computed, k, prefix)

        for case, row in picks.items():
            ordered = sorted([(*case, p) for p in LEVELS], key=lambda k: (med[k], k[-1]))
            fast, second = ordered[:2]
            serial, six = (*case[:2], "serial", 1), (*case, 6)
            best = med[fast]
            limit = len(series[fast])
            chosen, counts = {}, {}
            for pct in [2, 5, 10]:
                for p in LEVELS:
                    k = (*case, p)
                    within = sum(100*x <= (100+pct)*y for x, y in zip(series[k], series[fast]))
                    if med[k]*100 <= best*(100+pct) and 3*within >= 2*limit:
                        chosen[pct] = k
                        counts[pct] = within
                        break
            rec = chosen[5]
            computed = dict(p_fast=fast[-1], p_second=second[-1], p_rec=rec[-1],
                            p_rec_2pct=chosen[2][-1], p_rec_10pct=chosen[10][-1],
                            fast_ms=best, rec_ms=med[rec], serial_ms=med[serial],
                            rec_near_rounds=counts[5], rec_cost_pct=100*(med[rec]-best)/best,
                            gain_vs_6_pct=100*(med[six]-best)/med[six],
                            fast_vs_serial_wins=wins(fast, serial),
                            rec_vs_serial_wins=wins(rec, serial), fast_vs_6_wins=wins(fast, six),
                            fastest_rounds=ranks(fast, True).count(1),
                            mode_fastest_rounds=ranks(fast, False).count(1),
                            second_gap_pct=100*(med[second]-best)/best,
                            fast_vs_second_wins=wins(fast, second))
            check_metrics(row, computed, case, prefix)
    print(f"{exp}: recomputed summary, ranks, {len(picks)} recommendations (M/W, 2/5/10%)")


def validate_comparisons(folder, exp, samples):
    """Use old raw measurements rather than the old summary as a second check."""
    source = "A" if exp == "D" else "C"
    old = folder.parent / f"exp_{source.lower()}"
    history = defaultdict(list)
    for row in rows(old, "raw.csv"):
        history[config(row)].append(number(row["time_ms"]))
    records_old = {}
    for row in rows(old, "wall.csv"):
        k = config(row)
        require(len(history[k]) == 5, f"Missing archived timings {k}")
        records_old[source, k] = median(history[k]), number(row["batch_wall_ms"])
    sources = [source]
    if exp == "E":
        sources.append("C_balanced")
        balanced = defaultdict(list)
        for row in rows(old, "balanced.csv"):
            k = int(row["n"]), "NA", row["mode"], int(row["threads"])
            mid = median(number(row[f"t{i}"]) for i in range(1, 6))
            balanced[k].append((mid, number(row["wall_ms"])))
        for k, values in balanced.items():
            require(len(values) == 8, f"Missing balanced C timings {k}")
            records_old["C_balanced", k] = tuple(median(col) for col in zip(*values))
    cases = {case: label for label, case in inputs(exp).items()}
    expected = {(s, k) for s in sources for k in samples if k[-1] in (1, 2, 6)}
    count = len(expected)
    for row in rows(folder, "comparison.csv"):
        k = config(row)
        index = row["source"], k
        require(index in expected, f"comparison.csv unexpected/duplicate match {index}")
        expected.remove(index)
        check(row, dict(group=cases[k[:2]], bins=256 if exp == "D" else "NA",
                        threads_actual=k[-1], seed=42), index)
        before, old_w = records_old[index]
        now, new_w = [median(col) for col in zip(*samples[k])]
        check_metrics(row, dict(old_ms=before, old_wall_ms=old_w, new_ms=now, new_wall_ms=new_w,
                                change_pct=100*(now-before)/before,
                                wall_change_pct=100*(new_w-old_w)/old_w), index)
    require(not expected, f"Missing comparisons: {expected}")
    print(f"{exp}: {count} checks against archived {' and '.join(sources)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("results"))
    parser.add_argument("--group", "--experiment", choices=("D", "E"))
    parser.add_argument("--build", type=Path,
                        help="Also compare captured SHA-256 with the original build and source files")
    parser.add_argument("--measurements-only", action="store_true",
                        help="Skip summary, recommendation and historical comparisons")
    parser.add_argument("--with-confirmation", action="store_true",
                        help="Also recompute the separate nine-round Local and dot results")
    args = parser.parse_args()
    metadata = {}
    for exp in args.group or "DE":
        folder = args.root / f"exp_{exp.lower()}"
        metadata[exp] = validate_metadata(folder, exp, args.build)
        modes = ["atomic", "local"] if exp == "D" else ["omp"]
        configs = [("serial", 1)] + [(m, p) for m in modes for p in LEVELS]
        cases = inputs(exp)
        plan = validate_plan(folder, cases, configs)
        reference = validate_checks(folder, exp, cases, modes)
        validate_pilot(folder, exp, plan, reference, modes)
        samples = validate_measurements(folder, exp, plan, reference)
        if not args.measurements_only:
            validate_stats(folder, exp, samples)
            validate_comparisons(folder, exp, samples)
        if args.with_confirmation:
            dest = folder / "confirmation"
            mode = "local" if exp == "D" else "omp"
            configs = [("serial", 1), *((mode, p) for p in LEVELS)]
            plan = validate_plan(dest, cases, configs)
            samples = validate_measurements(dest, exp, plan, reference)
            if not args.measurements_only:
                validate_stats(dest, exp, samples, confirmation=True)
            print(f"{exp}: independent confirmation check passed")
        print(f"{exp}: PASS" + (" (measurements only)" if args.measurements_only else ""))
    if len(metadata) == 2:
        (d, env_d), (e, env_e) = metadata.values()
        for field in ["git_head", "compile_commands_sha256", "runner_sha256", "algorithm_sources_sha256"]:
            require(d[field] == e[field], f"D/E provenance mismatch: {field}")
        for field in ["compiler", "platform", "logical", "omp"]:
            require(env_d[field] == env_e[field], f"D/E environment mismatch: {field}")
        print("D and E use the same source hashes, revision, runner, build settings and OpenMP environment")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, IndexError, InvalidOperation,
            csv.Error, ZeroDivisionError) as error:
        sys.exit(f"FAIL: {error}")
