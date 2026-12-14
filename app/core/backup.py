"""Verified backups: database snapshot + file content + attachments + config."""
import hashlib, json, os, re, shutil, sqlite3, tarfile, tempfile, time
from pathlib import Path
from django.conf import settings
from clouddrive import conf


# The only paths a backup may contain: the database, file content (files/ab/<blob>) and ticket attachments.
SAFE_ARC = re.compile(r"clouddrive\.sqlite3|files/[0-9a-f]{2}/[0-9a-f]{32}|attachments/[0-9a-f]{32}")


def backup_dir():
    d = Path(settings.CD["backup_dir"])
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_backups():
    return sorted(({"name": p.name, "size": p.stat().st_size, "created": p.stat().st_mtime}
                   for p in backup_dir().glob("clouddrive-*.tar")), key=lambda b: b["name"], reverse=True)


def snapshot_db(dest):
    src = sqlite3.connect(settings.DATABASES["default"]["NAME"])
    out = sqlite3.connect(dest)
    with out:
        src.backup(out)
    ok = out.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    out.close()
    src.close()
    if not ok:
        raise RuntimeError("Database integrity check failed.")


def file_hash(f):
    h = hashlib.sha256()
    for chunk in iter(lambda: f.read(1 << 20), b""):
        h.update(chunk)
    return h.hexdigest()


def verify(path):
    with tarfile.open(path) as tar:
        manifest = json.load(tar.extractfile("manifest.json"))
        for name, digest in manifest["files"].items():
            member = tar.extractfile(name)
            if member is None or file_hash(member) != digest:
                raise RuntimeError(f"Backup is damaged: {name}")
    return manifest


def create(include_files=True):
    data = Path(settings.DATA_DIR)
    lock = data / "backup.lock"
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime > 6 * 3600:
            lock.unlink()
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        raise RuntimeError("A backup is already running.")
    name = f"clouddrive-{time.strftime('%Y%m%d-%H%M%S')}{'' if include_files else '-db'}.tar"
    final = backup_dir() / name
    part = final.with_suffix(".partial")
    try:
        with tempfile.TemporaryDirectory(dir=backup_dir()) as tmp:
            db = Path(tmp) / "clouddrive.sqlite3"
            snapshot_db(db)
            items = [("clouddrive.sqlite3", db)]
            if conf.CONFIG_PATH.exists():
                items.append(("config.json", conf.CONFIG_PATH))
            if include_files:
                con = sqlite3.connect(db)
                blobs = [r[0] for r in con.execute("SELECT DISTINCT blob FROM core_node WHERE blob != ''")]
                con.close()
                items += [(f"files/{b[:2]}/{b}", data / "files" / b[:2] / b) for b in blobs]
                items += [(f"attachments/{p.name}", p) for p in (data / "attachments").iterdir() if p.is_file()]
            need = sum(p.stat().st_size for _, p in items if p.exists())
            if shutil.disk_usage(backup_dir()).free < need + 200 * 1024 * 1024:
                raise RuntimeError("Not enough free space for a backup.")
            manifest = {"created": time.time(), "includes_files": include_files, "files": {}, "missing": []}
            with tarfile.open(part, "w") as tar:
                for arc, path in items:
                    if not path.exists():
                        manifest["missing"].append(arc)
                        continue
                    with open(path, "rb") as f:
                        manifest["files"][arc] = file_hash(f)
                    tar.add(path, arc)
                mf = Path(tmp) / "manifest.json"
                mf.write_text(json.dumps(manifest))
                tar.add(mf, "manifest.json")
        verify(part)
        os.chmod(part, 0o600)
        os.replace(part, final)
        prune()
        return {"name": name, "missing": len(manifest["missing"])}
    finally:
        part.unlink(missing_ok=True)
        lock.unlink(missing_ok=True)


def prune():
    """Runs only after a new backup verified. Keeps N full and N database-only backups."""
    keep = max(1, int(settings.CD["backup_keep"]))
    names = [b["name"] for b in list_backups()]
    for group in ([n for n in names if not n.endswith("-db.tar")], [n for n in names if n.endswith("-db.tar")]):
        for old in group[keep:]:
            (backup_dir() / old).unlink(missing_ok=True)


def restore(path):
    """Service must be stopped. Current database is kept as *.before-restore."""
    manifest = verify(path)
    data = Path(settings.DATA_DIR)
    names = [a for a in manifest["files"] if a != "config.json"]  # the running installation keeps its own paths and secrets
    for arc in names:  # check everything first, so a bad package changes nothing
        if not SAFE_ARC.fullmatch(arc):
            raise RuntimeError("Backup contains an unsafe path.")
    names.sort(key=lambda a: a == "clouddrive.sqlite3")  # database last: a partial restore never points at missing files
    with tarfile.open(path) as tar:
        for arc in names:
            dest = data / arc
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".restoring")
            with tar.extractfile(arc) as src, open(tmp, "wb") as out:
                shutil.copyfileobj(src, out)
            if arc == "clouddrive.sqlite3":
                if dest.exists():
                    shutil.copy2(dest, data / "clouddrive.sqlite3.before-restore")
                for suffix in ("-wal", "-shm"):
                    Path(str(dest) + suffix).unlink(missing_ok=True)
            os.replace(tmp, dest)
    return len(manifest["files"])
