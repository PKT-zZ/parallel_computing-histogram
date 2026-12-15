"""Validate balanced C or measure eight fresh blocks using dot_product.exe."""
import csv
import hashlib
import os
from pathlib import Path
import random
from statistics import median
import subprocess
import sys
import time

saved = Path("results/exp_c")
fields = "block position n mode threads result wall_ms t1 t2 t3 t4 t5".split()


def rows(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def plan():
    jobs = rows(saved/"wall.csv")
    for block in range(201,209):
        sizes = sorted({r["n"] for r in jobs})
        random.Random(block).shuffle(sizes)
        for n in sizes:
            group = [r for r in jobs if r["n"]==n]
            for pos,i in enumerate((0,1,3,2),1):
                yield block,pos,group[(i+block-201)%4]


def sample(block,pos,job,stdout,wall):
    runs = [dict(x.split("=") for x in s.split()) for s in stdout.splitlines() if s.startswith("run=")]
    assert [r["run"] for r in runs]==list("12345")
    for r in runs:
        assert r["seed"]=="42" and r["n"]==job["n"] and r["mode"]==job["mode"]
        assert r["threads"]==job["threads_req"] and r["result"]==runs[0]["result"]
    return [block,pos,r["n"],r["mode"],r["threads"],r["result"],wall,*[x["time_ms"] for x in runs]]


def measure(exe,out):
    out.mkdir(parents=True)
    (out/"exe.sha256").write_text(hashlib.sha256(exe.read_bytes()).hexdigest())
    with (out/"balanced.csv").open("x",newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for block,pos,job in plan():
            args = [exe,*job["command"].split()[1:]]
            start = time.perf_counter_ns()
            stdout = subprocess.check_output(args,text=True,env=dict(os.environ,OMP_DYNAMIC="FALSE"))
            w.writerow(sample(block,pos,job,stdout,(time.perf_counter_ns()-start)/1e6))


def check(folder):
    ref = {r["n"]:r["result_checksum"] for r in rows(saved/"summary.csv") if r["mode"]=="serial"}
    groups = {}
    data = rows(folder/"balanced.csv")
    assert len(data)==96
    for r,(block,pos,job) in zip(data,plan(),strict=True):
        n = job["n"]
        assert [r[k] for k in fields[:6]]==[str(block),str(pos),n,job["mode"],job["threads_req"],ref[n]]
        times = [float(r[k]) for k in fields[-5:]]
        assert min(times)>0 and sum(times)<=float(r["wall_ms"])
        groups.setdefault((n,block),{})[r["mode"]+r["threads"]]=median(times)
    table = []
    for (n,block),v in sorted(groups.items()):
        s,a,b,c = [v[k] for k in ("serial1","omp1","omp2","omp6")]
        table.append([n,block,s,a,b,c,s/b,s/c])
    if folder==saved:
        assert [list(r.values()) for r in rows(saved/"blocks.csv")]==[list(map(str,r)) for r in table]
    else:
        with (folder/"blocks.csv").open("x",newline="") as f:
            csv.writer(f).writerows([list(rows(saved/"blocks.csv")[0]),*table])
    for n in ref:
        group = [r for r in table if r[0]==n]
        print(n,"median S6",round(median(r[-1] for r in group),4),
              "fastest",sum(r[5]==min(r[2:6]) for r in group),"/ 8")


def plot(path):
    import matplotlib.pyplot as plt
    table = rows(saved/"blocks.csv")
    fig, axes = plt.subplots(1,3,figsize=(11,3.8),sharey=True,layout="constrained")
    for ax,n in zip(axes,("1000000","10000000","100000000")):
        data = [r for r in table if r["n"]==n]
        ax.axhline(1,color="#677482",linestyle=":",label="Serial")
        for p,color in [(2,"#b14e18"),(6,"#086866")]:
            ax.plot(range(1,9),[float(r[f"speedup{p}"]) for r in data],
                    "o-",color=color,label=f"{p} luồng",markersize=4)
        ax.set(xticks=range(1,9),xlabel="Vòng",title=f"N = {int(n)//1000000} triệu")
        ax.grid(axis="y",alpha=.18)
        ax.spines[["top","right"]].set_visible(False)
    axes[0].set_ylabel("Speedup so với Serial cùng vòng (×)")
    axes[-1].legend(frameon=False,fontsize=9)
    fig.suptitle("Tích vô hướng · 8 vòng cân bằng · median 5 lượt mỗi cấu hình")
    with path.open("xb") as stream:
        fig.savefig(stream,format="png",dpi=150)


if __name__=="__main__":
    if not __debug__ or len(sys.argv) not in (1,3):
        sys.exit("Usage: python scripts/balanced_c.py [EXE NEW_DIRECTORY | --plot NEW_PNG] (assertions required)")
    check(saved)
    if sys.argv[1:2]==["--plot"]:
        plot(Path(sys.argv[2]))
    elif len(sys.argv)==3:
        measure(*map(Path,sys.argv[1:]))
        check(Path(sys.argv[2]))
