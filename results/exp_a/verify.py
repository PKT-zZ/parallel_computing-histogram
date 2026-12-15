"""Validate the requested A matrix, separate CLI comparisons and plotted data."""
from collections import Counter
import math
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from check_results import check_histogram_log, check_measurements, key
from run_bench import parse_int_list


def collect_log(exe, sizes, threads):
    records = []
    for n in sizes:
        for dist in ("uniform", "skewed"):
            for p in threads:
                cmd = [str(exe.resolve()), "--mode", "all", "--n", str(n), "--dist", dist,
                       "--bins", "256", "--threads", str(p), "--seed", "42", "--warmup", "0", "--reps", "1"]
                res = subprocess.run(cmd, capture_output=True, text=True, check=True)
                records.extend([subprocess.list2cmdline(cmd), *res.stdout.splitlines(), "exit=0"])
    return records


def verify_chart(out, plot, sizes, summary):
    from matplotlib.figure import Figure

    expected = {key(r): float(r["speedup"]) for r in summary if r["mode"] != "serial"}
    save = Figure.savefig
    points = Counter()

    def checked_save(fig, *args, **kwargs):
        panels = [(n, d) for n in sorted(sizes) for d in ("skewed", "uniform")]
        for ax, (n, dist) in zip(fig.axes, panels, strict=True):
            assert "p" in ax.get_xlabel() and "Speedup" in ax.get_ylabel() and dist in ax.get_title()
            for line in ax.get_lines():
                if line.get_label() not in ("Histogram atomic", "Histogram local"):
                    continue
                mode = line.get_label().split()[1]
                for p, y in zip(line.get_xdata(), line.get_ydata(), strict=True):
                    k = (n, "256", dist, mode, p)
                    assert math.isclose(y, expected[k]), (k, y, expected[k])
                    points[k] += 1
        assert points == Counter(expected.keys()), "Missing or duplicate chart points"
        return save(fig, *args, **kwargs)

    args = [str(plot), "--group", "A", "--summary", str(out / "summary.csv"),
            "--out-dir", str(out / "figures")]
    with patch.object(sys, "argv", args), patch.object(Figure, "savefig", checked_save):
        status = runpy.run_path(str(plot))["main"]()
    if status or not points:
        raise RuntimeError("Chart generation failed or no chart points were verified")
    return sum(points.values())


def main():
    if not __debug__:
        sys.exit("Validation requires assertions. Run Python without -O or PYTHONOPTIMIZE.")
    if len(sys.argv) != 6:
        sys.exit("Usage: verify.py OUTPUT EXE PLOT_SCRIPT SIZES THREADS")
    out, exe, plot = map(Path, sys.argv[1:4])
    sizes, threads = map(parse_int_list, sys.argv[4:6])
    raw, summary, wall = check_measurements(out, "A", sizes, threads)
    log = out / "bin-checks.log"
    if log.exists():
        sys.exit("Log already exists. Use scripts/check_results.py to check archived data.")
    records = collect_log(exe, sizes, threads)
    matches = check_histogram_log(records, summary)
    points = verify_chart(out, plot, sizes, summary)
    with log.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(records) + "\n")
    print(f"PASS: {len(summary)} configs; {len(raw)} algorithm samples; {len(wall)} process calls; "
          f"{matches} full-vector matches; {points} chart points.")


if __name__ == "__main__":
    main()
