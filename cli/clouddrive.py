#!/usr/bin/env python3
"""clouddrive - install and manage a CLOUD DRIVE server. Standard library only."""
import argparse, ctypes, hashlib, json, os, platform, secrets, shutil, signal, socket, subprocess, sys, tarfile, tempfile, time
import urllib.request
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
WINDOWS, MAC, LINUX = os.name == "nt", sys.platform == "darwin", sys.platform.startswith("linux")
SERVICE, USER, LABEL = "clouddrive", "clouddrive", "in.qezvo.clouddrive"
GB = 1024 ** 3


class Fail(Exception):
    pass


def paths():
    root = os.environ.get("CLOUDDRIVE_ROOT")
    if root:  # portable mode: everything under one folder, no system services
        r = Path(root).resolve()
        p = {k: r / k for k in ("app", "config", "data", "backups", "logs")}
    elif WINDOWS:
        r = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "CloudDrive"
        p = {k: r / k for k in ("app", "config", "data", "backups", "logs")}
    elif MAC:
        p = {"app": Path("/usr/local/clouddrive"), "config": Path("/usr/local/etc/clouddrive"),
             "data": Path("/usr/local/var/clouddrive/data"), "backups": Path("/usr/local/var/clouddrive/backups"),
             "logs": Path("/usr/local/var/clouddrive/logs")}
    else:
        p = {"app": Path("/opt/clouddrive"), "config": Path("/etc/clouddrive"), "data": Path("/var/lib/clouddrive"),
             "backups": Path("/var/backups/clouddrive"), "logs": Path("/var/log/clouddrive")}
    p["portable"] = bool(root)
    cfg = read_json(p["config"] / "config.json")
    for key, name in (("data_dir", "data"), ("backup_dir", "backups")):
        if cfg.get(key):
            p[name] = Path(cfg[key])
    return p


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path, data, mode=0o644):
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.chmod(tmp, mode)
    if path.exists() and hasattr(os, "chown"):
        st = path.stat()
        os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, path)


def sh(*cmd, check=True, quiet=False, **kw):
    r = subprocess.run([str(c) for c in cmd], text=True, capture_output=quiet, **kw)
    if check and r.returncode:
        raise Fail(f"command failed ({r.returncode}): {' '.join(map(str, cmd))}\n{(r.stderr or '') if quiet else ''}")
    return r


def is_admin():
    return bool(ctypes.windll.shell32.IsUserAnAdmin()) if WINDOWS else os.geteuid() == 0


def need_admin(p):
    if not p["portable"] and not is_admin():
        raise Fail("This command needs administrator rights. Use sudo, or an elevated PowerShell on Windows.")


def confirm(question, assume_yes=False):
    if assume_yes:
        return True
    try:
        stream = sys.stdin if sys.stdin.isatty() else open("CON" if WINDOWS else "/dev/tty")
    except OSError:
        raise Fail("No terminal to ask for confirmation. Re-run with --yes.")
    print(question + " [y/N] ", end="", flush=True)
    return stream.readline().strip().lower() in ("y", "yes")


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def arch():
    m = platform.machine().lower()
    return {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "arm64", "aarch64": "arm64"}.get(m, m)


def ram_bytes():
    try:
        if WINDOWS:
            class M(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in
                            ("total", "avail", "a", "b", "c", "d", "e")]
            m = M()
            m.len = ctypes.sizeof(M)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.total
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (OSError, ValueError, AttributeError):
        return None


def nearest(path):
    while not path.exists():
        path = path.parent
    return path


def fs_type(path):
    best = ("", "unknown")
    try:
        for line in Path("/proc/mounts").read_text().splitlines():
            _, mount, kind = line.split()[:3]
            if str(path).startswith(mount) and len(mount) > len(best[0]):
                best = (mount, kind)
    except OSError:
        pass
    return best[1]


def compatibility(p):
    release = {}
    if LINUX:
        for line in Path("/etc/os-release").read_text().splitlines() if Path("/etc/os-release").exists() else []:
            k, _, v = line.partition("=")
            release[k] = v.strip('"')
    disk = shutil.disk_usage(nearest(p["data"]))
    nets = os.listdir("/sys/class/net") if LINUX and os.path.isdir("/sys/class/net") else [n for _, n in socket.if_nameindex()]
    ram = ram_bytes()
    state = read_json(p["app"] / "state.json")
    info = {
        "Operating system": release.get("PRETTY_NAME") or f"{platform.system()} {platform.release()}",
        "Architecture": arch(), "CPU": f"{platform.processor() or platform.machine()} ({os.cpu_count()} cores)",
        "RAM": f"{ram / GB:.1f} GB" if ram else "unknown",
        "Disk (storage location)": f"{disk.total / GB:.1f} GB total, {disk.free / GB:.1f} GB free",
        "Filesystem": fs_type(nearest(p["data"])), "Network interfaces": ", ".join(n for n in nets if n != "lo"),
        "Wi-Fi present": ("yes" if any(n.startswith("wl") for n in nets) else "no") if LINUX else "not detected on this OS",
        "LAN address": lan_ip(), "Administrator": "yes" if is_admin() else "no", "Python": platform.python_version(),
        "Existing installation": state.get("version", "none"),
        "Existing database": "yes" if (p["data"] / "clouddrive.sqlite3").exists() else "no",
    }
    problems = []
    if sys.version_info < (3, 10):
        problems.append("Python 3.10 or newer is required.")
    if arch() not in ("x86_64", "arm64"):
        problems.append(f"Unsupported CPU architecture: {arch()} (need x86_64 or arm64).")
    if not (LINUX or MAC or WINDOWS):
        problems.append(f"Unsupported operating system: {platform.system()}.")
    if LINUX and not p["portable"] and not Path("/run/systemd/system").is_dir():
        problems.append("systemd is not running (containers and non-systemd distributions are not supported).")
    if disk.free < GB:
        problems.append("At least 1 GB of free disk space is required.")
    if ram and ram < 0.5 * GB:
        problems.append("At least 512 MB of RAM is required.")
    return info, problems


