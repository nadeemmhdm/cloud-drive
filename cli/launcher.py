"""Starts the active release. Installed at <app>/launcher.py and used by every service manager."""
import json, os, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parent
state = json.loads((root / "state.json").read_text())
release = root / "releases" / state["current"]
python = release / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
os.environ["CLOUDDRIVE_CONFIG"] = state["config"]
args = [str(python), str(release / "app" / "clouddrive" / "serve.py")]
if os.name == "nt":
    log = open(Path(state["logs"]) / "clouddrive.log", "a")
    sys.exit(subprocess.call(args, stdout=log, stderr=log))
os.execv(args[0], args)
