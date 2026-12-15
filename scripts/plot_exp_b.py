from __future__ import annotations

import argparse
import csv
from pathlib import Path
from typing import Dict, List

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt

if __package__:
    from .plot_checks import validate_b
else:
    from plot_checks import validate_b


PROJECT_ROOT = Path(__file__).resolve().parent.parent

MODE_STYLE = {
    "serial": {"label": "Serial (p=1)", "color": "#4B5563", "marker": "o"},
    "atomic": {"label": "Atomic (OpenMP)", "color": "#DC2626", "marker": "s"},
    "local": {"label": "Local + Merge", "color": "#2563EB", "marker": "^"},
    "padded": {"label": "Local Padded (64B)", "color": "#059669", "marker": "D"},
}


def load_summary(path: Path) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    with path.open("r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append(
                {
                    "seed": int(r["seed"]),
                    "dist": r["dist"],
                    "n": int(r["n"]),
                    "bins": int(r["bins"]),
                    "mode": r["mode"],
                    "threads_req": int(r["threads_req"]),
                    "actual_threads": int(r["actual_threads"]),
                    "reps": int(r["reps"]),
                    "median_ms": float(r["median_ms"]),
                    "iqr_ms": float(r["iqr_ms"]),
                    "min_ms": float(r["min_ms"]),
                    "max_ms": float(r["max_ms"]),
                    "speedup": float(r["speedup"]),
                    "efficiency": float(r["efficiency"]),
                    "throughput_melem_s": float(r["throughput_melem_s"]),
                    "aux_memory_bytes": int(r["aux_memory_bytes"]),
                }
            )
    validate_b(rows, "actual_threads")
    return rows


def distributions(rows):
    return [d for d in ("uniform", "skewed") if any(r["dist"] == d for r in rows)]


