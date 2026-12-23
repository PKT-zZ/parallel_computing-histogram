"""Measure MI4364 D/E in fresh processes. Standard library, Python >= 3.10.
Run from repo. Provide an out-of-tree Release --build and --machine JSON (CPU/OS).
A JSONL record is the source of truth. Restart with --resume only for the same build.
"""
import argparse
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import shutil
from statistics import median
import subprocess as sp
import sys
from time import perf_counter_ns

ROOT = Path(__file__).resolve().parents[1]
THREADS = (1, 2, 4, 6, 8, 10, 12, 16)
SEED = 4364   # order only
MODES = {"D": ["atomic", "local"], "E": ["omp"]}
BASE = "round group position n bins dist mode threads_req seed warmup reps".split()
EXTRA = ["bin0", "total", "result"]
NA = "NA"


def now():
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def write_json(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def table(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def plan(exp):
    d = exp == "D"
    rng = random.Random(SEED + int(d))
    labels = [("serial", 1)] + [(m, p) for m in MODES[exp] for p in THREADS]
    k = len(labels)
    groups, checks, runs = [], [], []
    for dist in (["uniform", "skewed"] if d else [NA]):
        for n in (10**6, 10**7, 10**8):
            cfg = dict(group=f"{exp}{len(groups)+1}", n=n, bins=256 if d else NA,
                       dist=dist, seed=42)
            for i, p in enumerate(THREADS, 1):
                checks.append(dict(cfg, round=0, position=i, mode="all" if d else "both",
                                   threads_req=p, warmup=0, reps=1))
            groups.append((cfg, rng.sample(labels, k), rng.sample(range(k), k)))
    for r in range(1, k+1):
        for cfg, order, shift in rng.sample(groups, len(groups)):
            for i in range(k):
                m, q = order[(i + shift[r-1]) % k]
                runs.append(dict(cfg, round=r, position=i+1, mode=m, threads_req=q, warmup=1, reps=5))
    require(len(set((j["group"], j["position"], j["mode"], j["threads_req"]) for j in runs))
            == len(runs) == k*k*len(groups), "Unbalanced schedule")
    return checks, runs


def output(*args):
    return sp.check_output(args, text=True, encoding="utf-8", cwd=ROOT).strip()


def metadata(a, exp, exe):
    git = ["git", "-c", f"safe.directory={ROOT.as_posix()}"]
    files = ["CMakeLists.txt"] + sorted(
        p.relative_to(ROOT).as_posix() for d in ("include", "src", "tests")
        for p in (ROOT / d).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    hashes = {k: digest(ROOT/k) for k in files}
    libs = {k: digest(shutil.which(k)) for k in
            ("libgomp-1.dll", "libstdc++-6.dll", "libgcc_s_seh-1.dll", "libwinpthread-1.dll")
            if shutil.which(k)}
    env = dict(machine=json.loads(a.machine.read_text(encoding="utf-8-sig")),
               platform=platform.platform(), logical=os.cpu_count(), info=output(exe, "--info"),
               python=sys.version, omp={k:v for k,v in os.environ.items()
                                       if k.startswith(("OMP_", "GOMP_"))},
               compiler=output("c++","--version").splitlines()[0],
               cmake=output("cmake","--version").splitlines()[0], ninja=output("ninja","--version"))
    db = exe.parent / "compile_commands.json"
    prov = dict(exp=exp, git_head=output(*git, "rev-parse", "HEAD"),
                git_branch=output(*git, "branch", "--show-current"),
                tracked_source_status=output(*git, "status", "--porcelain", "--", *files),
                algorithm_sources_sha256=hashes,
                executable=exe.name, executable_sha256=digest(exe),
                runtime_candidates_sha256=libs, runner_sha256=digest(__file__),
                compile_commands_sha256=digest(db),
                compile_commands=json.loads(db.read_text(encoding="utf-8")),
                order_seed=SEED+int(exp=="D"), data_seed=42, threads=list(THREADS),
                decision_rule="median of per-process medians, within-mode, 5% + >=2/3 paired rounds; also 2%,10%; ties smallest p",
                measurement="perf_counter_ns around subprocess.run including pipe collection; no parsing in wall_ms")
    require(not prov["tracked_source_status"], "Tracked algorithm or test changes")
    return env, prov


def invoke(exe, job):
    cmd = [str(exe)]
    for key in ("mode", "n", "bins", "dist", "threads_req", "seed", "warmup", "reps"):
        if job[key] != NA:
            cmd.extend(["--threads" if key=="threads_req" else "--"+key, str(job[key])])
    stamp = now()
    t = perf_counter_ns()
    proc = sp.run(cmd, stdout=sp.PIPE, stderr=sp.PIPE)
    wall = (perf_counter_ns()-t)/1e6
    return dict(job=job, argv=cmd, wall_ms=wall, started=stamp, exit_code=proc.returncode,
                stdout=proc.stdout.decode("utf-8", "replace"), stderr=proc.stderr.decode("utf-8","replace"))


def parse(rec, ref):
    j = rec["job"]
    require(rec["exit_code"]==0 and not rec["stderr"].strip(), rec)
    runs, comp = [], []
    for s in rec["stdout"].splitlines():
        if s.startswith("run="):
            runs.append(dict(v.split("=",1) for v in s.split()))
        elif s.startswith("compare "):
            comp.append(dict(v.split("=",1) for v in s.split()[1:]))
    k = {"all":2, "both":1}.get(j["mode"],0)
    require(len(comp)==k and all(c["match"]=="1" for c in comp) and
            len(runs)==j["reps"]*(k+1), rec)
    for row in runs:
        p = 1 if row["mode"]=="serial" else j["threads_req"]
        value = tuple(row.get(key, NA) for key in EXTRA)
        require(int(row["threads"])==int(row.get("threads_req",1))==p and
                float(row["time_ms"])>0 and value==ref.setdefault(j["group"],value) and
                (row.get("total", str(j["n"]))==str(j["n"])), rec)
    return runs


def export(folder, records):
    blocks, wall, raw = [], [], []
    ref = {}
    for r in records:
        job = r["job"]
        obs = parse(r, ref)
        p = int(obs[0]["threads"])
        t = [o["time_ms"] for o in obs]
        for o in obs:
            raw.append(dict(job, threads_actual=p, run=o["run"], time_ms=o["time_ms"],
                            **{k:o.get(k,NA) for k in EXTRA}))
        wall.append(dict(job, threads_actual=p, wall_ms=r["wall_ms"], exit_code=r["exit_code"],
                         command=sp.list2cmdline(r["argv"])))
        blocks.append(dict(job, threads_actual=p, wall_ms=r["wall_ms"], exit_code=r["exit_code"],
                           median_ms=median(map(float,t)), **{f"t{i}":v for i,v in enumerate(t,1)},
                           **{k:obs[0].get(k,NA) for k in EXTRA}))
    table(folder/"raw.csv", BASE+["threads_actual","run","time_ms"]+EXTRA, raw)
    table(folder/"wall.csv", BASE+["threads_actual","wall_ms","exit_code","command"], wall)
    table(folder/"blocks.csv", BASE[:8]+["threads_actual"]+BASE[8:]+
          "wall_ms t1 t2 t3 t4 t5 median_ms bin0 total result exit_code".split(), blocks)

def execute(a, exp):
    jobs, runs = plan(exp)
    folder = a.root/("exp_"+exp.lower())
    exe = a.build.resolve()/("histogram_bench.exe" if exp=="D" else "dot_product.exe")
    print(now(), exp, len(jobs), "checks,", len(runs), "processes,", len(runs)*5, "calls")
    if a.dry_run:
        return
    folder.mkdir(parents=True, exist_ok=a.resume)
    env, prov = metadata(a, exp, exe)
    for name,obj in [("environment",env),("provenance",prov)]:
        f = folder/(name+".json")
        if f.exists():
            require(json.loads(f.read_text(encoding="utf-8"))==obj, "Metadata changed: "+name)
        else:
            write_json(f,obj)
    f = folder/"schedule.csv"
    if not f.exists():
        table(f, BASE, runs)
    with f.open(encoding="utf-8") as src:
        require(list(csv.DictReader(src))==[{k:str(v) for k,v in j.items()} for j in runs],
                "Schedule changed")
    ref = {}

    def series(name, seq, refs):
        path = folder/(name+".jsonl")
        done = []
        if path.exists():
            with path.open(encoding="utf-8") as src:
                for i,s in enumerate(src):
                    r = json.loads(s)
                    require(seq[i]==r["job"], "Record mismatch")
                    parse(r, refs)
                    done.append(r)
        with path.open("a",encoding="utf-8") as log:
            for i in range(len(done),len(seq)):
                j = seq[i]
                r = invoke(exe, j)
                try:
                    parse(r, refs)
                except Exception:
                    with (folder/"failures.jsonl").open("a",encoding="utf-8") as err:
                        print(json.dumps(r), file=err)
                    raise
                print(json.dumps(r, separators=(",",":")), file=log, flush=True)
                done.append(r)
                end = i+1==len(seq) or seq[i+1]["round"]!=j["round"]
                if end or i%16==0:
                    print(now(),exp,name,i+1,"/",len(seq),"round",j["round"],j["group"],
                          "wall so far (s)",round(sum(t["wall_ms"] for t in done)/1000,1),flush=True)
                if name=="runs" and (end or i==0):
                    export(folder, done)
        return done

    small = [dict(j,n=50021) for j in jobs[:len(THREADS)]]
    series("smoke",small,{})
    checks = series("checks",jobs,ref)
    log = "bin-checks.log" if exp=="D" else "result-checks.log"
    with (folder/log).open("w",encoding="utf-8") as fp:
        for r in checks:
            print(sp.list2cmdline(r["argv"]),r["stdout"],"exit="+str(r["exit_code"]),sep="\n",file=fp)
    series("pilot",[j for j in runs if j["round"]==1],ref)
    records = series("runs", runs, ref)
    export(folder, records)
    require(digest(exe)==prov["executable_sha256"], "Executable changed")
    print(now(), exp, "finished",flush=True)


if __name__=="__main__":
    pa = argparse.ArgumentParser(description=__doc__)
    pa.add_argument("--root",type=Path,default=Path("results"))
    pa.add_argument("--group",choices=["D","E","both"],default="both")
    pa.add_argument("--machine", type=Path)
    pa.add_argument("--build",type=Path,default=Path("build"))
    pa.add_argument("--resume",action="store_true")
    pa.add_argument("--dry-run",action="store_true")
    args=pa.parse_args()
    if not args.dry_run and args.machine is None:
        pa.error("Provide --machine JSON with the current hardware and OS")
    os.environ["OMP_DYNAMIC"]="FALSE"
    for label in ("ED" if args.group=="both" else args.group):
        execute(args,label)