# ---------- service management ----------
def health(port, timeout=40):
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/health", timeout=3) as r:
                return json.load(r)
        except (OSError, ValueError):
            time.sleep(1)
    return None


def port_free(port):
    with socket.socket() as s:
        try:
            if not WINDOWS:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", port))
            return True
        except OSError:
            return False


def svc(p, action):
    if p["portable"]:
        pidfile = p["app"] / "server.pid"
        pid = int(pidfile.read_text()) if pidfile.exists() else None
        if action in ("stop", "restart") and pid:
            try:
                os.kill(pid, signal.SIGTERM)
                for _ in range(50):
                    if not WINDOWS and _child(pid):
                        time.sleep(0.1)
                        continue
                    if not alive(pid):
                        break
                    time.sleep(0.1)
            except (OSError, ChildProcessError):
                pass
            pidfile.unlink(missing_ok=True)
            pid = None
        if action in ("start", "restart"):
            if pid and alive(pid):
                return
            log = open(p["logs"] / "clouddrive.log", "a")
            proc = subprocess.Popen([sys.executable, str(p["app"] / "launcher.py")], stdout=log, stderr=log,
                                    start_new_session=not WINDOWS)
            pidfile.write_text(str(proc.pid))
        if action == "status":
            print("running" if pid and alive(pid) else "stopped")
        return
    if LINUX:
        if action == "status":
            sh("systemctl", "status", SERVICE, "--no-pager", check=False)
        else:
            sh("systemctl", action, SERVICE)
    elif MAC:
        plist = f"/Library/LaunchDaemons/{LABEL}.plist"
        if action == "status":
            sh("launchctl", "print", f"system/{LABEL}", check=False)
            return
        if action in ("stop", "restart"):
            sh("launchctl", "bootout", f"system/{LABEL}", check=False, quiet=True)
            time.sleep(1)
        if action in ("start", "restart"):
            sh("launchctl", "bootstrap", "system", plist, check=False, quiet=True)
            sh("launchctl", "kickstart", f"system/{LABEL}")
    else:
        if action == "status":
            sh("schtasks", "/Query", "/TN", SERVICE, "/V", "/FO", "LIST", check=False)
            return
        if action in ("stop", "restart"):
            sh("schtasks", "/End", "/TN", SERVICE, check=False, quiet=True)
            # Also terminate any orphaned child serve.py / launcher.py holding the port
            app_marker = str(p["app"]).replace("'", "''")
            kill_ps = (
                "Get-CimInstance Win32_Process | "
                f"Where-Object {{ $_.CommandLine -like '*{app_marker}*' -and $_.CommandLine -match 'launcher\\.py|serve\\.py' }} | "
                "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
            )
            sh("powershell", "-NoProfile", "-Command", kill_ps, check=False, quiet=True)
            time.sleep(2)
        if action in ("start", "restart"):
            sh("schtasks", "/Run", "/TN", SERVICE, quiet=True)


def _child(pid):
    try:
        os.waitpid(pid, os.WNOHANG)
        return True
    except ChildProcessError:
        return False


def alive(pid):
    if not pid or pid <= 0:
        return False
    if WINDOWS:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return code.value == 259  # STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def mac_user(p):
    return read_json(p["app"] / "state.json").get("user") or os.environ.get("SUDO_USER") or "nobody"


