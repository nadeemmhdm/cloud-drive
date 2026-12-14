import json
from datetime import timedelta
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone
from . import backup, maintenance
from .models import GB, Link, Node, Throttle, User
from .auth_api import QUESTIONS

PW = "Sturdy-Horse-Battery-9"


def account(name, **extra):
    return {"username": name, "email": f"{name}@example.com", "full_name": name.title(), "password": PW, "confirm": PW,
            "question1": QUESTIONS[0], "answer1": "Green School", "question2": QUESTIONS[1], "answer2": "Sunny",
            "accept_terms": True, "accept_privacy": True, **extra}


class Helpers:
    def setUp(self):
        settings.CD["setup_code"] = "ABCD1234"
        self.admin = Client()
        self.post(self.admin, "/api/setup", account("admin", setup_code="abcd1234"))
        self.alice, self.bob = Client(), Client()
        self.alice_codes = self.post(self.alice, "/api/auth/signup", account("alice"))["recovery_codes"]
        self.post(self.bob, "/api/auth/signup", account("bob"))

    def post(self, c, url, data, status=200, method="post"):
        r = getattr(c, method)(url, json.dumps(data), content_type="application/json")
        self.assertEqual(r.status_code, status, (url, r.content[:300]))
        return r.json()

    def upload(self, c, name, content, parent=None, status=200):
        r = self.post(c, "/api/uploads", {"name": name, "size": len(content), "parent": parent}, status)
        if status != 200:
            return r
        out = c.put(f"/api/uploads/{r['id']}", content, content_type="application/octet-stream", headers={"X-Offset": "0"})
        self.assertEqual(out.status_code, 200, out.content)
        return out.json()["item"]

    def read(self, c, item, status=200, query="", **headers):
        r = c.get(f"/api/files/{item['id']}/content{query}", headers=headers)
        self.assertEqual(r.status_code, status)
        return b"".join(r.streaming_content) if r.streaming else r.content

    def action(self, c, act, items, status=200, **extra):
        return self.post(c, "/api/files/action", {"action": act, "ids": [i["id"] for i in items], **extra}, status)

    def folder(self, c, name, parent=None):
        return self.post(c, "/api/files/folder", {"name": name, "parent": parent})

    def share(self, c, item, user, perms):
        return self.post(c, f"/api/files/{item['id']}/shares", {"username": user, "perms": perms})


class Base(Helpers, TestCase):
    pass


class AuthTests(Base):
    def test_setup_cannot_run_twice_and_needs_code(self):
        self.post(Client(), "/api/setup", account("mallory", setup_code="ABCD1234"), 403)
        User.objects.all().delete()
        self.post(Client(), "/api/setup", account("mallory", setup_code="wrong"), 403)

    def test_secrets_are_hashed(self):
        u = User.objects.get(username="alice")
        for value in (u.password, u.answer1_hash, *u.recovery_codes):
            self.assertTrue(value.startswith("argon2"))
        self.assertNotIn("green school", u.answer1_hash)

    def test_policies_required(self):
        self.post(Client(), "/api/auth/signup", account("carol", accept_privacy=False), 400)

    def test_csrf_enforced(self):
        c = Client(enforce_csrf_checks=True)
        self.assertEqual(c.post("/api/auth/login", "{}", content_type="application/json").status_code, 403)

    def test_login_rate_limit(self):
        for _ in range(8):
            self.post(Client(), "/api/auth/login", {"username": "alice", "password": "no"}, 401)
        self.post(Client(), "/api/auth/login", {"username": "alice", "password": PW}, 429)

    def test_recovery_needs_answers_and_code_and_revokes_sessions(self):
        base = {"username": "alice", "answer1": "  green   SCHOOL ", "answer2": "sunny",
                "password": PW + "x", "confirm": PW + "x"}
        self.post(Client(), "/api/auth/recover/reset", base, 403)
        self.post(Client(), "/api/auth/recover/reset", {**base, "recovery_code": self.alice_codes[0]})
        self.assertEqual(self.alice.get("/api/files").status_code, 401)
        Throttle.objects.all().delete()
        self.post(Client(), "/api/auth/recover/reset", {**base, "recovery_code": self.alice_codes[0]}, 403)  # single use

    def test_block_and_temporary_password(self):
        uid = User.objects.get(username="bob").pk
        self.post(self.admin, f"/api/admin/users/{uid}", {"action": "block"})
        self.assertEqual(self.bob.get("/api/files").status_code, 401)
        self.post(self.admin, f"/api/admin/users/{uid}", {"action": "unblock"})
        temp = self.post(self.admin, f"/api/admin/users/{uid}", {"action": "reset"})["temporary_password"]
        c = Client()
        self.post(c, "/api/auth/login", {"username": "bob", "password": temp})
        self.assertEqual(c.get("/api/files").status_code, 403)
        self.assertEqual(self.alice.get("/api/admin/stats").status_code, 403)


