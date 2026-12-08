"""Launch with the archived interpreter. Select an idle CPU and exec taskset before numerical imports."""

import os, sys, time, json, platform, subprocess, gc, resource
from pathlib import Path
from datetime import datetime, timezone

A = Path(__file__).resolve().parent
for name in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "BLIS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[name] = "1"


def now():
    return datetime.now(timezone.utc).isoformat()


def snapshot():
    cpu = {}
    for line in Path("/proc/stat").read_text().splitlines():
        name, *nums = line.split()
        if name[3:].isdigit() and name.startswith("cpu"):
            x = list(map(int, nums[:8]))
            cpu[int(name[3:])] = (sum(x), x[3] + x[4])
    return cpu


def choose():
    a = snapshot()
    time.sleep(3)
    b = snapshot()
    avail = os.sched_getaffinity(0)
    idle = {i: (b[i][1] - a[i][1]) / max(1, b[i][0] - a[i][0]) for i in b}

    def siblings(i):
        return [
            int(s)
            for s in Path(f"/sys/devices/system/cpu/cpu{i}/topology/thread_siblings_list")
            .read_text()
            .strip()
            .split(",")
        ]

    cpu = max(avail, key=lambda i: (min(idle[s] for s in siblings(i)), idle[i], i))
    info = dict(
        measured_at=now(),
        cpu=cpu,
        allowed=sorted(avail),
        idle_fraction=idle[cpu],
        sibling_idle={i: idle[i] for i in siblings(cpu)},
        sample_seconds=3,
    )
    (A / "latency_affinity.json").write_text(json.dumps(info, indent=2))
    os.execvp("taskset", ["taskset", "-c", str(cpu), sys.executable, "-B", __file__, "--bound"])


if __name__ == "__main__" and "--bound" not in sys.argv:
    choose()
sys.path.insert(0, str(A.parent))
from common import D, SEEDS, np, pd, closed, cg, core, PS, OLD, NAT, LOCK, warm, load_service
from module1 import world_for, CACHE
from service import V5Service
import service
from model import Track
from threadpoolctl import threadpool_info, threadpool_limits

wall = time.perf_counter_ns
cpu_clock = time.thread_time_ns


