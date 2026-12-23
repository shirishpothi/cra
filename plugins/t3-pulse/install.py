"""Install the user plugin and its local macOS LaunchAgent."""
import os
import plistlib
import secrets
import shlex
import time
import shutil
import subprocess
import sys
from pathlib import Path

os.umask(0o077)
root = Path(__file__).resolve().parent
support = Path.home() / "Library/Application Support"
helper = support / "T3 Pulse"
plugin = support / "Cra/LiveFolderPlugins/local.t3-pulse"
label = "local.t3-pulse"
agent = Path.home() / f"Library/LaunchAgents/{label}.plist"
domain = f"gui/{os.getuid()}"
helper.mkdir(exist_ok=True)
plugin.mkdir(parents=True, exist_ok=True)
agent.parent.mkdir(exist_ok=True)
key = helper / "key"
if not key.exists():
    key.write_text(secrets.token_hex(32))
shutil.copyfile(root / "pulse.py", helper / "pulse.py")
for file in (root / "plugin").iterdir():
    if file.suffix in {".js", ".svg", ".json"}:
        (plugin / file.name).write_text(file.read_text().replace("__KEY__", key.read_text().strip()))
launcher = helper / "T3 Pulse"
launcher.write_text("#!/bin/sh\nexec " + shlex.quote(sys.executable) + ' "$@"\n')
launcher.chmod(0o700)
grouped = support / "Background Helpers/T3 Jobs" / agent.name
if grouped.is_file():
    print("Updated the grouped T3 Pulse helper. Changes take effect at its next restart.")
    sys.exit(0)
agent.write_bytes(plistlib.dumps(dict(Label=label, ProgramArguments=[str(launcher), str(helper / "pulse.py")],
                                     RunAtLoad=True, KeepAlive=True, ProcessType="Background")))
subprocess.run(["launchctl", "bootout", f"{domain}/{label}"], stderr=subprocess.DEVNULL)
time.sleep(1)
subprocess.run(["launchctl", "bootstrap", domain, str(agent)], check=True)
