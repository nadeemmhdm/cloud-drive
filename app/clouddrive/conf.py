"""Runtime configuration: a JSON file written by the installer."""
import json, os, secrets
from pathlib import Path

CONFIG_PATH = Path(os.environ.get("CLOUDDRIVE_CONFIG", Path(__file__).resolve().parents[2] / "var" / "config.json"))

DEFAULTS = {
    "secret_key": "", "bind": "0.0.0.0", "port": 8080, "hostname": "clouddrive",
    "extra_hosts": [], "data_dir": "", "backup_dir": "", "log_dir": "",
    "reserve_gb": None, "allow_remote": False, "https": False, "trust_proxy": False,
    "backup_interval_hours": 24, "backup_keep": 7, "trash_days": 30,
    "ai_url": "http://127.0.0.1:8081", "setup_code": "",
    "update_repo": "nadeemmhdm/cloud-drive", "update_check": True, "auto_update": True,
    "enforce_update_grace": True,
}


def load() -> dict:
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        cfg.update(json.loads(CONFIG_PATH.read_text()))
    base = CONFIG_PATH.parent
    cfg["data_dir"] = cfg["data_dir"] or str(base / "data")
    cfg["backup_dir"] = cfg["backup_dir"] or str(base / "backups")
    cfg["log_dir"] = cfg["log_dir"] or str(base / "logs")
    if not cfg["secret_key"]:  # development run without an installer
        cfg["secret_key"] = secrets.token_urlsafe(48)
        save(cfg)
    return cfg


def save(cfg: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2))
    mode = 0o600
    if CONFIG_PATH.exists():  # keep owner and permissions chosen by the installer
        st = CONFIG_PATH.stat()
        mode = st.st_mode & 0o777
        if hasattr(os, "chown"):
            try:
                os.chown(tmp, st.st_uid, st.st_gid)
            except OSError:
                pass
    try:
        os.chmod(tmp, mode)
    except OSError:
        pass
    os.replace(tmp, CONFIG_PATH)
