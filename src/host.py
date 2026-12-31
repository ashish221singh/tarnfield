"""Supervise web and queue consumer on one small assessment instance."""

import os
import signal
import subprocess
import sys
import time
from threading import Event


def environments(env):
    if env.get("TARNFIELD_HOSTED") != "1":
        raise RuntimeError("Hosted configuration required")
    web = dict(env)
    web.pop("TARNFIELD_WORKER", None)
    key = web.pop("LYZR_API_KEY", "").strip()
    if env.get("TARNFIELD_COMBINED") != "1":
        if key:
            raise RuntimeError("Studio key requires a worker")
        return web, None
    if not key or env.get("TARNFIELD_RUNS") != "1":
        raise RuntimeError("Configure live runs and worker credentials")
    if not 0 < int(env["WORKSPACE_RUNS"]) <= int(env["DAILY_RUNS"]):
        raise RuntimeError("Invalid execution limits")
    worker = {
        k: web[k]
        for k in (
            "PATH",
            "LANG",
            "PYTHONDONTWRITEBYTECODE",
            "PYTHONUNBUFFERED",
            "TARNFIELD_HOSTED",
            "TARNFIELD_RUNS",
            "TARNFIELD_OFFLINE",
            "TARNFIELD_REHEARSAL",
            "TARNFIELD_PUBLIC",
            "DATABASE_URL",
            "DAILY_RUNS",
            "DAILY_RUNS_OVERRIDE",
            "WORKSPACE_RUNS",
        )
        if k in web
    }
    worker["LYZR_API_KEY"] = key
    return web, worker


def main():
    web, worker = environments(os.environ)
    if worker is None:
        os.execve(sys.executable, [sys.executable, "-m", "src.app"], web)

    stopping = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stopping.set())
    children = []
    try:
        for module, env in (("src.worker", worker), ("src.app", web)):
            children.append(subprocess.Popen([sys.executable, "-m", module], env=env))
        while not stopping.wait(1):
            if any(child.poll() is not None for child in children):
                raise SystemExit("Web or worker exited. Restarting the service.")
    finally:
        deadline = time.monotonic() + 24
        for child in children:
            if child.poll() is None:
                child.terminate()
        for child in children:
            try:
                child.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


if __name__ == "__main__":
    main()
