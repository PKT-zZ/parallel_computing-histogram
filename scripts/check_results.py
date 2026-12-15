"""Verify stored A/B/C data without re-running the benchmarks."""
from collections import Counter
import csv
import json
import math
import re
import statistics
from pathlib import Path
import sys


def key(r):
    return (int(r["n"]), r["bins"] or "NA", r["dist"] or "NA",
            r["mode"], int(r["threads_req"]))


def check_measurements(folder, group, sizes, threads):
    """Shared validation for archived data and new runs, including custom A pilots."""
    if not __debug__:
        raise RuntimeError("Validation requires assertions. Run Python without -O.")

    def read(name):
        with (folder / name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    bins = {"A": ["256"], "B": ["16", "64", "256"], "C": ["NA"]}[group]
    dists = ["NA"] if group == "C" else ["uniform", "skewed"]
    modes = ["omp"] if group == "C" else ["atomic", "local"]
    expected = {(n,b,d,m,p) for n in sizes for b in bins for d in dists
                for m in ["serial"] + modes for p in ([1] if m == "serial" else threads)}
    raw, summary, wall = map(read, ["raw.csv", "summary.csv", "wall.csv"])
    for rows, count in [(raw,5), (summary,1), (wall,1)]:
        assert Counter(map(key, rows)) == {k:count for k in expected}, folder
        for r in rows:
            assert (r["seed"], r["warmup"], r["reps"]) == ("42","1","5")
            if rows is not wall:
                assert r["threads_req"] == r["threads_actual"]
                assert r["experiment_group"] == group

    for s in summary:
        k = key(s)
        runs = [r for r in raw if key(r) == k]
        serial = [r for r in raw if key(r) == (*k[:3], "serial", 1)]
        assert sorted(int(r["run_idx"]) for r in runs) == [1,2,3,4,5]
        assert all(r["result_checksum"] == s["result_checksum"] for r in runs + serial), (k, "checksum")
        if group != "C":
            match = re.fullmatch(rf"bin0=([0-9]+);total={k[0]}", s["result_checksum"])
            assert match and int(match[1]) <= k[0], (k, "invalid bin0 or total")
        else:
            print(k[0], k[3], k[4], "result = serial =", int(s["result_checksum"]))
        t = sorted(float(r["time_ms"]) for r in runs)
        base = sorted(float(r["time_ms"]) for r in serial)[2]
        w = next(r for r in wall if key(r) == k)
        assert s["runs_recorded"] == "5" and all(r["config_id"] == s["config_id"] for r in runs)
        assert math.isfinite(float(w["batch_wall_ms"]))
        assert all(math.isfinite(x) and x > 0 for x in t), (k, "invalid time")
        assert w["exit"] == "0" and float(w["batch_wall_ms"]) >= sum(t)
        metrics = dict(min_ms=t[0], q1_ms=t[1], median_ms=t[2], q3_ms=t[3], max_ms=t[4],
                       mean_ms=statistics.mean(t), std_ms=statistics.stdev(t),
                       iqr_ms=t[3]-t[1], serial_median_ms=base, speedup=base/t[2],
                       efficiency=base/t[2]/k[4], throughput_melem_s=k[0]/1000/t[2])
        for column, value in metrics.items():
            tol = 5.001e-7 if column.endswith("_ms") else 5.001e-5
            assert abs(float(s[column])-value) <= tol, (k,column,value,s[column])

    return raw, summary, wall


def check_histogram_log(lines, summary):
    """Check the three runs and both full-vector comparisons of each --mode all call."""
    if not __debug__:
        raise RuntimeError("Validation requires assertions. Run Python without -O.")
    checksums = {key(s): s["result_checksum"] for s in summary}
    expected = Counter(k for k in checksums if k[3] != "serial")
    measured, compared, matches = [], [], Counter()
    for line in lines:
        if line.startswith("run="):
            r = dict(pair.split("=", 1) for pair in line.split())
            r.setdefault("threads_req", "1")
            assert r["run"] == "1" and r["seed"] == "42" and r["threads"] == r["threads_req"]
            assert checksums[key(r)] == f'bin0={r["bin0"]};total={r["total"]}', (key(r), "CLI checksum")
            measured.append(key(r))
        elif line.startswith("compare "):
            r = dict(pair.split("=", 1) for pair in line.split()[1:])
            assert r["match"] == "1" and r["threads"] == r["threads_req"] and r["seed"] == "42"
            compared.append(key(r))
        elif line.startswith("exit="):
            assert line == "exit=0" and len(compared) == 2, "Incomplete or failed --mode all"
            config, p = compared[0][:3], compared[0][4]
            pair = [(*config, mode, p) for mode in ("atomic", "local")]
            assert Counter(compared) == Counter(pair), (config, "compare")
            assert Counter(measured) == Counter([(*config, "serial", 1), *pair]), (config, "run")
            matches.update(compared)
            measured, compared = [], []
    assert not measured and not compared and matches == expected, "Missing or duplicate histogram checks"
    return sum(matches.values())


def check(folder, pilot=False):
    meta = json.loads((folder / "environment.json").read_text(encoding="utf-8"))
    if "batches" in meta:
        sys.exit("Expected a single experiment directory, not appended batches.")
    group = meta["experiment_group"]
    sizes = [100000000] if group == "B" else [1000000, 10000000, 100000000]
    if pilot:
        sizes = [n // 1000 for n in sizes]
    threads = [6] if group == "B" else [1, 2, 6]
    raw, summary, wall = check_measurements(folder, group, sizes, threads)
    if group != "C":
        lines = (folder / "bin-checks.log").read_text(encoding="utf8").splitlines()
        print(check_histogram_log(lines, summary), "full histogram matches")
    noisy = sum(float(r["iqr_ms"]) > .15 * float(r["median_ms"]) for r in summary)
    print(f"{group} PASS | {len(summary)} configs | {len(raw)} samples | {len(wall)} processes | IQR > 15% median for {noisy}")


def check_ryzen(folder):
    def rows(name):
        with (folder/name).open(newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    raw,summary = rows("exp_b_raw.csv"),rows("exp_b_summary.csv")
    assert len(raw)==120 and len(summary)==24
    ratios = []
    for dist in ("uniform","skewed"):
        for bins in ("16","64","256"):
            times = {}
            for mode in ("serial","atomic","local","padded"):
                def match(r):
                    return (r["dist"],r["bins"],r["mode"])==(dist,bins,mode)
                s, = filter(match,summary)
                runs = list(filter(match,raw))
                assert sorted(r["run"] for r in runs)==list("12345")
                p = 1 if mode=="serial" else 6
                for r in [*runs,s]:
                    assert r["seed"]=="42" and r["n"]=="100000000" and r["experiment"]=="B"
                    assert int(r["actual_threads"])==int(r["threads_req"])==p
                if mode=="serial":
                    ref = runs[0]["bin0"]
                assert all(r["bin0"]==ref and r["total"]==s["n"] and r["warmup"]=="1" for r in runs)
                lo,q1,t,q3,hi = sorted(float(r["time_ms"]) for r in runs)
                assert lo>0 and s["reps"]=="5"
                times[mode] = t
                speed = times["serial"]/t
                values = dict(median_ms=t,iqr_ms=q3-q1,min_ms=lo,max_ms=hi,speedup=speed,
                              efficiency=speed/p,throughput_melem_s=100000/t,
                              aux_memory_bytes=8*p*int(bins) if mode in ("local","padded") else 0)
                for k,v in values.items():
                    assert abs(float(s[k])-v)<=(.005001 if k=="throughput_melem_s" else .00005001), (k,v,s)
            ratios.append(times["atomic"]/times["local"])
    print("Ryzen B PASS | 120 samples | Atomic/Local",min(ratios),max(ratios))

if __name__ == "__main__":
    if not __debug__ or sys.argv[2:] not in ([],["--pilot"],["--ryzen"]) or len(sys.argv)<2:
        sys.exit("Usage: python scripts/check_results.py DIRECTORY [--pilot | --ryzen] (assertions required)")
    if "--ryzen" in sys.argv:
        check_ryzen(Path(sys.argv[1]))
    else:
        check(Path(sys.argv[1]), "--pilot" in sys.argv)
