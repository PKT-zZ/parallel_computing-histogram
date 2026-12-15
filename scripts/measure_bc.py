"""Collect one B or C dataset from a Windows MinGW Release build."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter_ns
from unittest.mock import patch

import run_bench


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=["B", "C"])
    parser.add_argument("build", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Output already exists: " + str(args.out))
    if not (args.build / "compile_commands.json").is_file():
        parser.error("Configure Ninja with -DCMAKE_EXPORT_COMPILE_COMMANDS=ON")
    hist = args.group == "B"
    exe = args.build / ("histogram_bench.exe" if hist else "dot_product.exe")
    sizes = [100000000] if hist else [1000000, 10000000, 100000000]
    if args.pilot:
        sizes = [n // 1000 for n in sizes]
    os.environ["OMP_DYNAMIC"] = "FALSE"
    dll = exe.with_name("libgomp-1.dll")
    if not dll.exists():
        dll = Path(shutil.which(dll.name) or dll)
    sources = [Path("CMakeLists.txt"), Path("scripts/run_bench.py"), Path("scripts/measure_bc.py")]
    sources += [p for folder in ("src","include") for p in Path(folder).rglob("*") if p.is_file()]
    hashes = {p.as_posix(): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
              for p in sorted(sources)}
    head = status = None
    if Path(".git").exists() and shutil.which("git"):
        head = output("git","rev-parse","HEAD")
        status = output("git","status","--porcelain","--untracked-files=all","--",
                        "src","include","scripts/run_bench.py","scripts/measure_bc.py","CMakeLists.txt")
    commands = json.loads((args.build / "compile_commands.json").read_text())
    if "CMAKE_BUILD_TYPE:STRING=Release" not in (args.build / "CMakeCache.txt").read_text():
        parser.error("Expected Release build")
    runner = ["scripts/run_bench.py", "--group", args.group, "--sizes", ",".join(map(str, sizes)),
              "--threads-list", "6" if hist else "1,2,6", "--seed", "42", "--warmup", "1",
              "--reps", "5", "--output-dir", str(args.out), "--if-exists", "error"]
    runner += (["--hist-bin", str(exe), "--bins-list", "16,64,256", "--dists", "uniform,skewed"]
               if hist else ["--dot-bin", str(exe)])
    meta = dict(git_head=head, source_status=status, source_sha256_lf=hashes,
                compile_database_sha256=digest(args.build / "compile_commands.json"), argv=sys.argv, runner=runner,
                runner_sha256=digest(runner[0]), executable=str(exe), sha256=digest(exe),
                runtime_candidate=str(dll) if dll.exists() else None,
                candidate_sha256=digest(dll) if dll.exists() else None, cli_info=output(exe, "--info"),
                build_type="Release", compile_commands=commands, python=sys.version,
                cmake=output("cmake", "--version").splitlines()[0], ninja=output("ninja", "--version"),
                openmp_env={k:v for k,v in os.environ.items() if k.startswith("OMP_")})
    args.out.mkdir(parents=True)
    with (args.out / "provenance.json").open("x", encoding="utf8") as stream:
        json.dump(meta, stream, indent=2)
    run = subprocess.run
    with (args.out / "wall.csv").open("x", newline="", encoding="utf8") as stream:
        writer = csv.writer(stream)
        writer.writerow("mode n bins dist seed threads_req warmup reps batch_wall_ms exit command".split())

        def timed(cmd, *a, **kw):
            if "--mode" not in cmd:
                return run(cmd, *a, **kw)
            params = dict(zip(cmd[1::2], cmd[2::2]))
            start = perf_counter_ns()
            result = run(cmd, *a, **kw)
            elapsed = (perf_counter_ns() - start) / 1e6
            writer.writerow([params["--mode"], params["--n"], params.get("--bins", ""),
                             params.get("--dist", ""), params["--seed"], params.get("--threads", 1),
                             params["--warmup"], params["--reps"], elapsed, result.returncode,
                             subprocess.list2cmdline(cmd)])
            stream.flush()
            return result

        with patch.object(subprocess, "run", timed), patch.object(sys, "argv", runner):
            if run_bench.main():
                raise SystemExit(1)

    if hist:
        with (args.out / "bin-checks.log").open("x", encoding="utf8") as log:
            for bins in (16, 64, 256):
                for dist in ("uniform", "skewed"):
                    cmd = [str(exe), "--mode", "all", "--n", str(sizes[0]), "--bins", str(bins),
                           "--dist", dist, "--threads", "6", "--seed", "42", "--warmup", "0", "--reps", "1"]
                    result = run(cmd, capture_output=True, text=True)
                    print(subprocess.list2cmdline(cmd), result.stdout, result.stderr,
                          f"exit={result.returncode}", sep="\n", file=log)
                    result.check_returncode()


if __name__ == "__main__":
    main()
