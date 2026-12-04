"""Check that a second IvorySQL session can see the worker's live plan."""

import argparse
import os
import subprocess
import time
import uuid


def verify(psql, port, mode):
    args = [psql, "-X", "-w", "-qAt", "-v", "ON_ERROR_STOP=1", "-h",
            "127.0.0.1", "-p", str(port), "-U", "postgres", "-d", "postgres"]
    tag = "showplans_" + uuid.uuid4().hex
    env = dict(os.environ, PGAPPNAME=tag, PGCONNECT_TIMEOUT="5")

    def query(sql):
        return subprocess.check_output(args + ["-c", sql], text=True,
                                       timeout=10).strip()

    actual_mode = query("SHOW ivorysql.compatible_mode")
    if actual_mode.lower() != mode:
        raise RuntimeError(f"port {port}: expected {mode}, got {actual_mode}")
    worker_sql = "SELECT pg_sleep(0.1) FROM generate_series(1, 60)"
    worker = subprocess.Popen(args + ["-c", worker_sql], env=env,
                              stdout=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and worker.poll() is None:
            found = query(
                "SELECT p.pid, p.plan FROM pg_show_plans_q p "
                "JOIN pg_stat_activity a ON a.pid = p.pid "
                f"WHERE a.application_name = '{tag}' AND a.state = 'active' "
                "AND p.pid <> pg_backend_pid() AND p.level = 0 "
                "AND p.plan LIKE '%Function Scan%generate_series%'")
            if found:
                worker.wait(timeout=15)
                if worker.returncode:
                    raise RuntimeError(f"worker exited with {worker.returncode}")
                print(f"{mode} port {port}: {found}", flush=True)
                return
            time.sleep(0.15)
        raise RuntimeError(f"{mode}: did not observe the worker's plan")
    finally:
        if worker.poll() is None:
            worker.kill()
        worker.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--psql", required=True)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--mode", choices=("pg", "oracle"), required=True)
    options = parser.parse_args()
    verify(options.psql, options.port, options.mode)
