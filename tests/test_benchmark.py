"""Integration checks for the CLI, CSV runner and thread-limit accounting."""
import csv
import json
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from statistics import median

root = Path(__file__).resolve().parents[1]
env = dict(os.environ, OMP_DYNAMIC="FALSE", OMP_THREAD_LIMIT="2",
           PYTHONDONTWRITEBYTECODE="1", MPLBACKEND="Agg")
sys.path.insert(0, str(root / "scripts"))
from plot_checks import validate_summary


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class Benchmark(unittest.TestCase):
    def test_existing_output(self):
        with tempfile.TemporaryDirectory() as out:
            marker = Path(out)/"provenance.json"
            marker.write_bytes(b"original")
            run = subprocess.run([sys.executable,"-B","scripts/measure_bc.py","B",out,out],
                                 cwd=root,capture_output=True)
            self.assertNotEqual(run.returncode,0)
            self.assertIn(b"Output already exists",run.stderr)
            self.assertEqual(marker.read_bytes(),b"original")

    def test_runner(self):
        for group, binary in [("B",hist),("C",dot)]:
            with self.subTest(group=group), tempfile.TemporaryDirectory() as out:
                flag = "--hist-bin" if group=="B" else "--dot-bin"
                args = [sys.executable, "-X", "utf8", "scripts/run_bench.py", "--group", group,
                        flag, binary, "--sizes","100003","--threads-list","6","--bins-list","17",
                        "--dists","skewed","--warmup","2","--reps","5","--seed","53",
                        "--output-dir",out,"--if-exists","error"]
                subprocess.run(args, cwd=root, env=env, check=True)
                with (Path(out)/"raw.csv").open() as f:
                    raw = list(csv.DictReader(f))
                with (Path(out)/"summary.csv").open() as f:
                    summary = list(csv.DictReader(f))
                modes = {"serial","atomic","local"} if group=="B" else {"serial","omp"}
                self.assertCountEqual([s["mode"] for s in summary], modes)
                self.assertEqual(len(raw),5*len(modes))
                base = median(float(r["time_ms"]) for r in raw if r["mode"]=="serial")
                self.assertEqual(len({r["result_checksum"] for r in raw}),1)
                for s in summary:
                    runs = [r for r in raw if r["mode"]==s["mode"]]
                    self.assertEqual([int(r["run_idx"]) for r in runs],list(range(1,6)))
                    t = sorted(float(r["time_ms"]) for r in runs)
                    self.assertGreater(t[0],0)
                    self.assertAlmostEqual(float(s["median_ms"]), t[2], places=6)
                    self.assertAlmostEqual(float(s["iqr_ms"]), t[3]-t[1], places=6)
                    p = int(s["threads_actual"])
                    self.assertEqual(s["threads_req"],"1" if s["mode"]=="serial" else "6")
                    self.assertTrue(1 <= p <= int(s["threads_req"]))
                    if int(s["openmp_ver"]) >= 200805:
                        self.assertLessEqual(p,2)
                    self.assertAlmostEqual(float(s["speedup"]),base/t[2],delta=.00005001)
                    self.assertAlmostEqual(float(s["efficiency"]),base/t[2]/p,delta=.00005001)

    def test_missing_reference(self):
        with tempfile.TemporaryDirectory() as out:
            result = subprocess.run([sys.executable,"-X","utf8","scripts/run_exp_b.py","--bin",hist,
                                     "--modes","atomic","--n","5000","--out-dir",out],
                                    cwd=root,env=env,capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn(b"must include serial",result.stderr)


class Regression(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def script(self, *args, error=None):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", *args], cwd=root,
                                env=env, text=True, encoding="utf-8", capture_output=True)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn(error, result.stderr)
            self.assertNotIn("PASS", result.stdout)
        return result.stdout

    def test_invalid_matrix_before_output(self):
        out = self.tmp / "bad"
        for option, value in [("--dists", ","), ("--dists", "uniform,other"),
                              ("--dists", "skewed,skewed"), ("--bins-list", "16,257"),
                              ("--threads-list", "2,2"), ("--sizes", "100,,500")]:
            with self.subTest(option=option, value=value):
                self.script("scripts/run_bench.py", "--group", "B", "--hist-bin", hist,
                            "--output-dir", out, "--sizes", "5000", option, value, error="error:")
                self.assertFalse(out.exists())

    def test_append_preserves_batches_and_rejects_overlap(self):
        out = self.tmp / "append"
        args = ["scripts/run_bench.py", "--group", "B", "--hist-bin", hist,
                "--output-dir", out, "--if-exists", "append", "--threads-list", "2",
                "--dists", "uniform", "--bins-list", "17", "--include-padded"]
        for n in ("100003", "200003", "300003"):
            self.script(*args, "--sizes", n)
        meta = json.loads((out / "environment.json").read_text(encoding="utf-8"))
        self.assertEqual([b["sizes"] for b in meta["batches"]], [[100003], [200003], [300003]])
        rows = read_csv(out / "summary.csv")
        self.assertEqual(len(rows), 12)
        for batch in meta["batches"]:
            group = [r for r in rows if r["config_id"] in batch["config_ids"]]
            self.assertCountEqual([r["mode"] for r in group], ["serial", "atomic", "local", "padded"])
            self.assertEqual(len({r["result_checksum"] for r in group}), 1)
            validate_summary(group)
        with self.assertRaisesRegex(ValueError, "Mixed n"):
            validate_summary(rows)
        before = {f: f.read_bytes() for f in out.rglob("*") if f.is_file()}
        self.script(*args, "--bins-list", "16,17", "--sizes", "100003", error="already exists")
        self.assertEqual(before, {f: f.read_bytes() for f in out.rglob("*") if f.is_file()})

    def capture_a(self):
        out = self.tmp / "pilot"
        self.script("results/exp_a/capture.py", "scripts/run_bench.py", "--group", "A",
                    "--hist-bin", hist, "--sizes", "100003", "--threads-list", "2",
                    "--output-dir", out, "--warmup", "1")
        return out, ["results/exp_a/verify.py", out, hist, "scripts/plot_results.py", "100003", "2"]

    def test_a_verifier_rejects_corruption(self):
        out, verify = self.capture_a()
        self.script("-O", *verify, error="without -O")
        for filename, column, value, error in [
            ("raw.csv", "result_checksum", "bin0=99999;total=100003", "checksum"),
            ("summary.csv", "result_checksum", "bin0=99999;total=100003", "checksum"),
            ("summary.csv", "median_ms", "99999", "median_ms"),
            ("wall.csv", "batch_wall_ms", "inf", "AssertionError"),
        ]:
            with self.subTest(filename=filename, column=column):
                path = out / filename
                saved = path.read_bytes()
                rows = read_csv(path)
                rows[0][column] = value
                write_csv(path, rows)
                self.script(*verify, error=error)
                path.write_bytes(saved)
        # A consistent but incorrect bin0 across raw and summary must still fail the CLI comparison.
        for name in ("raw.csv", "summary.csv"):
            rows = read_csv(out / name)
            for r in rows:
                r["result_checksum"] = "bin0=99999;total=100003"
            write_csv(out / name, rows)
        self.script(*verify, error="CLI checksum")
        self.assertFalse((out / "bin-checks.log").exists())

    @unittest.skipUnless(find_spec("matplotlib"), "requires Matplotlib")
    def test_a_verifier_checks_chart_and_preserves_log(self):
        out, verify = self.capture_a()
        self.assertIn("4 full-vector matches; 4 chart points.", self.script(*verify))
        log = out / "bin-checks.log"
        original = log.read_bytes()
        self.script(*verify, error="Log already exists")
        self.assertEqual(log.read_bytes(), original)

    def capture_b(self):
        out = self.tmp / "batch"
        self.script("scripts/run_bench.py", "--group", "B", "--hist-bin", hist,
                    "--output-dir", out, "--sizes", "100003", "--threads-list", "2",
                    "--bins-list", "16,17", "--dists", "uniform")
        return read_csv(out / "summary.csv")

    def test_missing_and_duplicate_plot_cells(self):
        rows = self.capture_b()
        validate_summary(rows)
        for invalid in [rows[1:], rows + [rows[0]], rows + [dict(rows[0], seed="53")]]:
            with self.assertRaises(ValueError):
                validate_summary(invalid)

    @unittest.skipUnless(find_spec("matplotlib"), "requires Matplotlib")
    def test_render_filtered_and_single_distribution(self):
        summary = self.tmp / "summary.csv"
        out = self.tmp / "figures"
        rows = self.capture_b()
        write_csv(summary, rows + [dict(r, n="200000000") for r in rows])
        common = ["scripts/plot_results.py", "--summary", summary, "--out-dir", out]
        self.script(*common, error="Mixed n")
        self.assertFalse(out.exists())
        self.script(*common, "--n", "200000000")
        self.assertTrue((out / "hist_group_B_bins.png").is_file())
        for dist, modes, count in [("uniform", ["serial", "atomic", "local", "padded"], 3),
                                   ("skewed", ["serial", "padded"], 2)]:
            folder = self.tmp / dist
            self.script("scripts/run_exp_b.py", "--bin", hist, "--n", "100003", "--bins", "17",
                        "--threads", "2", "--dists", dist, "--modes", *modes, "--out-dir", folder)
            self.script("scripts/plot_exp_b.py", "--summary", folder / "exp_b_summary.csv",
                        "--out-dir", folder)
            self.assertEqual(len(list(folder.glob("*.png"))), count)


if __name__ == "__main__":
    hist, dot = sys.argv[1:]
    unittest.main(argv=sys.argv[:1])