def run():
    proc = Path("/proc/self")
    status = dict(line.split(":", 1) for line in (proc / "status").read_text().splitlines())
    hardware = dict(
        pid=os.getpid(),
        status={
            k: status[k].strip() for k in ["Threads", "Cpus_allowed_list", "Mems_allowed_list"]
        },
        lscpu=json.loads(subprocess.check_output(["lscpu", "-J"])),
        os=platform.freedesktop_os_release(),
        cpu_max=Path("/sys/fs/cgroup/cpu.max").read_text().strip(),
        memory_max=Path("/sys/fs/cgroup/memory.max").read_text().strip(),
        executable=str((proc / "exe").resolve()),
    )
    (A / "latency_hardware.json").write_text(json.dumps(hardware, indent=2) + "\n")
    warm()
    tag = load_service().policy.tag
    cases = []
    for seed in list(SEEDS)[:3]:
        for g in LOCK["scenes"]:
            assert (CACHE / f"physical-v1-{seed}-{g}.npz").exists()
            w = world_for(g, seed)
            trace = pd.read_csv(
                D / "module1_closed_loop" / f"{g}-{seed}-849.receipts.csv.gz",
                float_precision="round_trip",
            )
            rows = trace[trace.policy == tag].sort_values("receipt")
            cases.append(
                (
                    seed,
                    g,
                    [
                        (r.uid, w.observe(r.uid, float(closed.SLOTS[r.tick] + closed.COST)), r.hold)
                        for r in rows.itertuples()
                    ],
                )
            )
    times = {}

    def wrap(fn, k):
        def timed(*args, **kwargs):
            t = wall()
            v = fn(*args, **kwargs)
            times[k] = wall() - t
            return v

        return timed

    Track.paid = wrap(Track.paid, "center")
    core.OnlineTrack.update_kf = wrap(core.OnlineTrack.update_kf, "kf")
    core.sign = wrap(core.sign, "head")
    service.deadlines = wrap(service.deadlines, "head")
    gcstat = [0, 0, 0]

    def gc_event(phase, info):
        if phase == "start":
            gcstat[0] = wall()
        else:
            gcstat[1] += wall() - gcstat[0]
            gcstat[2] += 1

    gc.callbacks.append(gc_event)
    runs = []
    parts = []
    for rep in range(1, 5):
        for arm in [PS, OLD, NAT]:

            def make():
                if arm == OLD:
                    return V5Service(849)
                svc = load_service(849)
                if arm == NAT:
                    svc.policy = cg.Policy("old", NAT, 0.05, LOCK["849"]["natural_width_nominal_5"])
                return svc

            gc.enable()
            gc.collect()
            svc = make()
            for uid, o, _ in cases[0][2][:256]:
                svc.buy(uid, o)
            meta = dict(round=rep, arm=arm, start_utc=now(), load_before=os.getloadavg())
            records = []
            if rep == 4:
                gc.disable()
            for seed, g, obs in cases:
                svc = make()
                for j, (u, o, h) in enumerate(obs):
                    times.clear()
                    gc0, n0 = gcstat[1:]
                    ru0 = resource.getrusage(resource.RUSAGE_THREAD)
                    c0 = cpu_clock()
                    t0 = wall()
                    out = svc.buy(u, o)
                    dt = wall() - t0
                    dc = cpu_clock() - c0
                    ru1 = resource.getrusage(resource.RUSAGE_THREAD)
                    if arm == PS:
                        assert out.hold == h
                    records.append(
                        (
                            rep,
                            arm,
                            g,
                            seed,
                            j,
                            u,
                            dt / 1e6,
                            times["center"] / 1e6,
                            times.get("kf", 0) / 1e6,
                            times["head"] / 1e6,
                            (times["head"] + times.get("kf", 0)) / 1e6,
                            dc / 1e6,
                            max(0, dt - dc) / 1e6,
                            (gcstat[1] - gc0) / 1e6,
                            gcstat[2] - n0,
                            ru1.ru_nivcsw - ru0.ru_nivcsw,
                            ru1.ru_nvcsw - ru0.ru_nvcsw,
                            ru1.ru_majflt - ru0.ru_majflt,
                        )
                    )
            gc.enable()
            meta.update(end_utc=now(), load_after=os.getloadavg())
            runs.append(meta)
            parts.append(
                pd.DataFrame(
                    records,
                    columns="round arm scene seed receipt uid total_ms center_ms kf_ms head_ms tube_with_kf_ms cpu_ms offcpu_ms gc_ms gc_events involuntary voluntary major_faults".split(),
                )
            )
            print(rep, arm, len(records), flush=True)
    data = pd.concat(parts)
    assert len(data) == 61128
    data.to_csv(
        A / "latency_events.csv.gz", index=False, compression={"method": "gzip", "mtime": 0}
    )
    rows = []
    for (rep, arm, g), v in pd.concat([data, data.assign(scene="all")]).groupby(
        ["round", "arm", "scene"]
    ):
        for metric in ["total_ms", "center_ms", "kf_ms", "head_ms", "tube_with_kf_ms"]:
            x = v[metric]
            rows.append(
                dict(
                    round=rep,
                    gc="off" if rep == 4 else "on",
                    arm=arm,
                    scene=g,
                    metric=metric,
                    n=len(x),
                    mean=x.mean(),
                    p50=x.median(),
                    p95=x.quantile(0.95),
                    p99=x.quantile(0.99),
                    maximum=x.max(),
                    over20=int((x > 20).sum()),
                )
            )
    pd.DataFrame(rows).to_csv(A / "latency_recheck.csv", index=False)
    info = dict(
        runs=runs,
        affinity=list(os.sched_getaffinity(0)),
        python=sys.version,
        os=platform.platform(),
        threads=threadpool_info(),
        env={
            k: os.environ[k] for k in ["OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"]
        },
        gc_threshold=gc.get_threshold(),
        libraries={"numpy": np.__version__, "pandas": pd.__version__},
    )
    assert len(info["affinity"]) == 1 and all(t["num_threads"] == 1 for t in info["threads"])
    (A / "latency_environment.json").write_text(json.dumps(info, indent=2))


if __name__ == "__main__":
    with threadpool_limits(1):
        run()