class FileTests(Base):
    def test_upload_download_range_and_isolation(self):
        item = self.upload(self.alice, "a.bin", b"0123456789")
        self.assertEqual(self.read(self.alice, item), b"0123456789")
        self.assertEqual(self.read(self.alice, item, 206, Range="bytes=2-4"), b"234")
        self.read(self.bob, item, 404)
        self.read(self.admin, item, 404)  # administrators cannot browse user files

    def test_resume_and_wrong_offset(self):
        r = self.post(self.alice, "/api/uploads", {"name": "big", "size": 6, "stamp": "1"})
        url = f"/api/uploads/{r['id']}"
        self.alice.put(url, b"abc", content_type="application/octet-stream", headers={"X-Offset": "0"})
        self.assertEqual(self.post(self.alice, "/api/uploads", {"name": "big", "size": 6, "stamp": "1"})["received"], 3)
        self.assertEqual(self.alice.put(url, b"abc", content_type="application/octet-stream", headers={"X-Offset": "0"}).status_code, 409)
        done = self.alice.put(url, b"def", content_type="application/octet-stream", headers={"X-Offset": "3"}).json()
        self.assertEqual(self.read(self.alice, done["item"]), b"abcdef")

    def test_bad_names(self):
        for name in ("../x", "a/b", "a\\b", "..", "", "x\ny"):
            self.post(self.alice, "/api/files/folder", {"name": name}, 400)

    def test_quota_enforced_for_upload_and_copy(self):
        User.objects.filter(username="alice").update(quota_bytes=10)
        item = self.upload(self.alice, "a.txt", b"123456")
        self.upload(self.alice, "b.txt", b"123456", status=413)
        self.action(self.alice, "copy", [item], 413, parent=None)
        self.post(self.alice, "/api/uploads", {"name": "c", "size": 4})  # reserves the rest
        self.upload(self.alice, "d", b"1", status=413)

    def test_admin_quota_limits(self):
        uid = User.objects.get(username="bob").pk
        self.post(self.admin, f"/api/admin/users/{uid}", {"action": "quota", "quota_gb": 61}, 400)
        budget = settings.CD["reserve_gb"]
        settings.CD["reserve_gb"] = 10 ** 9
        try:
            self.post(self.admin, f"/api/admin/users/{uid}", {"action": "quota", "quota_gb": 2}, 507)
        finally:
            settings.CD["reserve_gb"] = budget

    def test_tree_trash_restore_purge(self):
        top = self.folder(self.alice, "top")
        sub = self.folder(self.alice, "sub", top["id"])
        item = self.upload(self.alice, "n.txt", b"hi", sub["id"])
        self.action(self.alice, "move", [top], 400, parent=sub["id"])
        self.action(self.alice, "trash", [top])
        self.read(self.alice, item, 404)
        self.action(self.alice, "restore", [top])
        self.assertEqual(self.read(self.alice, item), b"hi")
        path = backup.Path(settings.DATA_DIR) / "files"
        blob = Node.objects.get(pk=item["id"]).blob
        self.action(self.alice, "trash", [top])
        with self.captureOnCommitCallbacks(execute=True):
            self.action(self.alice, "purge", [top])
        self.assertFalse((path / blob[:2] / blob).exists())

    def test_copy_keeps_content_after_original_purged(self):
        item = self.upload(self.alice, "n.txt", b"keep")
        self.action(self.alice, "copy", [item], parent=None)
        self.action(self.alice, "trash", [item])
        self.action(self.alice, "purge", [item])
        copy = Node.objects.get(name="n (2).txt")
        self.assertEqual(self.read(self.alice, {"id": copy.pk}), b"keep")

    def test_html_is_never_rendered(self):
        item = self.upload(self.alice, "x.html", b"<script>alert(1)</script>")
        r = self.alice.get(f"/api/files/{item['id']}/content?inline=1")
        self.assertTrue(r["Content-Type"].startswith("text/plain"))
        self.assertIn("sandbox", r["Content-Security-Policy"])
        svg = self.upload(self.alice, "x.svg", b"<svg/>")
        self.assertTrue(self.alice.get(f"/api/files/{svg['id']}/content?inline=1")["Content-Disposition"].startswith("attachment"))


