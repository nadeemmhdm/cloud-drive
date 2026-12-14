"""Starts the active release. Installed at <app>/launcher.py and used by every service manager."""
import json, os, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parent
state = json.loads((root / "state.json").read_text())
release = root / "releases" / state["current"]
python = release / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
os.environ["CLOUDDRIVE_CONFIG"] = state["config"]
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
log_dir = Path(state["logs"])
log_dir.mkdir(parents=True, exist_ok=True)
app_dir = release / "app"
os.chdir(app_dir)
args = [str(python), str(app_dir / "clouddrive" / "serve.py")]
if os.name == "nt":
    kwargs = {"creationflags": 0x08000000} if hasattr(subprocess, "CREATE_NO_WINDOW") else {}
    with open(log_dir / "clouddrive.log", "a", encoding="utf-8", errors="replace") as log:
        sys.exit(subprocess.call(args, stdout=log, stderr=log, cwd=str(app_dir), **kwargs))
os.execv(args[0], args)
