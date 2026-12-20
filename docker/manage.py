#!/usr/bin/env python3
"""Manage the local Freshbos container and its optional private HTTPS listener."""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "freshbos-docker"
BACKUPS = ROOT / "backups"
HOME = ROOT / ".freshbos"
ENV = HOME / "app.env"
STATE = HOME / "state.json"
MAC = HOME / "use-colima"
TS = shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"


def run(*args, capture=False, **kwargs):
    if capture:
        return subprocess.check_output(args, text=True, **kwargs).strip()
    subprocess.run(args, check=True, **kwargs)


def init():
    HOME.mkdir(mode=0o700, exist_ok=True)
    if not ENV.exists():
        if STATE.exists():
            raise SystemExit(
                "Missing .freshbos/app.env. Restore your original settings key first."
            )
        key = run("openssl", "rand", "-base64", "32", capture=True)
        token = run("openssl", "rand", "-hex", "24", capture=True)
        with ENV.open("x") as file:
            file.write(
                f"SETTINGS_ENCRYPTION_KEY={key}\nSETUP_TOKEN={token}\nUPDATE_CHECK=off\n"
            )
        print("Created .freshbos/app.env. Save a private copy with your backups.")
    ENV.chmod(0o600)


def save(state):
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n")
    tmp.replace(STATE)