class SharingTests(Base):
    def test_permissions_inherit_and_override(self):
        top = self.folder(self.alice, "top")
        sub = self.folder(self.alice, "sub", top["id"])
        item = self.upload(self.alice, "a.zip", b"zz", sub["id"])
        self.share(self.alice, top, "bob", ["view"])
        self.read(self.bob, item, 403)
        self.read(self.bob, item, 403, "?inline=1")  # not previewable, so view alone gives nothing
        self.action(self.bob, "trash", [item], 403)
        self.upload(self.bob, "b", b"1", sub["id"], status=403)
        self.post(self.bob, "/api/files/folder", {"name": "no", "parent": sub["id"]}, 403)
        self.share(self.alice, sub, "bob", ["view", "download", "upload"])
        self.assertEqual(self.read(self.bob, item), b"zz")
        mine = self.upload(self.bob, "b", b"1", sub["id"])
        self.assertEqual(mine["owner"], "alice")  # charged to the folder owner
        self.action(self.bob, "move", [item], 403, parent=None)
        self.post(self.bob, f"/api/files/{sub['id']}/shares", {"username": "admin", "perms": ["view"]}, 403)

    def test_revoke_takes_effect(self):
        item = self.upload(self.alice, "a.txt", b"s")
        share = self.share(self.alice, item, "bob", ["download"])["users"][0]
        self.read(self.bob, item)
        self.alice.delete(f"/api/files/{item['id']}/shares?share={share['id']}")
        self.read(self.bob, item, 404)

    def test_links_password_expiry_revoke_and_scope(self):
        top = self.folder(self.alice, "pub")
        item = self.upload(self.alice, "a.txt", b"link", top["id"])
        outside = self.upload(self.alice, "secret.txt", b"no")
        url = self.post(self.alice, f"/api/files/{top['id']}/link", {"password": "pw123", "days": 1})["url"]
        path = url.replace("http://testserver", "")
        c = Client()
        self.assertContains(c.get(path), "Password required")
        self.assertContains(c.post(path, {"password": "bad"}), "Wrong password")
        self.assertContains(c.post(path, {"password": "pw123"}), "a.txt")
        self.assertEqual(b"".join(c.get(f"{path}/{item['id']}?get=1").streaming_content), b"link")
        self.assertEqual(c.get(f"{path}/{outside['id']}?get=1").status_code, 404)
        Link.objects.update(expires=timezone.now() - timedelta(seconds=1))
        self.assertEqual(c.get(path).status_code, 404)
        Link.objects.update(expires=None, revoked=True)
        self.assertEqual(c.get(path).status_code, 404)