def install_service(p):
    if p["portable"]:
        return
    py = sys.executable
    launcher = p["app"] / "launcher.py"
    if LINUX:
        cfg = read_json(p["config"] / "config.json")
        home = "read-only" if str(p["data"]).startswith(("/home", "/root")) else "yes"
        unit = f"""[Unit]
Description=CLOUD DRIVE LAN file server
After=network-online.target local-fs.target
Wants=network-online.target
RequiresMountsFor={p['data']}

[Service]
User={USER}
Group={USER}
ExecStart={py} {launcher}
Restart=on-failure
RestartSec=5
TimeoutStopSec=30
UMask=0077
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome={home}
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
LockPersonality=yes
ReadWritePaths={p['data']} {p['backups']} {p['logs']}
AmbientCapabilities={'CAP_NET_BIND_SERVICE' if int(cfg.get('port', 8080)) < 1024 else ''}
MemoryHigh=60%
TasksMax=256

[Install]
WantedBy=multi-user.target
"""
        Path(f"/etc/systemd/system/{SERVICE}.service").write_text(unit)
        cli = f"{py} {p['app']}/cli-current.py"
        Path(f"/etc/systemd/system/{SERVICE}-update.service").write_text(
            f"[Unit]\nDescription=CLOUD DRIVE automatic update\n[Service]\nType=oneshot\nExecStart={cli} update --auto\n")
        Path(f"/etc/systemd/system/{SERVICE}-update.timer").write_text(
            "[Unit]\nDescription=Daily CLOUD DRIVE update check\n[Timer]\nOnCalendar=daily\nRandomizedDelaySec=2h\n"
            "Persistent=true\n[Install]\nWantedBy=timers.target\n")
        sh("systemctl", "daemon-reload")
        sh("systemctl", "enable", SERVICE, f"{SERVICE}-update.timer")
        sh("systemctl", "start", f"{SERVICE}-update.timer", check=False)
    elif MAC:
        import plistlib
        plist_path = Path(f"/Library/LaunchDaemons/{LABEL}.plist")
        with open(plist_path, "wb") as f:
            plistlib.dump({"Label": LABEL, "ProgramArguments": [py, str(launcher)], "UserName": mac_user(p),
                           "WorkingDirectory": str(p["app"]),
                           "RunAtLoad": True, "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": 5,
                           "StandardOutPath": str(p["logs"] / "clouddrive.log"),
                           "StandardErrorPath": str(p["logs"] / "clouddrive.log")}, f)
        os.chmod(plist_path, 0o644)
        sh("chown", "root:wheel", plist_path, check=False)
        sh("launchctl", "enable", f"system/{LABEL}", check=False)
        sh("launchctl", "bootstrap", "system", str(plist_path), check=False)
    else:  # Windows: auto-start at boot AND on logon (handles Fast Startup / Hibernate reliably)
        work = str(p["app"]).replace("'", "''")
        exe = str(py).replace("'", "''")
        arg = f'"{launcher}"'.replace("'", "''")
        ps = (
            f"$a=New-ScheduledTaskAction -Execute '{exe}' -Argument '{arg}' -WorkingDirectory '{work}';"
            "$t1=New-ScheduledTaskTrigger -AtStartup;"
            "$t2=New-ScheduledTaskTrigger -AtLogOn;"
            "$u=New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\\LOCAL SERVICE' -LogonType ServiceAccount -RunLevel Highest;"
            "$s=New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) "
            "-ExecutionTimeLimit 0 -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries "
            "-DontStopIfGoingOnBatteries;"
            f"Register-ScheduledTask -TaskName '{SERVICE}' -Action $a -Trigger @($t1,$t2) -Principal $u -Settings $s -Force | Out-Null;"
            f"Enable-ScheduledTask -TaskName '{SERVICE}' | Out-Null"
        )
        r = sh("powershell", "-NoProfile", "-Command", ps, check=False)
        if r.returncode:
            # Fallback to classic SYSTEM scheduled task if LOCAL SERVICE principal fails on restricted Windows editions
            fb = (
                f"$a=New-ScheduledTaskAction -Execute '{exe}' -Argument '{arg}' -WorkingDirectory '{work}';"
                "$t1=New-ScheduledTaskTrigger -AtStartup;"
                "$t2=New-ScheduledTaskTrigger -AtLogOn;"
                "$u=New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest;"
                "$s=New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) "
                "-ExecutionTimeLimit 0 -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries "
                "-DontStopIfGoingOnBatteries;"
                f"Register-ScheduledTask -TaskName '{SERVICE}' -Action $a -Trigger @($t1,$t2) -Principal $u -Settings $s -Force | Out-Null;"
                f"Enable-ScheduledTask -TaskName '{SERVICE}' | Out-Null"
            )
            sh("powershell", "-NoProfile", "-Command", fb)
        # Also create an all-users Startup VBS launcher so portable/fast-startup boots always start silently
        startup_dir = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs\StartUp"
        if startup_dir.exists():
            vbs = (
                'Set sh = CreateObject("WScript.Shell")\n'
                f'sh.CurrentDirectory = "{p["app"]}"\n'
                f'sh.Run """{py}"" ""{launcher}""", 0, False\n'
            )
            try:
                (startup_dir / "clouddrive-autostart.vbs").write_text(vbs, encoding="utf-8")
            except OSError:
                pass


def own(p):
    """Service account may write data, backups and logs, and only read config."""
    if p["portable"]:
        return
    if WINDOWS:
        sh("icacls", p["config"].parent, "/inheritance:r", "/grant:r", "SYSTEM:(OI)(CI)F", "Administrators:(OI)(CI)F",
           "*S-1-5-19:(OI)(CI)RX", quiet=True)
        for d in (p["data"], p["backups"], p["logs"]):
            sh("icacls", d, "/grant", "*S-1-5-19:(OI)(CI)M", quiet=True)
        return
    user = mac_user(p) if MAC else USER
    for d in (p["data"], p["backups"], p["logs"]):
        sh("chown", "-R", user, d)
        os.chmod(d, 0o700)
    group = sh("id", "-gn", user, quiet=True).stdout.strip()
    sh("chown", "-R", f"root:{group}", p["config"])
    os.chmod(p["config"], 0o750)
    os.chmod(p["config"] / "config.json", 0o640)


def manage(p, release, *args, quiet=False, check=True):
    """Run a Django management command as the service account."""
    python = release / "venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    cmd = [str(python), str(release / "app" / "manage.py"), *args]
    env = dict(os.environ, CLOUDDRIVE_CONFIG=str(p["config"] / "config.json"), PYTHONDONTWRITEBYTECODE="1")
    if not p["portable"] and not WINDOWS and is_admin():
        switch = ["sudo", "-u", mac_user(p)] if MAC else ["runuser", "-u", USER, "--"]
        cmd = [*switch, "env",
               f"CLOUDDRIVE_CONFIG={env['CLOUDDRIVE_CONFIG']}", "PYTHONDONTWRITEBYTECODE=1", *cmd]
    return sh(*cmd, env=env, quiet=quiet, check=check)


