"""Second, disjoint run of Serial + Local/OMP at all levels. No pooling with D/E.
Usage: python scripts/confirm_thread_scaling.py --build ../MI4364_DE/build --run
Without --run, audit an existing confirmation only. Python >= 3.10.
"""
import argparse
from fractions import Fraction as F
import json
import os
from pathlib import Path
import random

import analyze_thread_scaling as stats
import check_thread_scaling as audit
import run_thread_scaling as run


def schedule(exp, mode, seed):
    rng = random.Random(seed)
    cases = audit.inputs(exp)
    names = list(cases)
    labels = [("serial", 1)] + [(mode, p) for p in run.THREADS]
    size = len(labels)
    # Rotate a random labelling over a fixed permutation of positions.
    # Every label occupies every position exactly once across nine rounds.
    orders = {g:(rng.sample(labels, size), rng.sample(range(size), size),
                 rng.sample(range(size), size)) for g in names}
    jobs = []
    for r in range(size):
        for g in rng.sample(names, len(names)):
            n, dist = cases[g]
            modes, offsets, positions = orders[g]
            for i in range(size):
                m, q = modes[(offsets[r] + positions[i]) % size]
                jobs.append(dict(round=r+1, group=g, position=i+1, n=n,
                                 bins=256 if exp=="D" else "NA", dist=dist, mode=m,
                                 threads_req=q, seed=42, warmup=1, reps=5))
    return jobs


def compute(dest, exp, mode, samples):
    table, picks = [], []
    for g, (n,dist) in audit.inputs(exp).items():
        fields = dict(group=g, n=n, bins=256 if exp=="D" else "NA", dist=dist,
                      seed=42, rounds=9)
        configs = [stats.SERIAL] + [(mode, p) for p in run.THREADS]
        rows = {k:dict(fields, mode=k[0], threads_req=k[1], threads_actual=k[1])
                for k in configs}
        choice = dict(fields, mode=mode)
        for i, prefix in enumerate(["","wall_"]):
            t = {k:[F(v[i]) for v in samples[(n, dist) + k]] for k in configs}
            summary, pick = stats.stats_by_scope(t, [mode], prefix)
            for k in rows:
                rows[k].update(summary[k])
            choice.update(pick[mode])
        table.extend(rows.values())
        picks.append(choice)
    return table, picks


def verify_table(path, expected):
    saved = stats.read(path)
    audit.require(len(saved)==len(expected), path)
    for a, b in zip(saved, expected, strict=True):
        audit.check(a, {k:stats.format_value(v) for k,v in b.items()}, path)


def verify(a, exp):
    mode = "local" if exp=="D" else "omp"
    folder = a.root/("exp_"+exp.lower())
    dest = folder/"confirmation"
    prov, env = audit.validate_metadata(folder, exp, a.build)
    seed = 14365 if exp=="D" else 14364
    jobs = schedule(exp,mode,seed)
    cfg = [stats.SERIAL]+[(mode,p) for p in run.THREADS]
    ref = audit.validate_checks(folder, exp, audit.inputs(exp), run.MODES[exp])
    meta = dict(order_seed=seed,mode=mode,rounds=9,source_provenance=run.digest(folder/"provenance.json"),
                source_environment=run.digest(folder/"environment.json"),
                confirm_script=run.digest(__file__), executable_sha256=prov["executable_sha256"],
                runner_sha256=prov["runner_sha256"])
    if a.run:
        exe = a.build.resolve()/prov["executable"]
        audit.require(run.output(exe, "--info")==env["info"],"Changed executable environment")
        audit.require({k:v for k,v in os.environ.items() if k.startswith(("OMP_", "GOMP_"))}==env["omp"],
                      "Changed OpenMP settings")
        if not dest.exists():
            dest.mkdir()
            run.write_json(dest/"provenance.json",meta)
            run.table(dest/"schedule.csv",run.BASE,jobs)
        elif not a.resume:
            raise FileExistsError(dest)
    stored = json.loads((dest/"provenance.json").read_text(encoding="utf-8"))
    audit.require(stored==meta,"Confirmation provenance changed")
    plan = audit.validate_plan(dest, audit.inputs(exp), cfg)
    for j,s in zip(jobs, plan, strict=True):
        audit.check(s,j,"confirmation schedule")
    if a.run:
        path = dest/"runs.jsonl"
        records = list(audit.records(dest,"runs.jsonl")) if path.exists() else []
        for i,r in enumerate(records):
            audit.require(r["job"]==jobs[i],"Invalid resume point")
            audit.validate_cli(r, exp, [r['job']['mode']], ref, "confirmation resume")
        with path.open("a",encoding="utf-8") as f:
            for j in jobs[len(records):]:
                r = run.invoke(exe,j)
                audit.validate_cli(r, exp, [j['mode']], ref, "confirmation")
                print(json.dumps(r,separators=(",",":")),file=f,flush=True)
                records.append(r)
                if j["position"]==9:
                    print(run.now(),j["group"],j["round"],len(records),"/",len(jobs),flush=True)
        run.export(dest,records)
    samples = audit.validate_measurements(dest, exp, plan, ref)
    table,picks = compute(dest,exp,mode,samples)
    for name,expected in [("summary",table),("recommendations",picks)]:
        path = dest/(name+".csv")
        if a.run:
            stats.write(path,expected)
        verify_table(path,expected)
    for rec in picks:
        print(rec["group"],"M:",rec["p_fast"],rec["p_rec"],"W:",rec["wall_p_fast"],rec["wall_p_rec"])
    print(exp,"confirmation PASS",len(jobs),"processes")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path("results"))
    p.add_argument("--build",type=Path)
    p.add_argument("--group",choices=["D","E"])
    p.add_argument("--run",action="store_true")
    p.add_argument("--resume",action="store_true")
    args=p.parse_args()
    if args.run and not args.build:
        p.error("--run requires --build")
    os.environ["OMP_DYNAMIC"]="FALSE"
    for exp in args.group or "DE":
        verify(args,exp)