class SecurityRegressionTests(Base):
    def test_link_without_download_cannot_fetch_unpreviewable_files(self):
        zipped = self.upload(self.alice, "a.zip", b"zz")
        text = self.upload(self.alice, "a.txt", b"hello")
        top = self.folder(self.alice, "pub")
        inside_zip = self.upload(self.alice, "b.zip", b"zz", top["id"])
        inside_txt = self.upload(self.alice, "b.txt", b"hello", top["id"])
        url = self.post(self.alice, f"/api/files/{top['id']}/link", {"download": False})["url"]
        path = url.replace("http://testserver", "")
        c = Client()
        self.assertEqual(c.get(f"{path}/{inside_zip['id']}?view=1").status_code, 404)
        self.assertEqual(c.get(f"{path}/{inside_zip['id']}?get=1").status_code, 404)
        self.assertEqual(c.get(f"{path}/{inside_txt['id']}?get=1").status_code, 404)
        self.assertEqual(c.get(f"{path}/{inside_txt['id']}?view=1").status_code, 200)
        # a single-file link behaves the same way
        single = self.post(self.alice, f"/api/files/{zipped['id']}/link", {"download": False})["url"].replace("http://testserver", "")
        self.assertEqual(c.get(single + "?view=1").status_code, 404)
        single = self.post(self.alice, f"/api/files/{text['id']}/link", {"download": False})["url"].replace("http://testserver", "")
        self.assertEqual(c.get(single + "?view=1").status_code, 200)

    def test_setup_without_code_only_from_this_computer(self):
        User.objects.all().delete()
        settings.CD["setup_code"] = ""
        self.post(Client(REMOTE_ADDR="192.168.1.20"), "/api/setup", account("mallory"), 403)
        self.post(Client(), "/api/setup", account("owner"))

    def test_bad_quota_numbers_are_client_errors(self):
        uid = User.objects.get(username="bob").pk
        for value in ("nan", "inf", "-1", "abc", None):
            self.post(self.admin, f"/api/admin/users/{uid}", {"action": "quota", "quota_gb": value}, 400)

    def test_edit_text_needs_a_string(self):
        item = self.upload(self.alice, "n.txt", b"x")
        self.post(self.alice, f"/api/files/{item['id']}/text", {"text": 5}, 400, method="put")

    def test_files_survive_a_rolled_back_purge(self):
        from django.db import transaction
        item = self.upload(self.alice, "keep.txt", b"keep")
        blob = Node.objects.get(pk=item["id"]).blob
        path = backup.Path(settings.DATA_DIR) / "files" / blob[:2] / blob
        self.action(self.alice, "trash", [item])
        try:
            with transaction.atomic():
                from .files_api import purge
                purge(Node.objects.get(pk=item["id"]))
                raise RuntimeError("later step failed")
        except RuntimeError:
            pass
        self.assertTrue(path.exists())
        self.assertTrue(Node.objects.filter(pk=item["id"]).exists())


class UploadLimitTests(Base):
    MB = 1024 ** 2

    def limit(self, value, status=200):
        return self.post(self.admin, "/api/admin/settings", {"max_file_mb": value}, status)

    def test_default_limit_is_shown_to_the_app(self):
        user = self.alice.get("/api/bootstrap").json()["user"]
        self.assertEqual(user["max_file"], 5120 * self.MB)

    def test_file_over_the_limit_is_refused_before_anything_is_stored(self):
        self.limit(1)
        r = self.post(self.alice, "/api/uploads", {"name": "big.bin", "size": 2 * self.MB}, 413)
        self.assertIn("largest single file", r["error"])
        self.assertEqual(self.alice.get("/api/bootstrap").json()["user"]["max_file"], self.MB)
        self.post(self.alice, "/api/uploads", {"name": "ok.bin", "size": self.MB})  # exactly at the limit is allowed
        self.upload(self.alice, "small.txt", b"fits")

    def test_zero_means_no_limit(self):
        self.limit(1)
        self.limit(0)
        self.post(self.alice, "/api/uploads", {"name": "big.bin", "size": 3 * self.MB})

    def test_limit_applies_to_people_uploading_into_a_shared_folder(self):
        top = self.folder(self.alice, "drop")
        self.share(self.alice, top, "bob", ["view", "upload"])
        self.limit(1)
        self.post(self.bob, "/api/uploads", {"name": "big.bin", "size": 2 * self.MB, "parent": top["id"]}, 413)

    def test_only_administrators_can_change_it_and_values_are_checked(self):
        self.post(self.alice, "/api/admin/settings", {"max_file_mb": 1}, 403)
        for bad in ("abc", -1, "nan", "inf", 0.5, None, 20_000_000):
            self.limit(bad, 400)
        self.assertEqual(self.post(self.admin, "/api/admin/settings", {"max_file_mb": 250})["max_file_mb"], 250)