def current_release(p):
    state = read_json(p["app"] / "state.json")
    if not state.get("current"):
        raise Fail("CLOUD DRIVE is not installed. Run: clouddrive install")
    return p["app"] / "releases" / state["current"]


# ---------- install ----------
def build_release(p, source, wheelhouse=None):
    version = (source / "VERSION").read_text().strip()
    name = f"{version}-{time.strftime('%Y%m%d%H%M%S')}"
    dest = p["app"] / "releases" / name
    try:
        ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "var", "venv", "wheelhouse", ".git")
        for item in ("app", "cli", "release", "deploy"):
            if (source / item).is_dir():
                shutil.copytree(source / item, dest / item, ignore=ignore)
        for item in ("VERSION", "requirements.txt"):
            shutil.copy(source / item, dest / item)
        print("Creating isolated Python environment...")
        sh(sys.executable, "-m", "venv", dest / "venv")
        python = dest / "venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
        pip = [python, "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", dest / "requirements.txt"]
        if wheelhouse:
            pip += ["--no-index", "--find-links", wheelhouse]
        sh(*pip)
        frozen = sh(python, "-m", "pip", "freeze", quiet=True).stdout
        (dest / "installed-versions.txt").write_text(frozen)
        if not WINDOWS:
            sh("chmod", "-R", "a+rX,go-w", dest)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    return name, version


def set_current(p, name, version, previous):
    state = read_json(p["app"] / "state.json")
    state.update(current=name, version=version, previous=previous, config=str(p["config"] / "config.json"),
                 logs=str(p["logs"]))
    write_json(p["app"] / "state.json", state)
    rel = p["app"] / "releases" / name
    shutil.copy(rel / "cli" / "launcher.py", p["app"] / "launcher.py")
    shutil.copy(rel / "cli" / "clouddrive.py", p["app"] / "cli-current.py")


def write_wrapper(p):
    if p["portable"]:
        return
    if WINDOWS:
        (p["app"] / "clouddrive.cmd").write_text(f'@echo off\r\n"{sys.executable}" "{p["app"]}\\cli-current.py" %*\r\n')
        sh("powershell", "-NoProfile", "-Command",
           f"$m=[Environment]::GetEnvironmentVariable('Path','Machine'); if($m -notlike '*{p['app']}*'){{"
           f"[Environment]::SetEnvironmentVariable('Path',$m+';{p['app']}','Machine')}}", quiet=True)
    else:
        w = Path("/usr/local/bin/clouddrive")
        w.parent.mkdir(parents=True, exist_ok=True)
        w.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{p["app"]}/cli-current.py" "$@"\n')
        os.chmod(w, 0o755)


def firewall(p, port, remove=False):
    if p["portable"]:
        return
    ip = lan_ip()
    subnet = ip.rsplit(".", 1)[0] + ".0/24"
    if WINDOWS:
        sh("powershell", "-NoProfile", "-Command", "Remove-NetFirewallRule -DisplayName 'CLOUD DRIVE' -ErrorAction SilentlyContinue", check=False)
        if not remove:
            sh("powershell", "-NoProfile", "-Command", "New-NetFirewallRule -DisplayName 'CLOUD DRIVE' -Direction Inbound "
               f"-Protocol TCP -LocalPort {port} -RemoteAddress LocalSubnet -Action Allow", quiet=True)
    elif shutil.which("ufw") and "Status: active" in sh("ufw", "status", quiet=True, check=False).stdout:
        rule = ["allow", "from", subnet, "to", "any", "port", str(port), "proto", "tcp"]
        sh("ufw", *(["delete"] if remove else []), *rule, check=False)
    elif shutil.which("firewall-cmd") and sh("firewall-cmd", "--state", quiet=True, check=False).returncode == 0:
        flag = "--remove-port" if remove else "--add-port"
        sh("firewall-cmd", "--permanent", f"{flag}={port}/tcp", check=False)
        sh("firewall-cmd", "--reload", check=False)


def claim(path):
    """Refuse to take over a folder that already has unrelated content."""
    marker = path / ".clouddrive"
    if path.exists() and not marker.exists() and any(path.iterdir()):
        raise Fail(f"{path} is not empty and was not created by CLOUD DRIVE. Choose an empty folder.")
    path.mkdir(parents=True, exist_ok=True)
    marker.touch()