def engine(start=False):
    if MAC.exists():
        os.environ["DOCKER_CONTEXT"] = "colima-freshbos"
        if start and subprocess.call(
            ["docker", "info"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        ):
            run("./docker/mac-engine.sh")
    context = run(
        "docker",
        "context",
        "inspect",
        "--format",
        "{{.Endpoints.docker.Host}}",
        capture=True,
    )
    if not context.startswith("unix://") or (
        os.getenv("DOCKER_HOST")
        and not os.getenv("DOCKER_CONTEXT")
        and not os.environ["DOCKER_HOST"].startswith("unix://")
    ):
        raise SystemExit("Choose a local Docker context for this host.")


def compose(state, *args, **kwargs):
    env = dict(
        os.environ,
        FRESHBOS_PORT=str(state["port"]),
        FRESHBOS_VOLUME=state["volume"],
        FRESHBOS_URL=state["url"],
        FRESHBOS_ENV_FILE=str(ENV),
        FRESHBOS_COMMIT=revision(),
    )
    run_args = ["docker", "compose", "-p", PROJECT, "-f", "compose.yaml"]
    return run(*run_args, *args, env=env, **kwargs)


def revision():
    if (ROOT / ".git").exists():
        return run("git", "rev-parse", "HEAD", capture=True)
    return "dev"


def check(url, attempts=5, quiet=False):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for attempt in range(attempts):
        try:
            with opener.open(url + "/api/health", timeout=6) as response:
                info = json.load(response)
            if not info.get("ok") or info.get("recovery"):
                raise SystemExit(
                    f"Health check failed at {url}. Inspect ./freshbos logs and /recovery."
                )
            with opener.open(url + "/api/setup/status", timeout=6) as response:
                setup = json.load(response)
            if setup.get("needsSetup") and setup.get("setupCodeKind") != "token":
                raise SystemExit(
                    "First-run protection is missing. Check SETUP_TOKEN in .freshbos/app.env."
                )
            if quiet:
                return
            print(f"Freshbos {info['version']} ({info['commit']}) at {url}")
            if setup.get("needsSetup"):
                print("Run ./freshbos token for the owner setup code.")
            return
        except (OSError, ValueError) as error:
            if attempt == attempts - 1:
                raise SystemExit(
                    f"Could not verify {url}: {error}. Run ./freshbos status and ./freshbos logs."
                )
            time.sleep(2)


def ts_json(*args):
    if not Path(TS).exists():
        raise SystemExit("Install and sign into Tailscale on the Docker host first.")
    return json.loads(run(TS, *args, "--json", capture=True)) or {}


def route_for(port, service, https):
    status = ts_json("status")
    host = (status.get("Self") or {}).get("DNSName", "").rstrip(".")
    if status.get("BackendState") != "Running" or not host:
        raise SystemExit("Connect Tailscale and enable MagicDNS first.")
    if service:
        if not status["Self"].get("Tags"):
            raise SystemExit(
                "Named Services need a tagged host. Use ./freshbos tailnet on a personal device."
            )
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", service):
            raise SystemExit(
                "Use a service name like freshbos, without svc: or a domain."
            )
        host = service + "." + host.split(".", 1)[1]
    return {
        "host": host,
        "https": https,
        "service": service,
        "target": f"http://127.0.0.1:{port}",
    }


def installed(route):
    """Only accept an exact match. Never reset Serve or share a Funnel listener."""
    config = ts_json("serve", "status")
    if route["service"]:
        config = (config.get("Services") or {}).get("svc:" + route["service"], {})
    port = str(route["https"])
    address = route["host"] + ":" + port
    web = config.get("Web") or {}
    tcp = (config.get("TCP") or {}).get(port)
    endpoints = [key for key in web if key.endswith(":" + port)]
    if any(
        v and k.endswith(":" + port)
        for k, v in (config.get("AllowFunnel") or {}).items()
    ):
        raise SystemExit(
            f"Funnel is enabled on {port}. Choose a different --https-port."
        )
    if not tcp and not endpoints:
        return False
    if (
        tcp == {"HTTPS": True}
        and endpoints == [address]
        and web[address].get("Handlers") == {"/": {"Proxy": route["target"]}}
    ):
        return True
    raise SystemExit(
        f"Tailscale port {port} has another handler. Leaving it unchanged."
    )


def serve(route, enable):
    args = ["--https=" + str(route["https"])]
    if route["service"]:
        args.append("--service=svc:" + route["service"])
    if enable:
        if not route["service"]:
            args.append("--bg")
        run(TS, "serve", *args, route["target"])
    else:
        run(TS, "serve", *args, "off")


def unshare(state):
    route = state.get("route")
    if route and installed(route):
        serve(route, False)
    state.pop("route", None)
    state["url"] = f"http://localhost:{state['port']}"
    save(state)


def start(state, build=True):
    compose(
        state,
        "up",
        "-d",
        "--wait",
        "--wait-timeout",
        "120",
        "--build" if build else "--no-build",
    )
    route = state.get("route")
    check(f"http://localhost:{state['port']}", quiet=bool(route))
    if route:
        if not installed(route):
            serve(route, True)
        if not installed(route):
            raise SystemExit("Check tailscale serve status and host approval.")
        check(state["url"], attempts=12)


def backup(state):
    folder = BACKUPS
    folder.mkdir(mode=0o700, exist_ok=True)
    output = folder / (
        time.strftime("freshbos-%Y%m%d-%H%M%S-", time.gmtime())
        + secrets.token_hex(3)
        + ".tar.gz"
    )
    running = compose(state, "ps", "-q", "--status", "running", capture=True)
    if running:
        compose(state, "stop")
    try:
        tmp = output.with_suffix(".partial")
        with tmp.open("xb") as file:
            compose(
                state,
                "run",
                "--no-deps",
                "--rm",
                "-T",
                "freshbos",
                "tar",
                "-czf",
                "-",
                "-C",
                "/data",
                ".",
                stdout=file,
            )
        validate(tmp)
        tmp.replace(output)
        print(f"Saved {output}. Keep .freshbos/app.env separately with it.")
    finally:
        if running:
            compose(state, "start")
            check(f"http://localhost:{state['port']}", quiet=True)


def validate(archive):
    with tarfile.open(archive, "r:gz") as tar:
        objects = False
        for item in tar:
            path = Path(item.name)
            if (
                path.is_absolute()
                or ".." in path.parts
                or not (item.isfile() or item.isdir())
            ):
                raise SystemExit("Unsafe archive member.")
            if path.parts[:1] == ("do",) and path.suffix == ".sqlite":
                objects = True
        if not objects:
            raise SystemExit("Missing Freshbos databases in archive.")


def restore(state, archive):
    validate(archive)
    # Extract offline to a fresh volume. Keep the old volume for rollback.
    new = {**state, "volume": PROJECT + "_restore_" + secrets.token_hex(6)}
    compose(new, "build")
    with archive.open("rb") as file:
        compose(
            new,
            "run",
            "--no-deps",
            "--rm",
            "-T",
            "freshbos",
            "tar",
            "-xzf",
            "-",
            "--no-same-owner",
            "-C",
            "/data",
            stdin=file,
        )
    print("Retaining previous volume", state["volume"])
    compose(state, "down")
    save(new)
    start(new, build=False)


def main():
    parser = argparse.ArgumentParser(prog="./freshbos", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in (
        "init",
        "up",
        "down",
        "local",
        "logs",
        "status",
        "token",
        "backup",
        "update",
        "test",
    ):
        commands.add_parser(name)
    restore_cmd = commands.add_parser("restore")
    restore_cmd.add_argument("archive", type=Path)
    tail = commands.add_parser("tailnet")
    tail.add_argument("--https-port", type=int, default=443)
    tail.add_argument("--service", help="Optional preconfigured Tailscale Service name")
    args = parser.parse_args()
    if args.command == "restore":
        args.archive = args.archive.resolve()
    os.chdir(ROOT)
    os.umask(0o077)
    cmd = args.command
    if cmd == "test":
        run(sys.executable, "docker/test_manage.py")
        engine(start=True)
        run(sys.executable, "docker/check.py")
        return
    if cmd in ("init", "up", "local", "tailnet"):
        init()
    if not ENV.exists():
        raise SystemExit(
            "Missing .freshbos/app.env. Restore it from backup or run ./freshbos init for a new install."
        )
    if cmd == "token":
        tokens = [
            line.split("=", 1)[1]
            for line in ENV.read_text().splitlines()
            if line.startswith("SETUP_TOKEN=")
        ]
        if len(tokens) != 1 or not tokens[0]:
            raise SystemExit("Expected one SETUP_TOKEN in .freshbos/app.env.")
        print(tokens[0])
        return
    if not STATE.exists():
        port = int(os.getenv("FRESHBOS_PORT", "8787"))
        if not 1 <= port <= 65535:
            raise SystemExit("Invalid FRESHBOS_PORT.")
        save(
            {
                "port": port,
                "volume": PROJECT + "_data",
                "url": f"http://localhost:{port}",
            }
        )
    if cmd == "init":
        return
    state = json.loads(STATE.read_text())
    engine(start=cmd in ("up", "local", "tailnet", "update", "restore"))
    if cmd == "tailnet":
        if not 1 <= args.https_port <= 65535:
            raise SystemExit("Invalid --https-port.")
        route = route_for(state["port"], args.service, args.https_port)
        if route != state.get("route"):
            if installed(route):
                raise SystemExit(
                    "This route is already configured outside this checkout."
                )
            if state.get("route"):
                raise SystemExit(
                    "Run ./freshbos local before changing tailnet listeners."
                )
        suffix = "" if args.https_port == 443 else f":{args.https_port}"
        state.update(route=route, url="https://" + route["host"] + suffix)
        save(state)
        start(state)
    elif cmd == "local":
        unshare(state)
        start(state)
    elif cmd == "up":
        start(state)
    elif cmd == "down":
        unshare(state)
        compose(state, "down")
    elif cmd == "status":
        compose(state, "ps")
        print("Data volume", state["volume"])
        if state.get("route") and not installed(state["route"]):
            raise SystemExit("Serve is inactive. Run ./freshbos up.")
        check(state["url"], attempts=1)
    elif cmd == "logs":
        compose(state, "logs", "--tail=100", "freshbos")
    elif cmd == "backup":
        backup(state)
    elif cmd == "restore":
        restore(state, args.archive)
    elif cmd == "update":
        if run("git", "status", "--porcelain", capture=True):
            raise SystemExit("Commit or stash local changes before updating.")
        backup(state)
        run("git", "pull", "--ff-only", "origin", "main")
        os.execv("./freshbos", ["./freshbos", "up"])


if __name__ == "__main__":
    try:
        main()
    except (
        subprocess.CalledProcessError,
        OSError,
        ValueError,
        tarfile.TarError,
    ) as error:
        sys.exit(str(error))
