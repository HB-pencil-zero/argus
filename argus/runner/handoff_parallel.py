#!/usr/bin/env python3
import argparse
import os
import sys
import time

from argus import config

# Legacy helper for the v6.2 runner (argus.runner.base_v62): wait for a running r0 round, then relaunch that runner
# with parallel gates. Not used by the v6.3/v6.4 runner (argus.runner.main).
W = str(config.WORKSPACE)


def append_log(log_path, msg):
    line = f"[{time.strftime('%F %T')}] {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "a") as f:
        f.write(line + "\n")


def pid_alive(pid):
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    stat_path = f"/proc/{pid}/stat"
    if os.path.exists(stat_path):
        try:
            st = open(stat_path).read().split()
            if len(st) > 2 and st[2] == "Z":
                return False
        except Exception:
            pass
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", required=True)
    ap.add_argument("--backend", required=True)
    ap.add_argument("--gpu", type=int, required=True)
    ap.add_argument("--r0-pid", type=int, required=True)
    ap.add_argument("--r0-round", required=True)
    ap.add_argument("--task", required=True)
    args = ap.parse_args()

    log_path = os.path.join(W, "argus_auto_runs", args.exp, "argus.log")
    append_log(
        log_path,
        f"[HANDOFF] Waiting for R0 pid={args.r0_pid} ({args.r0_round}) to finish before relaunching {args.exp} with --gate-parallel 3 --no-chain-gates",
    )

    while pid_alive(args.r0_pid):
        time.sleep(5)

    from argus.runner import base_v62 as argus_auto

    nf = argus_auto.wait_blender_settled(args.r0_round, target_frames=360)
    vpath = os.path.join(W, "rounds", args.r0_round, "out", "video.mp4")
    has_video = os.path.exists(vpath)
    append_log(
        log_path,
        f"[HANDOFF] R0 {args.r0_round} settled: frames={nf}, video_exists={has_video}. Exec'ing argus.runner.base_v62 with --gate-parallel 3 --no-chain-gates.",
    )

    cmd = [
        config.PYTHON,
        "-u",
        "-m", "argus.runner.base_v62",
        "--exp", args.exp,
        "--task", args.task,
        "--backend", args.backend,
        "--gpu", str(args.gpu),
        "--gate-parallel", "3",
        "--no-chain-gates",
        "--warm-start",
        "--pareto-polish",
        "--rounds", "2",
        "--r0-min", "55",
        "--gate-min", "40",
        "--improve-min", "55",
    ]
    env = dict(os.environ, PYTHONPATH=str(config.REPO) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    os.execve(cmd[0], cmd, env)


if __name__ == "__main__":
    main()