def cmd_install(a):
    p = paths()
    need_admin(p)
    cfg_path = p["config"] / "config.json"
    cfg = read_json(cfg_path)
    existing = read_json(p["app"] / "state.json")
    if not cfg:
        if a.data_dir:
            p["data"] = Path(a.data_dir).resolve()
        if a.backup_dir:
            p["backups"] = Path(a.backup_dir).resolve()
    info, problems = compatibility(p)
    print("\nCompatibility report")
    for k, v in info.items():
        print(f"  {k:24} {v}")
    if problems:
        raise Fail("This system is not supported:\n  - " + "\n  - ".join(problems))
    port = cfg.get("port") or a.port
    if not port:
        port = 80 if not p["portable"] and port_free(80) else 8080
    if not existing and not port_free(port):
        raise Fail(f"Port {port} is already in use. Choose another with --port.")
    print(f"""
This will:
  - install the application in   {p['app']}
  - keep configuration in        {p['config']}
  - store user files in          {p['data']}
  - store backups in             {p['backups']}
  - {'run in portable mode (no system service)' if p['portable'] else 'register a service that starts at boot'}
  - listen on port {port} for the local network only{'' if a.no_firewall or p['portable'] else ' and allow it in an active firewall'}
Existing files, users and configuration are preserved.
""")
    if not confirm("Continue?", a.yes):
        raise Fail("Cancelled. Nothing was changed.")

    if LINUX and not p["portable"] and subprocess.run(["id", USER], capture_output=True).returncode:
        sh("useradd", "--system", "--home-dir", p["data"], "--shell", "/usr/sbin/nologin", "--user-group", USER)
    for d in (p["app"] / "releases", p["config"], p["logs"]):
        d.mkdir(parents=True, exist_ok=True)
    claim(p["data"])
    claim(p["backups"])
    if MAC and not p["portable"] and not existing.get("user"):
        write_json(p["app"] / "state.json", {**existing, "user": os.environ.get("SUDO_USER") or "nobody"})

    new_config = not cfg
    if new_config:
        cfg = {"secret_key": secrets.token_urlsafe(48), "port": port, "bind": a.bind,
               "hostname": a.hostname or socket.gethostname().split(".")[0], "data_dir": str(p["data"]),
               "backup_dir": str(p["backups"]), "log_dir": str(p["logs"]), "extra_hosts": [],
               "setup_code": secrets.token_hex(4).upper(), "allow_remote": False}
        write_json(cfg_path, cfg, 0o600)

    version = (SOURCE / "VERSION").read_text().strip()
    previous = existing.get("current")
    if previous and existing.get("version") == version and (p["app"] / "releases" / previous / "venv").exists():
        print(f"Version {version} is already installed; repairing services and permissions.")
        name = previous
        previous = existing.get("previous")
    elif previous:
        raise Fail(f"Version {existing.get('version')} is installed. To change versions use: clouddrive update")
    else:
        name, version = build_release(p, SOURCE, a.wheelhouse)
    set_current(p, name, version, previous)
    own(p)
    release = current_release(p)
    print("Preparing the database...")
    manage(p, release, "migrate", "--verbosity", "0")
    install_service(p)
    write_wrapper(p)
    if not a.no_firewall:
        firewall(p, port)
    svc(p, "restart")
    if not health(port):
        raise Fail("The service was installed but did not answer the health check. Run: clouddrive logs")
    url = lambda host: f"http://{host}" + ("" if port == 80 else f":{port}")
    print(f"""
CLOUD DRIVE {version} is running.

  Open in a browser:  {url(lan_ip())}
  Or (with mDNS):     {url(cfg['hostname'] + '.local')}
  On this computer:   {url('localhost')}
  Setup code:         {cfg.get('setup_code') or '(setup already done)'}

Tip: reserve this computer's IP address in your router's DHCP settings so the address does not change.
""")


# ---------- everyday commands ----------
def cmd_service(a):
    p = paths()
    if a.command != "status":
        need_admin(p)
    current_release(p)
    svc(p, a.command)
    if a.command in ("start", "restart", "status"):
        port = read_json(p["config"] / "config.json").get("port", 8080)
        ok = health(port, 25 if a.command != "status" else 3)
        print(f"health: {'ok, version ' + ok['version'] if ok else 'not responding'}  http://{lan_ip()}:{port}")


def cmd_logs(a):
    p = paths()
    if LINUX and not p["portable"]:
        sh("journalctl", "-u", SERVICE, "-n", str(a.lines), "--no-pager", check=False)
    else:
        f = p["logs"] / "clouddrive.log"
        print("\n".join(f.read_text(errors="replace").splitlines()[-a.lines:]) if f.exists() else "No log yet.")


def cmd_diagnose(a):
    p = paths()
    info, problems = compatibility(p)
    state = read_json(p["app"] / "state.json")
    cfg = read_json(p["config"] / "config.json")
    for k, v in info.items():
        print(f"{k:24} {v}")
    port = cfg.get("port", 8080)
    ok = health(port, 3)
    print(f"{'Release':24} {state.get('current', 'not installed')}")
    print(f"{'Health check':24} {'ok' if ok else 'FAILED'} on port {port}")
    for problem in problems:
        print("PROBLEM:", problem)
    if state.get("current"):
        manage(p, current_release(p), "check", check=False)


def cmd_repair(a):
    p = paths()
    need_admin(p)
    release = current_release(p)
    python = release / "venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
    if subprocess.run([str(python), "-c", "import django, waitress, argon2"]).returncode:
        sh(python, "-m", "pip", "install", "-r", release / "requirements.txt")
    own(p)
    manage(p, release, "migrate", "--verbosity", "0")
    install_service(p)
    write_wrapper(p)
    svc(p, "restart")
    print("Repaired." if health(read_json(p["config"] / "config.json").get("port", 8080)) else "Still not healthy. See: clouddrive logs")


def cmd_setup_code(a):
    p = paths()
    need_admin(p)
    print(read_json(p["config"] / "config.json").get("setup_code") or "No setup code.")


def cmd_admin(a):
    p = paths()
    need_admin(p)
    manage(p, current_release(p), "createadmin", a.username)


def cmd_backup(a):
    p = paths()
    need_admin(p)
    manage(p, current_release(p), "backup", *(["--db-only"] if a.db_only else []), *(["--list"] if a.list else []))


def cmd_restore(a):
    p = paths()
    need_admin(p)
    release = current_release(p)
    if not confirm(f"Replace the current database and files with '{a.file}'? Newer changes will be lost.", a.yes):
        raise Fail("Cancelled.")
    svc(p, "stop")
    try:
        manage(p, release, "restore", a.file)
        own(p)
    finally:
        svc(p, "start")