class NetworkTests(Base):
    def test_public_clients_and_foreign_hosts_rejected(self):
        self.assertEqual(Client(REMOTE_ADDR="8.8.8.8").get("/health").status_code, 403)
        self.assertEqual(Client().get("/health", headers={"host": "evil.example.com"}).status_code, 403)
        self.assertEqual(Client(REMOTE_ADDR="192.168.1.20").get("/health", headers={"host": "192.168.1.10:8080"}).status_code, 200)

    def test_pages_served(self):
        for path in ("/", "/app.js", "/link.js", "/app.css", "/logo.svg"):
            self.assertEqual(Client().get(path).status_code, 200)
        self.assertEqual(Client().get("/link.html").status_code, 404)


class SupportTests(Base):
    def ticket(self, subject, body):
        r = self.alice.post("/api/tickets", {"category": "Upload", "subject": subject, "body": body,
                                             "attachment": SimpleUploadedFile("s.txt", b"log")})
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def test_documentation_answer_escalation_and_privacy(self):
        t = self.ticket("Upload stops", "my upload stops halfway")
        self.assertEqual(t["status"], "waiting")
        self.assertIn("resumes", t["messages"][1]["body"])
        self.assertEqual(self.ticket("zzz", "qqq blorp")["status"], "escalated")
        self.assertEqual(self.bob.get(f"/api/tickets/{t['id']}").status_code, 404)
        self.assertEqual(self.bob.get(f"/api/attachments/{t['messages'][0]['id']}").status_code, 404)
        self.assertEqual(self.alice.get(f"/api/attachments/{t['messages'][0]['id']}").status_code, 200)


class RestorePathTests(TestCase):
    def test_unsafe_paths_are_rejected(self):
        for bad in ("../x", "/etc/passwd", "files/../../x", "files/ab/not-hex", "config/x", "files/ab/cd/ef"):
            self.assertIsNone(backup.SAFE_ARC.fullmatch(bad), bad)
        for good in ("clouddrive.sqlite3", "files/ab/" + "0" * 32, "attachments/" + "f" * 32):
            self.assertIsNotNone(backup.SAFE_ARC.fullmatch(good), good)


class BackupTests(Helpers, TransactionTestCase):  # snapshots need committed data
    def test_backup_verify_damage_detection_and_retention(self):
        self.upload(self.alice, "a.txt", b"precious-content")
        maintenance.run()
        self.assertTrue(backup.list_backups())
        path = backup.backup_dir() / backup.list_backups()[0]["name"]
        self.assertIn("clouddrive.sqlite3", backup.verify(path)["files"])
        raw = path.read_bytes().replace(b"precious-content", b"tampered-content")
        path.write_bytes(raw)
        with self.assertRaises(RuntimeError):
            backup.verify(path)

    def test_stats_report_real_values(self):
        self.upload(self.alice, "a.txt", b"12345")
        s = self.admin.get("/api/admin/stats").json()
        self.assertEqual(s["user_files"], 5)
        self.assertEqual(s["allocated"], 3 * GB)


