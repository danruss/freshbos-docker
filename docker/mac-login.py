#!/usr/bin/env python3
"""Optionally start this checkout's dedicated Colima VM at macOS login."""

import argparse
import os
import plistlib
from pathlib import Path

root = Path(__file__).resolve().parents[1]
label = "local.freshbos.colima"
target = Path.home() / "Library" / "LaunchAgents" / (label + ".plist")
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("action", choices=("install", "remove"))
args = parser.parse_args()
command = [str(root / "docker" / "mac-engine.sh")]
if (
    target.exists()
    and plistlib.loads(target.read_bytes()).get("ProgramArguments") != command
):
    raise SystemExit("A different login item uses this name. Leaving it alone.")
if args.action == "remove":
    target.unlink(missing_ok=True)
    print("Automatic VM start disabled for future logins.")
else:
    if not (root / ".freshbos" / "use-colima").is_file():
        raise SystemExit("Run ./docker/mac-engine.sh first.")
    os.umask(0o077)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(
        plistlib.dumps(
            {
                "Label": label,
                "RunAtLoad": True,
                "ProgramArguments": command,
                "EnvironmentVariables": {
                    "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
                },
                "StandardErrorPath": str(root / ".freshbos" / "login.log"),
            }
        )
    )
    print(f"Colima will start at the next login via {target}.")