def cmd_config(a):
    p = paths()
    need_admin(p)
    path = p["config"] / "config.json"
    cfg = read_json(path)
    if not a.key:
        print(json.dumps({k: ("***" if k in ("secret_key", "setup_code") else v) for k, v in cfg.items()}, indent=2))
        return
    allowed = {"port": int, "bind": str, "hostname": str, "allow_remote": bool, "https": bool, "trust_proxy": bool, "auto_update": bool,
               "update_check": bool, "enforce_update_grace": bool, "update_repo": str,
               "backup_interval_hours": float, "backup_keep": int, "trash_days": int,
               "reserve_gb": float, "extra_hosts": list}
    if a.key not in allowed or a.value is None:
        raise Fail("Usage: clouddrive config KEY VALUE. Keys: " + ", ".join(allowed))
    kind = allowed[a.key]
    try:
        value = a.value.lower() in ("1", "true", "yes", "on") if kind is bool else \
            [x for x in a.value.split(",") if x] if kind is list else kind(a.value)
    except ValueError:
        raise Fail(f"'{a.value}' is not a valid value for {a.key}.")
    if a.key == "port" and not 1 <= value <= 65535:
        raise Fail("Port must be between 1 and 65535.")
    if a.key in ("backup_keep", "trash_days") and value < 1:
        raise Fail(f"{a.key} must be at least 1.")
    if a.key == "allow_remote" and value:
        print("WARNING: this removes the local-network-only restriction. Exposing CLOUD DRIVE to the internet without "
              "HTTPS sends passwords in clear text.")
        if not confirm("Enable remote access?"):
            raise Fail("Cancelled.")
    cfg[a.key] = value
    write_json(path, cfg, 0o640)
    install_service(p)
    if a.key == "port":
        firewall(p, value)
    svc(p, "restart")
    print(f"{a.key} = {value}")


# ---------- updates ----------
def version_tuple(v):
    try:
        return tuple(int(x) for x in str(v).lstrip("v").split("-")[0].split("."))
    except ValueError:
        raise Fail(f"Unrecognised version number: {v!r}")


def tag_version(release):
    try:
        return str(release["tag_name"]).lstrip("v")
    except KeyError:
        raise Fail("The release server did not return a version (no releases published yet?).")


def fetch(url, dest):
    if not url.startswith("https://"):
        raise Fail("Refusing a non-HTTPS download.")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "clouddrive"}), timeout=60) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def latest_release(repo):
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "clouddrive"}), timeout=20) as r:
            return json.load(r)
    except (OSError, ValueError) as e:
        raise Fail(f"Could not reach the release server: {e}")


def cmd_check_update(a):
    p = paths()
    repo = read_json(p["config"] / "config.json").get("update_repo", "nadeemmhdm/cloud-drive")
    state_path = p["app"] / "state.json"
    state = read_json(state_path)
    now = state.get("version") or (SOURCE / "VERSION").read_text().strip()
    release = latest_release(repo)
    new = tag_version(release)
    if version_tuple(new) > version_tuple(now):
        ts = time.time()
        first_seen = state.get("update_first_seen") if state.get("update_latest") == new else None
        if not isinstance(first_seen, (int, float)):
            first_seen = ts
            state["update_latest"] = new
            state["update_first_seen"] = first_seen
            if state_path.parent.exists():
                write_json(state_path, state)
        remaining = int(first_seen + 24 * 3600 - ts)
        if remaining <= 0:
            print(f"installed {now}, latest {new}: UPDATE REQUIRED (24h grace period expired)")
        else:
            hrs, mins = divmod(remaining // 60, 60)
            print(f"installed {now}, latest {new}: update available ({hrs}h {mins}m remaining on old version)")
        if release.get("html_url"):
            print(f"release: {release['html_url']}")
    else:
        if state.pop("update_latest", None) is not None or state.pop("update_first_seen", None) is not None:
            if state_path.parent.exists():
                write_json(state_path, state)
        print(f"installed {now}, latest {new}: up to date")


def download_signed(p, repo, tmp):
    release = latest_release(repo)
    version = tag_version(release)
    assets = {x["name"]: x["browser_download_url"] for x in release.get("assets", [])}
    name = f"clouddrive-{version}.tar.gz"
    signers = current_release(p) / "release" / "allowed_signers"
    if not signers.exists() or not shutil.which("ssh-keygen"):
        raise Fail("Cannot verify signatures (no release/allowed_signers or ssh-keygen). Download the release yourself and use: "
                   "clouddrive update --from FILE --sha256 HASH")
    if name not in assets or name + ".sig" not in assets:
        raise Fail(f"Release {version} is not signed; refusing to install it.")
    archive = tmp / name
    fetch(assets[name], archive)
    fetch(assets[name + ".sig"], tmp / "sig")
    with open(archive, "rb") as f:
        r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", "release@clouddrive", "-n", "clouddrive",
                            "-s", str(tmp / "sig")], stdin=f, capture_output=True)
    if r.returncode:
        raise Fail("SIGNATURE VERIFICATION FAILED. Nothing was installed.")
    return archive