class UpdateTests(Base):
    def _mock_release(self, tag="v9.9.9"):
        import io
        payload = json.dumps({
            "tag_name": tag,
            "name": f"Release {tag}",
            "html_url": f"https://github.com/nadeemmhdm/cloud-drive/releases/tag/{tag}",
            "body": "Bug fixes and improvements.",
            "published_at": "2026-12-14T00:00:00Z",
        }).encode()
        return io.BytesIO(payload)

    def test_update_check_tracks_24h_grace_and_enforces_expiry(self):
        import time
        from unittest.mock import patch
        from .util import get_setting, set_setting

        with patch("urllib.request.urlopen", return_value=self._mock_release("v9.9.9")):
            st = maintenance.check_update()
        self.assertTrue(st["available"])
        self.assertFalse(st["expired"])
        self.assertEqual(st["latest"], "9.9.9")
        first_seen = st["first_seen"]
        self.assertIsNotNone(first_seen)

        # Within 24h: normal API and bootstrap work, indicator is present.
        boot = self.alice.get("/api/bootstrap").json()
        self.assertTrue(boot["update"]["available"])
        self.assertFalse(boot["update"]["expired"])
        self.assertEqual(self.alice.get("/api/files").status_code, 200)

        # Re-check does not reset first_seen.
        with patch("urllib.request.urlopen", return_value=self._mock_release("v9.9.9")):
            st2 = maintenance.check_update()
        self.assertEqual(st2["first_seen"], first_seen)

        # Offline error preserves detected update and first_seen.
        with patch("urllib.request.urlopen", side_effect=OSError("offline")):
            st3 = maintenance.check_update()
        self.assertTrue(st3["available"])
        self.assertEqual(st3["first_seen"], first_seen)
        self.assertIn("offline", st3["error"])

        # Simulate 25 hours elapsed: regular API returns 426, exempt endpoints keep working.
        saved = get_setting("update_status")
        saved["first_seen"] = time.time() - 25 * 3600
        set_setting("update_status", saved)

        r = self.alice.get("/api/files")
        self.assertEqual(r.status_code, 426)
        self.assertEqual(r.json()["code"], "update_required")
        self.assertEqual(self.alice.get("/health").status_code, 200)
        self.assertTrue(self.alice.get("/api/bootstrap").json()["update"]["expired"])
        self.assertEqual(self.admin.get("/api/admin/stats").status_code, 200)

        # Disabling enforce_update_grace lifts the block.
        orig = settings.CD.get("enforce_update_grace", True)
        settings.CD["enforce_update_grace"] = False
        try:
            self.assertEqual(self.alice.get("/api/files").status_code, 200)
        finally:
            settings.CD["enforce_update_grace"] = orig

        # Once caught up to current version, indicator and expiry clear immediately.
        saved["latest"] = maintenance.version()
        set_setting("update_status", saved)
        self.assertFalse(maintenance.update_state()["available"])
        self.assertFalse(maintenance.update_state()["expired"])
        self.assertEqual(self.alice.get("/api/files").status_code, 200)