def plot_runtime_by_bins(rows: List[Dict[str, object]], out_path: Path) -> None:
    dists = distributions(rows)
    bins_list = sorted({int(r["bins"]) for r in rows})
    modes = [m for m in ["serial", "atomic", "local", "padded"] if any(r["mode"] == m for r in rows)]
    n_val = int(rows[0]["n"])
    p_val = max(int(r["actual_threads"]) for r in rows)
    reps = int(rows[0]["reps"])

    fig, axes = plt.subplots(1, len(dists), figsize=(13 if len(dists) == 2 else 11, 5.4), squeeze=False)
    x = np.arange(len(bins_list))
    width = 0.19

    for ax, dist in zip(axes[0], dists):
        for idx, mode in enumerate(modes):
            meds, err_lo, err_hi = [], [], []
            for b in bins_list:
                r, = (r for r in rows if r["dist"] == dist and r["bins"] == b and r["mode"] == mode)
                m = float(r["median_ms"])
                meds.append(m)
                err_lo.append(max(0.0, m - float(r["min_ms"])))
                err_hi.append(max(0.0, float(r["max_ms"]) - m))

            offset = (idx - (len(modes) - 1) / 2.0) * width
            bars = ax.bar(
                x + offset,
                meds,
                width=width,
                label=MODE_STYLE[mode]["label"],
                color=MODE_STYLE[mode]["color"],
                alpha=0.9,
                yerr=[err_lo, err_hi],
                capsize=3,
                ecolor="#111827",
                error_kw={"elinewidth": 1.0},
            )
            for bar, val in zip(bars, meds):
                ax.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    bar.get_height() + max(meds) * 0.015,
                    f"{val:.0f}",
                    ha="center",
                    va="bottom",
                    fontsize=7.5,
                    rotation=0,
                )

        ax.set_title(f"Phân phối: {dist.capitalize()}", fontsize=11.5, fontweight="bold")
        ax.set_xlabel("Số bin (B)", fontsize=10.5)
        ax.set_ylabel("Thời gian thực thi T_total (ms, median & min–max)", fontsize=10)
        ax.set_xticks(x)
        ax.set_xticklabels([f"B = {b}" for b in bins_list])
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.set_axisbelow(True)
        ax.legend(fontsize=8.5, loc="upper right")

    fig.suptitle(
        f"Thí nghiệm B — Ảnh hưởng số bin đến thời gian thực thi\n"
        f"(N = {n_val:,}, p_actual = {p_val}, reps = {reps}, đồng hồ: T_total thuật toán không gồm sinh dữ liệu)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.91])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_speedup_efficiency(rows: List[Dict[str, object]], out_path: Path) -> None:
    dists = distributions(rows)
    bins_list = sorted({int(r["bins"]) for r in rows})
    par_modes = [m for m in ["atomic", "local", "padded"] if any(r["mode"] == m for r in rows)]
    n_val = int(rows[0]["n"])
    p_val = max(int(r["actual_threads"]) for r in rows)
    reps = int(rows[0]["reps"])

    fig, axes = plt.subplots(2, len(dists), figsize=(12.5 if len(dists) == 2 else 8, 8.2),
                             sharex=True, squeeze=False)
    x = np.arange(len(bins_list))

    for col, dist in enumerate(dists):
        ax_sp = axes[0, col]
        ax_ep = axes[1, col]

        for idx, mode in enumerate(par_modes):
            sps, eps = [], []
            for b in bins_list:
                r, = (r for r in rows if r["dist"] == dist and r["bins"] == b and r["mode"] == mode)
                sps.append(float(r["speedup"]))
                eps.append(float(r["efficiency"]) * 100.0)

            st = MODE_STYLE[mode]
            # Separate markers at a single bin count so close values remain legible.
            px = x
            if len(bins_list) == 1:
                px = x + 0.18 * (idx - (len(par_modes) - 1) / 2)
                ax_sp.set_xlim(-0.5, 0.5)
            ax_sp.plot(px, sps, marker=st["marker"], linewidth=2.2, markersize=7, color=st["color"], label=st["label"])
            ax_ep.plot(px, eps, marker=st["marker"], linewidth=2.2, markersize=7, color=st["color"], label=st["label"])

            for xi, sp_v, ep_v in zip(px, sps, eps):
                ax_sp.annotate(f"{sp_v:.2f}x", (xi, sp_v), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.5, color=st["color"])
                ax_ep.annotate(f"{ep_v:.1f}%", (xi, ep_v), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8.5, color=st["color"])

        ax_sp.axhline(1.0, color="#6B7280", linestyle=":", linewidth=1.2, label="Mốc tuần tự (Sp = 1.0x)")
        ax_sp.set_title(f"Phân phối: {dist.capitalize()}", fontsize=11.5, fontweight="bold")
        ax_sp.set_ylabel("Speedup Sp = median(Ts) / median(Tp)", fontsize=9.8)
        ax_sp.grid(True, linestyle="--", alpha=0.4)
        ax_sp.set_ylim(bottom=0, top=max(4.0, ax_sp.get_ylim()[1] * 1.18))
        ax_sp.legend(fontsize=8.3, loc="best")

        ax_ep.set_xlabel("Số bin (B)", fontsize=10.5)
        ax_ep.set_ylabel("Efficiency Ep = Sp / p (%)", fontsize=9.8)
        ax_ep.set_xticks(x)
        ax_ep.set_xticklabels([f"B = {b}" for b in bins_list])
        ax_ep.grid(True, linestyle="--", alpha=0.4)
        max_ep = max(float(r["efficiency"]) * 100 for r in rows if r["dist"] == dist and r["mode"] != "serial")
        top = max(65.0, ax_ep.get_ylim()[1] * 1.18)
        ax_ep.set_ylim(bottom=0, top=top if max_ep > 100 else min(105.0, top))
        ax_ep.legend(fontsize=8.3, loc="best")

    fig.suptitle(
        f"Thí nghiệm B — Speedup và Efficiency theo số bin (B = {', '.join(map(str, bins_list))})\n"
        f"(N = {n_val:,}, p_actual = {p_val}, reps = {reps}, đồng hồ: T_total thuật toán)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def plot_local_vs_padded(rows: List[Dict[str, object]], out_path: Path) -> None:
    bins_list = sorted({int(r["bins"]) for r in rows})
    n_val = int(rows[0]["n"])
    p_val = max(int(r["actual_threads"]) for r in rows)
    reps = int(rows[0]["reps"])

    dists = distributions(rows)
    fig, axes = plt.subplots(1, len(dists), figsize=(12.5 if len(dists) == 2 else 9, 5.0), squeeze=False)
    x = np.arange(len(bins_list))
    width = 0.28

    for ax, dist in zip(axes[0], dists):
        for idx, mode in enumerate(["local", "padded"]):
            tps = []
            for b in bins_list:
                r, = (r for r in rows if r["dist"] == dist and r["bins"] == b and r["mode"] == mode)
                tps.append(float(r["throughput_melem_s"]))
            offset = (idx - 0.5) * width
            st = MODE_STYLE[mode]
            bars = ax.bar(x + offset, tps, width=width, color=st["color"], alpha=0.9, label=st["label"])
            for bar, val in zip(bars, tps):
                ax.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    bar.get_height() + max(tps) * 0.015,
                    f"{val:.0f}",
                    ha="center",
                    va="bottom",
                    fontsize=8.5,
                )

        ax.set_title(f"Thông lượng (M phần tử/giây) — {dist.capitalize()}", fontsize=11, fontweight="bold")
        ax.set_xlabel("Số bin (B)", fontsize=10)
        ax.set_ylabel("Throughput (triệu phần tử / giây)", fontsize=10)
        ax.set_xticks(x)
        ax.set_xticklabels([f"B = {b}" for b in bins_list])
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.set_axisbelow(True)
        ax.legend(fontsize=9)

    fig.suptitle(
        f"Mở rộng Mục 7 — Đối chiếu Local chuẩn và Local Padded (căn chỉnh cache line 64B)\n"
        f"(N = {n_val:,}, p_actual = {p_val}, reps = {reps}, đồng hồ: T_total thuật toán)",
        fontsize=11.8,
        fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.90])
    fig.savefig(out_path, dpi=300)
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description="Vẽ biểu đồ Nhóm B từ results/exp_b_summary.csv")
    parser.add_argument(
        "--summary",
        default=str(PROJECT_ROOT / "results" / "exp_b_summary.csv"),
        help="Đường dẫn tới exp_b_summary.csv",
    )
    parser.add_argument(
        "--out-dir",
        default=str(PROJECT_ROOT / "results" / "charts"),
        help="Thư mục xuất ảnh biểu đồ PNG",
    )
    args = parser.parse_args()

    summary_path = Path(args.summary)
    try:
        rows = load_summary(summary_path)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    modes = {r["mode"] for r in rows}
    p1 = out_dir / "exp_b_runtime_by_bins.png"
    p2 = out_dir / "exp_b_speedup_efficiency.png"
    p3 = out_dir / "exp_b_local_vs_padded.png"

    plot_runtime_by_bins(rows, p1)
    generated = [p1]
    if modes - {"serial"}:
        plot_speedup_efficiency(rows, p2)
        generated.append(p2)
    if {"local", "padded"} <= modes:
        plot_local_vs_padded(rows, p3)
        generated.append(p3)

    print("Đã lưu biểu đồ vào các tệp sau")
    for path in generated:
        print(f"  - {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