def unpack(archive, dest):
    with tarfile.open(archive) as tar:
        for m in tar.getmembers():
            if m.name.startswith(("/", "\\")) or ".." in Path(m.name).parts or not (m.isfile() or m.isdir()):
                raise Fail("The update package contains unsafe entries.")
        tar.extractall(dest, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    roots = [d for d in [dest, *dest.iterdir()] if (d / "VERSION").is_file() and (d / "app").is_dir()]
    if not roots:
        raise Fail("The update package is not a CLOUD DRIVE release.")
    return roots[0]


def cmd_update(a):
    p = paths()
    need_admin(p)
    cfg = read_json(p["config"] / "config.json")
    if a.auto and not cfg.get("auto_update"):
        return
    state = read_json(p["app"] / "state.json")
    current_release(p)
    if shutil.disk_usage(p["app"]).free < GB // 2:
        raise Fail("Not enough free disk space to update (need 500 MB).")
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        if a.source:
            archive = Path(a.source)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            if not a.sha256 or digest != a.sha256.lower():
                raise Fail(f"--sha256 must match the package. This file is {digest}")
        else:
            new = tag_version(latest_release(cfg.get("update_repo", "nadeemmhdm/cloud-drive")))
            if version_tuple(new) <= version_tuple(state["version"]):
                print("Already up to date.")
                return
            archive = download_signed(p, cfg.get("update_repo", "nadeemmhdm/cloud-drive"), tmp)
        source = unpack(archive, tmp / "src")
        version = (source / "VERSION").read_text().strip()
        if version_tuple(version) <= version_tuple(state["version"]):
            raise Fail(f"Package version {version} is not newer than {state['version']}.")
        if not (a.auto or confirm(f"Update {state['version']} -> {version}?", a.yes)):
            raise Fail("Cancelled.")
        name, version = build_release(p, source, a.wheelhouse)

    old = state["current"]
    print("Stopping the service and backing up the database...")
    svc(p, "stop")
    snapshot = None
    try:
        out = manage(p, p["app"] / "releases" / old, "backup", "--db-only", quiet=True).stdout.strip().splitlines()
        snapshot = out[-1]
        shutil.copy(p["config"] / "config.json", p["config"] / "config.json.before-update")
        set_current(p, name, version, old)
        manage(p, p["app"] / "releases" / name, "migrate", "--verbosity", "0")
        install_service(p)
        svc(p, "start")
        if not health(cfg.get("port", 8080)):
            raise Fail("health check failed after update")
    except (Fail, OSError) as e:
        print(f"Update failed: {e}\nRolling back to {state['version']}...")
        svc(p, "stop")
        try:
            if snapshot:
                manage(p, p["app"] / "releases" / old, "restore", snapshot)
            set_current(p, old, state["version"], state.get("previous"))
            shutil.rmtree(p["app"] / "releases" / name, ignore_errors=True)
            own(p)
            install_service(p)
        finally:
            svc(p, "start")
        raise Fail("The previous version was restored. User files were not touched.")
    state = read_json(p["app"] / "state.json")
    state["snapshot"] = snapshot
    state.pop("update_latest", None)
    state.pop("update_first_seen", None)
    write_json(p["app"] / "state.json", state)
    for d in (p["app"] / "releases").iterdir():  # keep current and previous only
        if d.name not in (name, old):
            shutil.rmtree(d, ignore_errors=True)
    print(f"Updated to {version}.")


def cmd_rollback(a):
    p = paths()
    need_admin(p)
    state = read_json(p["app"] / "state.json")
    old = state.get("previous")
    if not old or not (p["app"] / "releases" / old).is_dir():
        raise Fail("There is no previous release to return to.")
    migrations = lambda n: sorted(x.name for x in (p["app"] / "releases" / n / "app/core/migrations").glob("0*.py"))
    needs_db = migrations(old) != migrations(state["current"])
    if not confirm(f"Return to {old}?" + (" The database changed: account and file records created since the update will be lost."
                                          if needs_db else ""), a.yes):
        raise Fail("Cancelled.")
    svc(p, "stop")
    if needs_db:
        if not state.get("snapshot"):
            svc(p, "start")
            raise Fail("No pre-update database snapshot; restore a backup manually.")
        manage(p, p["app"] / "releases" / old, "restore", state["snapshot"])
    set_current(p, old, old.rsplit("-", 1)[0], state["current"])
    own(p)
    install_service(p)
    svc(p, "start")
    print(f"Rolled back to {old}.")


# ---------- AI ----------
def cmd_ai(a):
    p = paths()
    need_admin(p)
    unit = Path(f"/etc/systemd/system/{SERVICE}-ai.service")
    if a.action != "setup":
        if not (LINUX and unit.exists()):
            raise Fail("No AI service is installed. See docs/AI.md.")
        sh("systemctl", a.action, f"{SERVICE}-ai", *(["--no-pager"] if a.action == "status" else []), check=False)
        return
    if not (LINUX and not p["portable"]):
        raise Fail("Automatic AI service setup is Linux only. Run llama-server yourself on 127.0.0.1:8081 (docs/AI.md).")
    if not (a.server and a.model and a.sha256):
        raise Fail("Usage: clouddrive ai setup --server /path/llama-server --model FILE.gguf --sha256 HASH")
    h = hashlib.sha256()
    with open(a.model, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != a.sha256.lower():
        raise Fail("Model checksum does not match.")
    ram = ram_bytes() or 4 * GB
    limit = max(1, int(ram / GB // 3))
    unit.write_text(f"""[Unit]
Description=CLOUD DRIVE local AI (llama.cpp)

[Service]
DynamicUser=yes
ExecStart={Path(a.server).resolve()} -m {Path(a.model).resolve()} --host 127.0.0.1 --port 8081 -c 2048 -t {max(1, (os.cpu_count() or 2) // 2)}
Restart=on-failure
RestartSec=10
MemoryMax={limit}G
CPUQuota=200%
Nice=10
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=read-only

[Install]
WantedBy=multi-user.target
""")
    sh("systemctl", "daemon-reload")
    sh("systemctl", "enable", "--now", f"{SERVICE}-ai")
    print(f"AI service started with a {limit} GB memory limit. Enable it in Admin Portal > Settings.")


# ---------- uninstall ----------
def cmd_uninstall(a):
    p = paths()
    need_admin(p)
    port = read_json(p["config"] / "config.json").get("port", 8080)
    if a.purge:
        print(f"PURGE permanently deletes ALL user files, the database, backups and configuration:\n"
              f"  {p['data']}\n  {p['backups']}\n  {p['config']}")
        if not (confirm("Delete everything?") and confirm("This cannot be undone. Are you sure?")):
            raise Fail("Cancelled.")
    elif not confirm("Uninstall CLOUD DRIVE? User files, database, backups and configuration are kept.", a.yes):
        raise Fail("Cancelled.")
    try:
        svc(p, "stop")
    except Fail:
        pass
    if not p["portable"]:
        if LINUX:
            for unit in (f"{SERVICE}.service", f"{SERVICE}-update.timer", f"{SERVICE}-ai.service", f"{SERVICE}-update.service"):
                f = Path("/etc/systemd/system") / unit
                if f.exists():
                    sh("systemctl", "disable", "--now", unit, check=False, quiet=True)
                    f.unlink()
            sh("systemctl", "daemon-reload", check=False)
        elif MAC:
            sh("launchctl", "bootout", f"system/{LABEL}", check=False, quiet=True)
            Path(f"/Library/LaunchDaemons/{LABEL}.plist").unlink(missing_ok=True)
        else:
            sh("schtasks", "/Delete", "/TN", SERVICE, "/F", check=False, quiet=True)
            startup_dir = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / r"Microsoft\Windows\Start Menu\Programs\StartUp"
            (startup_dir / "clouddrive-autostart.vbs").unlink(missing_ok=True)
        firewall(p, port, remove=True)
        Path("/usr/local/bin/clouddrive").unlink(missing_ok=True) if not WINDOWS else None
    shutil.rmtree(p["app"], ignore_errors=True)
    if a.purge:
        for d in (p["data"], p["backups"]):
            if (d / ".clouddrive").exists():  # only folders this installer created
                shutil.rmtree(d, ignore_errors=True)
            elif d.exists():
                print(f"Skipped {d}: not marked as a CLOUD DRIVE folder.")
        for d in (p["config"], p["logs"]):
            shutil.rmtree(d, ignore_errors=True)
        if LINUX and not p["portable"]:
            sh("userdel", USER, check=False, quiet=True)
        print("CLOUD DRIVE and all of its data were removed.")
    else:
        print(f"Removed the application and services.\nKept: {p['data']}\n      {p['backups']}\n      {p['config']}\n"
              "Installing again will pick them up.")


def main(argv=None):
    if not WINDOWS:
        os.umask(0o022)  # application files must be readable by the service account
    ap = argparse.ArgumentParser(prog="clouddrive", description="Manage a CLOUD DRIVE server.")
    sub = ap.add_subparsers(dest="command", required=True)

    def add(name, fn, help_):
        s = sub.add_parser(name, help=help_)
        s.set_defaults(fn=fn)
        return s

    s = add("install", cmd_install, "install or repair")
    s.add_argument("--yes", "-y", action="store_true")
    s.add_argument("--port", type=int)
    s.add_argument("--bind", default="0.0.0.0")
    s.add_argument("--hostname")
    s.add_argument("--data-dir")
    s.add_argument("--backup-dir")
    s.add_argument("--wheelhouse", help="offline: folder of downloaded Python wheels")
    s.add_argument("--no-firewall", action="store_true")
    for name in ("status", "start", "stop", "restart"):
        add(name, cmd_service, f"{name} the service")
    add("logs", cmd_logs, "show recent logs").add_argument("--lines", "-n", type=int, default=100)
    add("diagnose", cmd_diagnose, "compatibility and health report")
    add("repair", cmd_repair, "fix environment, permissions and services")
    add("setup-code", cmd_setup_code, "show the first-run setup code")
    add("create-admin", cmd_admin, "create or reset an administrator").add_argument("username")
    s = add("backup", cmd_backup, "create a verified backup")
    s.add_argument("--db-only", action="store_true")
    s.add_argument("--list", action="store_true")
    s = add("restore", cmd_restore, "restore from a backup")
    s.add_argument("file")
    s.add_argument("--yes", action="store_true")
    s = add("config", cmd_config, "show or change settings")
    s.add_argument("key", nargs="?")
    s.add_argument("value", nargs="?")
    add("check-update", cmd_check_update, "look for a new release")
    s = add("update", cmd_update, "install a new release, with rollback")
    s.add_argument("--from", dest="source")
    s.add_argument("--sha256")
    s.add_argument("--wheelhouse")
    s.add_argument("--yes", action="store_true")
    s.add_argument("--auto", action="store_true", help=argparse.SUPPRESS)
    add("rollback", cmd_rollback, "return to the previous release").add_argument("--yes", action="store_true")
    s = add("ai", cmd_ai, "manage the optional local AI")
    s.add_argument("action", choices=["setup", "start", "stop", "restart", "status"])
    s.add_argument("--server")
    s.add_argument("--model")
    s.add_argument("--sha256")
    s = add("uninstall", cmd_uninstall, "remove CLOUD DRIVE (keeps data)")
    s.add_argument("--yes", action="store_true")
    s.add_argument("--purge", action="store_true", help="also delete all data (asks twice)")
    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except Fail as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