class NewFeaturesTests(Base):
    def test_folder_download_as_zip(self):
        import io, zipfile
        folder = self.folder(self.alice, "Vacation")
        sub = self.folder(self.alice, "Day1", parent=folder["id"])
        self.upload(self.alice, "notes.txt", b"hello zip", parent=folder["id"])
        self.upload(self.alice, "photo.txt", b"sunset", parent=sub["id"])
        r = self.alice.get(f"/api/files/{folder['id']}/content")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/zip")
        data = b"".join(r.streaming_content) if r.streaming else r.content
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            self.assertIn("Vacation/notes.txt", names)
            self.assertIn("Vacation/Day1/photo.txt", names)
            self.assertEqual(zf.read("Vacation/notes.txt"), b"hello zip")
            self.assertEqual(zf.read("Vacation/Day1/photo.txt"), b"sunset")

    def test_share_time_limit_expires_access(self):
        from .models import Share
        item = self.upload(self.alice, "secret.txt", b"top-secret")
        res = self.post(self.alice, f"/api/files/{item['id']}/shares",
                        {"username": "bob", "perms": ["view", "download"], "days": 7})
        self.assertIsNotNone(res["users"][0]["expires"])
        self.assertIn("expires in", res["users"][0]["expires_in"])
        self.assertEqual(self.read(self.bob, item), b"top-secret")
        Share.objects.filter(node_id=item["id"]).update(expires=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.bob.get(f"/api/files/{item['id']}/content").status_code, 404)

    def test_link_download_limit_and_expiry_text(self):
        item = self.upload(self.alice, "once.txt", b"limited-data")
        url = self.post(self.alice, f"/api/files/{item['id']}/link",
                        {"days": 2, "download": True, "max_downloads": 2})["url"]
        token = url.rsplit("/", 1)[-1]
        page = Client().get(f"/s/{token}")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "expires in 2 days")
        self.assertContains(page, "2 downloads left")
        self.assertEqual(Client().get(f"/s/{token}?get=1").status_code, 200)
        self.assertEqual(Client().get(f"/s/{token}?get=1").status_code, 200)
        self.assertEqual(Client().get(f"/s/{token}?get=1").status_code, 404)
        self.assertEqual(Client().get(f"/s/{token}").status_code, 404)

    def test_admin_qr_endpoint_returns_svg(self):
        r = self.admin.get("/api/admin/qr")
        self.assertEqual(r.status_code, 200)
        self.assertIn("image/svg+xml", r["Content-Type"])
        self.assertIn(b"<svg", r.content)
        self.assertEqual(self.alice.get("/api/admin/qr").status_code, 403)
        s = self.admin.get("/api/admin/stats").json()
        self.assertTrue(s["lan_url"].startswith("http"))

    def test_image_thumbnail_headers(self):
        item = self.upload(self.alice, "pic.png", b"\x89PNG\r\n\x1a\nfake")
        r = self.alice.get(f"/api/files/{item['id']}/content?inline=1&thumb=1")
        self.assertEqual(r.status_code, 200)
        self.assertIn("max-age=3600", r["Cache-Control"])

    def test_gallery_and_music_views(self):
        self.upload(self.alice, "sunset.jpg", b"jpg-bytes")
        self.upload(self.alice, "clip.mp4", b"mp4-bytes")
        self.upload(self.alice, "song.mp3", b"mp3-bytes")
        self.upload(self.alice, "doc.txt", b"text-bytes")
        gal = [i["name"] for i in self.alice.get("/api/files?view=gallery").json()["items"]]
        self.assertEqual(set(gal), {"sunset.jpg", "clip.mp4"})
        mus = [i["name"] for i in self.alice.get("/api/files?view=music").json()["items"]]
        self.assertEqual(mus, ["song.mp3"])

    def test_duplicate_finder_and_storage_cleanup(self):
        self.upload(self.alice, "dup1.bin", b"A" * 500)
        self.upload(self.alice, "dup2.bin", b"A" * 500)
        self.upload(self.alice, "big.bin", b"B" * 1200)
        rep = self.alice.get("/api/storage/report").json()
        self.assertEqual(rep["reclaimable"], 500)
        self.assertEqual(len(rep["duplicate_groups"]), 1)
        self.assertEqual(rep["biggest"][0]["name"], "big.bin")
        cleaned = self.post(self.alice, "/api/storage/cleanup", {"action": "dedupe"})
        self.assertEqual(cleaned["removed"], 1)
        self.assertEqual(cleaned["freed_bytes"], 500)
        emptied = self.post(self.alice, "/api/storage/cleanup", {"action": "empty_trash"})
        self.assertEqual(emptied["removed"], 1)
        self.assertEqual(emptied["freed_bytes"], 500)
        self.assertEqual(self.alice.get("/api/storage/report").json()["reclaimable"], 0)

    def test_phone_auto_upload_check_skips_existing(self):
        first = self.post(self.alice, "/api/uploads/auto-check", {"items": [{"name": "IMG_001.jpg", "size": 9}]})
        self.assertEqual(first["missing"], [0])
        self.assertEqual(first["skipped"], 0)
        self.upload(self.alice, "IMG_001.jpg", b"123456789", parent=first["folder_id"])
        second = self.post(self.alice, "/api/uploads/auto-check", {
            "items": [{"name": "IMG_001.jpg", "size": 9}, {"name": "IMG_002.jpg", "size": 4}]
        })
        self.assertEqual(second["missing"], [1])
        self.assertEqual(second["skipped"], 1)

    def test_auto_sorter_single_storage_virtual_folders(self):
        root = self.alice.get("/api/files?view=drive").json()["items"]
        images_folder = next(i for i in root if i["dir"] and i["name"] == "Images")
        self.assertTrue(images_folder["smart"])
        trip = self.folder(self.alice, "Trip")
        img = self.upload(self.alice, "beach.jpg", b"img-bytes-1234", parent=trip["id"])
        # File appears inside its uploaded folder 'Trip'
        trip_items = self.alice.get(f"/api/files?view=drive&parent={trip['id']}").json()["items"]
        self.assertEqual([i["name"] for i in trip_items], ["beach.jpg"])
        # Same single file automatically appears in 'Images' as a virtual entry (no duplicate storage)
        img_res = self.alice.get(f"/api/files?view=drive&parent={images_folder['id']}").json()
        self.assertTrue(img_res["smart_view"])
        match = next(i for i in img_res["items"] if i["id"] == img["id"])
        self.assertTrue(match["virtual"])
        self.assertEqual(match["source_folder"], "Trip")
        self.assertEqual(img_res["used"], len(b"img-bytes-1234"))
        # Category filter chip also returns the same file
        filtered = self.alice.get("/api/files?view=drive&category=image").json()["items"]
        self.assertEqual([i["id"] for i in filtered], [img["id"]])

    def test_custom_animated_404_page(self):
        r = Client().get("/does-not-exist")
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, "ui-tv-wrapper", status_code=404)
        self.assertContains(r, "NOT FOUND", status_code=404)

    def test_admin_ai_settings_and_any_question_reply(self):
        from unittest.mock import patch
        from . import ai
        from .models import Message, Ticket
        s = self.post(self.admin, "/api/admin/settings", {
            "ai_enabled": True,
            "ai_provider": "ollama",
            "ai_url": "http://127.0.0.1:11434",
            "ai_model": "llama3.2",
            "ai_any_question": True,
        })
        self.assertEqual(s["ai_provider"], "ollama")
        self.assertEqual(s["ai_model"], "llama3.2")
        self.assertTrue(s["ai_any_question"])
        t = Ticket.objects.create(user=self.alice.get("/api/auth/profile").wsgi_request.user,
                                  category="Other", subject="zzz qqq", status="open")
        Message.objects.create(ticket=t, author="user", body="Tell me a joke about clouds.")
        with patch.object(ai, "resolve_backend", return_value=("ollama", "http://127.0.0.1:11434", True, ["llama3.2"])), \
             patch.object(ai, "chat", return_value="Clouds never forget where they parked."):
            text, confident = ai.reply(t)
        self.assertTrue(confident)
        self.assertIn("Clouds never forget", text)
        with patch.object(ai, "resolve_backend", return_value=("ollama", "http://127.0.0.1:11434", True, ["llama3.2"])), \
             patch.object(ai, "chat", return_value="CLOUD DRIVE AI is connected."):
            res = self.post(self.admin, "/api/admin/ai/test", {"ai_provider": "ollama"})
        self.assertTrue(res["online"])
        self.assertIn("connected", res["reply"])

    def test_shared_smart_folder_link_includes_auto_sorted_files(self):
        root = self.alice.get("/api/files?view=drive").json()["items"]
        docs = next(i for i in root if i["dir"] and i["name"] == "Documents")
        pdf = self.upload(self.alice, "report.pdf", b"%PDF-1.4 sample")
        url = self.post(self.alice, f"/api/files/{docs['id']}/link", {"days": 7, "download": True})["url"]
        token = url.rsplit("/", 1)[-1]
        page = Client().get(f"/s/{token}")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "report.pdf")
        dl = Client().get(f"/s/{token}/{pdf['id']}?get=1")
        self.assertEqual(dl.status_code, 200)
        self.assertEqual(b"".join(dl.streaming_content) if dl.streaming else dl.content, b"%PDF-1.4 sample")
