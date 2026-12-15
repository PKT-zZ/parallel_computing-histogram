"""Local process-time probe for the pinned TV3 histogram runner."""
import csv
import runpy
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns
from unittest.mock import patch

runner = Path(sys.argv.pop(1)).resolve()
out = Path(sys.argv[sys.argv.index("--output-dir") + 1])
original_run = subprocess.run
records = []

def observe(cmd, *args, **kwargs):
    if not isinstance(cmd, list) or "--mode" not in cmd:
        return original_run(cmd, *args, **kwargs)
    start = perf_counter_ns()
    result = original_run(cmd, *args, **kwargs)
    elapsed = (perf_counter_ns() - start) / 1e6
    params = dict(zip(cmd[1::2], cmd[2::2]))
    records.append([params["--mode"], params["--n"], params["--bins"], params["--dist"],
                    params["--seed"], params.get("--threads", "1"), params["--warmup"],
                    params["--reps"], elapsed, result.returncode])
    return result

if out.exists():
    sys.exit(f"Output already exists: {out}")
with patch.object(subprocess, "run", observe):
    status = runpy.run_path(str(runner))["main"]()
if status:
    sys.exit(status)
with (out / "wall.csv").open("x", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow("mode n bins dist seed threads_req warmup reps batch_wall_ms exit".split())
    writer.writerows(records)
