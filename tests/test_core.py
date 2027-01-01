import os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_tmp = tempfile.mkdtemp(); os.environ["XDBRIDGE_HOME"] = _tmp
from core.config import Config, save
from core import safety, logger, backup, executor, pair, pending as _pending
def approve(pid, cfg):
    # Test helper simulating the user handing Muse the one-time local code.
    return executor.approve_pending(pid, cfg, token=_pending.read_local_token(pid))

class CoreTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), language="zh"); save(self.cfg)
    def test_allowlist_echo(self):
        self.assertEqual(safety.check("echo ok", self.cfg).action, "allow")
        self.assertTrue(executor.run("echo ok", self.cfg)["ok"])
    def test_dangerous_blocked_without_approval(self):
        r = executor.run("rm -rf x", self.cfg)
        self.assertFalse(r["ok"]); self.assertEqual(r["decision"], "approval")
    def test_catastrophic_blocked_even_approved(self):
        self.assertEqual(safety.check("rm -rf /", self.cfg, approved=True).action, "block")
    def test_path_escape_needs_approval(self):
        self.assertEqual(safety.check("cat /etc/passwd", self.cfg).action, "approval")
    def test_sudo_needs_unlock(self):
        self.assertEqual(safety.check("sudo apt update", self.cfg, approved=True).action, "approval")
    def test_hash_chain(self):
        logger.append({"command": "echo ok", "result": "ok"})
        ok, _ = logger.verify(); self.assertTrue(ok)
    def test_backup_restore(self):
        f = self.ws / "a.txt"; f.write_text("v1")
        meta = backup.backup_before(f); f.write_text("v2")
        backup.restore(meta["backup"]); self.assertEqual(f.read_text(), "v1")
    def test_pair_once(self):
        code = pair.new_code(); self.assertTrue(pair.verify(code)); self.assertFalse(pair.verify(code))

class NewFeaturesTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
    def test_system_info_fields(self):
        from core.config import system_info
        info = system_info()
        self.assertTrue(info["hostname"]); self.assertIn("os_name", info); self.assertIn("os_version", info)
    def test_assistant_name_in_human(self):
        d = safety.check("rm -rf x", self.cfg)
        self.assertIn("小豆 想删除", d.human); self.assertNotIn("Muse 想", d.human)
        self.assertEqual(Config().assistant_name, "Muse")  # open-source default must not hardcode a personal assistant name
    def test_pending_approve_reject(self):
        from core import pending
        r1 = executor.run("touch pending-a.txt", self.cfg)
        r2 = executor.run("touch pending-b.txt", self.cfg)
        self.assertIn("pending_id", r1); self.assertIn("pending_id", r2)
        ids = [x["id"] for x in pending.list_pending()]
        self.assertIn(r1["pending_id"], ids); self.assertIn(r2["pending_id"], ids)
        ok = approve(r1["pending_id"], self.cfg)
        self.assertTrue(ok["ok"]); self.assertTrue((self.ws / "pending-a.txt").exists())
        self.assertTrue(executor.reject_pending(r2["pending_id"])["ok"])
        self.assertFalse((self.ws / "pending-b.txt").exists())
        self.assertNotIn(r1["pending_id"], [x["id"] for x in pending.list_pending()])
    def test_unlock_tiers(self):
        from unittest import mock
        from core.cli import main
        self.assertEqual(main(["unlock", "--minutes", "10"]), 2)  # tier rejected
        with mock.patch.object(sys.stdin, "isatty", return_value=True):
            with mock.patch.object(executor, "sudo_credential_cached", return_value=False):
                self.assertEqual(main(["unlock", "--minutes", "15", "--local-auth"]), 2)  # flag proves nothing
            with mock.patch.object(executor, "sudo_credential_cached", return_value=True):
                self.assertEqual(main(["unlock", "--minutes", "15"]), 0)
        main(["lock"])
    def test_log_permissions_and_encryption(self):
        import stat
        from core.config import log_dir, encrypted_log_path, log_key_path
        logger.append({"command": "echo secret-test", "result": "ok"})
        self.assertEqual(stat.S_IMODE(log_dir().stat().st_mode), 0o700)
        if logger.crypto_available():
            self.assertTrue(logger.is_encrypted())
            self.assertTrue(encrypted_log_path().exists())
            self.assertEqual(stat.S_IMODE(encrypted_log_path().stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(log_key_path().stat().st_mode), 0o600)
            self.assertNotIn("secret-test", encrypted_log_path().read_text())
            self.assertTrue(any("secret-test" in str(e) for e in logger.read_all()))
        else:
            self.skipTest("no cryptography in this environment: encrypted round-trip is verified on Kali; here only the plaintext fallback + permissions are checked")
        ok, _ = logger.verify(); self.assertTrue(ok)

class LanguageActivityTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
    def test_detect_language(self):
        from core.i18n import detect_language
        self.assertEqual(detect_language({"LANG": "zh_CN.UTF-8"}), "zh")
        self.assertEqual(detect_language({"LC_ALL": "zh_TW.UTF-8", "LANG": "en_US.UTF-8"}), "zh")
        self.assertEqual(detect_language({"LANG": "en_US.UTF-8"}), "en")
        self.assertEqual(detect_language({}), "en")
    def test_init_language_override_and_status(self):
        import io, json, contextlib
        from core.cli import main
        from core.config import load
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["init", "--language", "en"]), 0)
        self.assertEqual(load().language, "en")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["status"])
        st = json.loads(out.getvalue())
        self.assertEqual(st["language"], "en"); self.assertIn("activity", st)
        with contextlib.redirect_stdout(io.StringIO()):
            main(["init", "--language", "zh"])
        self.assertEqual(load().language, "zh")
    def test_english_human_and_reason(self):
        cfg_en = Config(workspace=str(self.ws), assistant_name="小豆", language="en")
        d = safety.check("rm -rf x", cfg_en)
        self.assertIn("小豆 wants to delete", d.human)  # the name is not translated
        self.assertIn("Read-only by default", d.reason)
        d2 = safety.check("echo ok", cfg_en)
        self.assertIn("view information (read-only)", d2.human)
        self.assertEqual(d2.reason, "Allowlisted read-only command")
    def test_activity_flow(self):
        from core import activity, pending
        for x in list(pending.list_pending()):
            pending.remove(x["id"])
        r = executor.run("touch activity-a.txt", self.cfg)
        act = activity.get_activity()
        self.assertEqual(act["status"], "waiting_approval")
        self.assertIn("touch activity-a.txt", act["task_human"])
        self.assertTrue(act["started_at"])
        ok = approve(r["pending_id"], self.cfg)
        self.assertTrue(ok["ok"])
        act = activity.get_activity()
        self.assertEqual(act["status"], "idle")
        self.assertEqual(act["last_completed"]["result"], "ok")
        self.assertTrue(act["last_completed"]["finished_at"])
        executor.run("echo ok", self.cfg)
        act = activity.get_activity()
        self.assertEqual(act["status"], "idle")
        self.assertEqual(act["last_completed"]["command"], "echo ok")
    def test_activity_cli(self):
        import io, json, contextlib
        from core.cli import main
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["activity"]), 0)
        data = json.loads(out.getvalue())
        self.assertIn(data["status"], ("idle", "running", "waiting_approval"))
        self.assertIn("小豆", data["label"]); self.assertEqual(data["language"], "zh")

class SetWorkspaceTest(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        patcher = mock.patch.object(sys.stdin, "isatty", return_value=True)
        patcher.start(); self.addCleanup(patcher.stop)
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
    def test_set_workspace_creates_and_persists(self):
        import io, json, contextlib
        from core.cli import main
        from core.config import load
        new_ws = Path(_tmp) / "new-ws"
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["set-workspace", str(new_ws)]), 0)
        data = json.loads(out.getvalue())
        self.assertTrue(data["ok"]); self.assertTrue(data["created"])
        self.assertEqual(data["workspace"], str(new_ws.resolve()))
        self.assertEqual(data["previous_workspace"], str(self.ws))
        self.assertTrue(new_ws.is_dir())
        self.assertEqual(load().workspace, str(new_ws.resolve()))  # written back to config
        # status reflects the new value
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["status"]), 0)
        self.assertEqual(json.loads(out.getvalue())["workspace"], str(new_ws.resolve()))
        # logged
        entries = [e for e in logger.read_all() if e.get("decision") == "set_workspace"]
        self.assertTrue(entries); self.assertIn(str(new_ws.resolve()), entries[-1]["human"])
        # change back to the original directory (exists, created=False)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["set-workspace", str(self.ws)]), 0)
        self.assertFalse(json.loads(out.getvalue())["created"])
    def test_set_workspace_rejects_relative_and_file(self):
        import io, contextlib
        from core.cli import main
        from core.config import load
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main(["set-workspace", "relative/path"]), 2)
        self.assertIn("绝对路径", err.getvalue())
        f = Path(_tmp) / "a-file.txt"; f.write_text("x")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main(["set-workspace", str(f)]), 2)
        self.assertIn("不是文件夹", err.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main(["set-workspace", "/"]), 2)
        self.assertEqual(load().workspace, str(self.ws))  # failure leaves config unchanged

class PasswordHardRuleTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
    def test_plaintext_password_blocked_and_redacted(self):
        for cmd in ["echo fakepass123 | sudo -S apt update",
                    "mysql --password=fakepass123 -e 'select 1'",
                    "sshpass -p fakepass123 ssh user@host",
                    "PGPASSWORD=fakepass123 psql -c 'select 1'"]:
            d = safety.check(cmd, self.cfg, approved=True, unlock_active=True)
            self.assertEqual(d.action, "block", cmd)
            self.assertIn("明文密码", d.reason)
            self.assertNotIn("fakepass123", d.human)
            r = executor.run(cmd, self.cfg)  # blocked outright, never reaches pending
            self.assertFalse(r["ok"]); self.assertNotIn("fakepass123", r["command"])
        entries = logger.read_all()
        self.assertTrue(any(e.get("decision") == "block" for e in entries))
        self.assertNotIn("fakepass123", str(entries))  # logs must never contain a plaintext password
    def test_normal_sudo_not_password_blocked(self):
        d = safety.check("sudo apt update", self.cfg)
        self.assertEqual(d.action, "approval")  # goes through unlock + approval, not the password block

class HealthTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
        from core.config import load_state, save_state
        s = load_state(); s.pop("health", None); save_state(s)
    def _runner(self, online=True):
        import json as _json
        def run(args):
            if args[:2] == ["tailscale", "status"]:
                state = "Running" if online else "Stopped"
                ips = ["100.1.2.3"] if online else []
                return 0, _json.dumps({"BackendState": state, "Self": {"TailscaleIPs": ips}}), ""
            if args[:2] == ["systemctl", "is-active"]:
                return (0, "active", "") if args[2] == "ssh" else (3, "inactive", "")
            return 1, "", "unknown"
        return run
    def test_proxy_detect_and_mask(self):
        from core import health
        p = health.detect_proxy({"https_proxy": "http://user:secret@127.0.0.1:7890", "ALL_PROXY": "socks5://127.0.0.1:7891"})
        self.assertTrue(p["proxy_detected"]); self.assertNotIn("secret", str(p["proxy_vars"]))
        self.assertFalse(health.detect_proxy({})["proxy_detected"])
    def test_health_structure_and_proxy_change(self):
        from core import health
        h1 = health.check_health(cfg=self.cfg, env={}, runner=self._runner(True))
        for k in ("tailscale_online", "ssh_active", "proxy_detected", "proxy_changed", "healing", "last_check", "message"):
            self.assertIn(k, h1)
        self.assertTrue(h1["tailscale_online"]); self.assertFalse(h1["proxy_changed"])
        h2 = health.check_health(cfg=self.cfg, env={"https_proxy": "http://127.0.0.1:7890"}, runner=self._runner(True))
        self.assertTrue(h2["proxy_detected"]); self.assertTrue(h2["proxy_changed"])
        self.assertIn("代理", h2["message"])
    def test_heal_not_needed_when_healthy(self):
        from core import health
        calls = []
        base = self._runner(True)
        def run(args): calls.append(args); return base(args)
        r = health.heal(cfg=self.cfg, env={}, runner=run)
        self.assertEqual(r["healing"], "not_needed")
        self.assertFalse(any("restart" in " ".join(c) for c in calls))  # no needless restarts when healthy
    def test_heal_needs_user_when_no_passwordless_fix(self):
        from core import health
        r = health.heal(cfg=self.cfg, env={}, runner=self._runner(False))
        self.assertEqual(r["healing"], "needs_user"); self.assertTrue(r["needs_password"])
        self.assertIn("亲手", r["message"])
    def test_watch_logs_change(self):
        from core import health
        out = []
        health.watch(interval=5, iterations=1, cfg=self.cfg, env={}, runner=self._runner(True),
                     sleep=lambda s: None, emit=lambda *a, **k: out.append(a[0]))
        self.assertEqual(len(out), 1); self.assertIn("tailscale_online", out[0])

class LogRotationTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        save(Config(workspace=str(self.ws), language="zh"))
        os.environ["XDBRIDGE_LOG_MAX_ENTRIES"] = "5"
        os.environ["XDBRIDGE_LOG_MAX_BYTES"] = str(10 * 1024 * 1024)
    def tearDown(self):
        os.environ.pop("XDBRIDGE_LOG_MAX_ENTRIES", None)
        os.environ.pop("XDBRIDGE_LOG_MAX_BYTES", None)
    def test_rotation_cross_file_chain_and_pagination(self):
        before = logger.count_entries()
        archives_before = len(logger.archive_paths())
        for i in range(12):
            logger.append({"command": f"echo rot-{i}", "result": "ok"})
        self.assertEqual(logger.count_entries(), before + 12)
        self.assertGreater(len(logger.archive_paths()), archives_before)
        for p in logger.archive_paths():
            self.assertRegex(p.name, r"^audit-\d{8}-\d{6}(-\d+)?\.jsonl(\.enc)?$")
            self.assertEqual(oct(p.stat().st_mode)[-3:], "600")
        ok, msg = logger.verify(); self.assertTrue(ok, msg)  # hash chain across files
        page1 = logger.read_page(limit=5, offset=0)
        page2 = logger.read_page(limit=5, offset=5)
        self.assertEqual([e["command"] for e in page1],
                         [f"echo rot-{i}" for i in range(7, 12)])
        self.assertEqual([e["command"] for e in page2],
                         [f"echo rot-{i}" for i in range(2, 7)])
        st = logger.stats()
        self.assertEqual(st["log_entries"], before + 12)
        self.assertGreaterEqual(st["log_archives"], 1)
    def test_size_rotation(self):
        os.environ["XDBRIDGE_LOG_MAX_ENTRIES"] = "100000"
        os.environ["XDBRIDGE_LOG_MAX_BYTES"] = "200"
        archives_before = len(logger.archive_paths())
        for i in range(4):
            logger.append({"command": f"echo size-{i}", "result": "ok", "pad": "x" * 100})
        self.assertGreater(len(logger.archive_paths()), archives_before)
        ok, msg = logger.verify(); self.assertTrue(ok, msg)

class SyncExportTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
        from core import pending
        for x in list(pending.list_pending()):
            pending.remove(x["id"])
    def test_sync_structure_and_bilingual(self):
        from core import sync, pending
        executor.run("echo sync-ok", self.cfg)
        r = executor.run("touch sync-pending.txt", self.cfg)
        self.assertIn("pending_id", r)
        data = sync.export_sync(self.cfg, log_limit=10)
        for k in ("ok", "generated_at", "device", "activity", "health", "pending", "recent_logs"):
            self.assertIn(k, data)
        dev = data["device"]
        for k in ("hostname", "os_name", "os_version", "assistant_name", "language",
                  "workspace", "read_only", "paired", "unlock_active", "online"):
            self.assertIn(k, dev)
        self.assertEqual(dev["assistant_name"], "小豆")
        act = data["activity"]
        self.assertEqual(act["status"], "waiting_approval")  # panel enum
        self.assertEqual(act["core_status"], "waiting_approval")
        self.assertIn("touch sync-pending.txt", act["task_zh"])
        self.assertIn("create a file", act["task_en"])
        self.assertEqual(act["pending_count"], 1)
        pend = data["pending"]
        self.assertEqual(len(pend), 1)
        self.assertEqual(pend[0]["id"], r["pending_id"])
        self.assertIn("小豆 想新建", pend[0]["human_zh"])
        self.assertIn("小豆 wants to create", pend[0]["human_en"])
        self.assertIn("逐条审批", pend[0]["reason_zh"])
        self.assertIn("per-command approval", pend[0]["reason_en"])
        logs = data["recent_logs"]
        self.assertTrue(any(e["command"] == "echo sync-ok" for e in logs))
        echo_entry = [e for e in logs if e["command"] == "echo sync-ok"][-1]
        self.assertIn("查看信息", echo_entry["human_zh"])
        self.assertIn("view information", echo_entry["human_en"])
        h = data["health"]
        for k in ("tailscale_online", "ssh_active", "proxy_detected", "proxy_changed",
                  "healing", "last_check", "message_zh", "message_en"):
            self.assertIn(k, h)
        executor.reject_pending(r["pending_id"])
        data2 = sync.export_sync(self.cfg)
        self.assertEqual(data2["pending"], [])
        self.assertEqual(data2["activity"]["status"], "idle")
        self.assertEqual(data2["activity"]["recent_completed"]["result"], "user_rejected")
    def test_sync_cli(self):
        import io, json, contextlib
        from core.cli import main
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["sync", "--limit", "5"]), 0)
        data = json.loads(out.getvalue())
        self.assertTrue(data["ok"]); self.assertLessEqual(len(data["recent_logs"]), 5)

class ReadOnlyToggleTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
        from core import pending
        for x in list(pending.list_pending()): pending.remove(x["id"])
    def test_toggle_off_allows_ordinary_write_but_not_dangerous(self):
        import io, json, contextlib
        from unittest import mock
        patcher = mock.patch.object(sys.stdin, "isatty", return_value=True)
        patcher.start(); self.addCleanup(patcher.stop)
        from core.cli import main
        from core.config import load
        from core import sync
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["set-readonly", "off"]), 0)
        data = json.loads(out.getvalue())
        self.assertFalse(data["read_only"]); self.assertTrue(data["previous_read_only"])
        self.assertFalse(load().read_only)
        cfg = load()
        r = executor.run("touch readonly-off.txt", cfg)
        self.assertTrue(r["ok"], r); self.assertTrue((self.ws / "readonly-off.txt").exists())
        self.assertEqual(safety.check("rm -rf x", cfg).action, "approval")
        self.assertEqual(safety.check("rm -rf /", cfg, approved=True).action, "block")
        self.assertEqual(safety.check("echo fakepass123 | sudo -S apt update", cfg).action, "block")
        self.assertEqual(safety.check("touch /tmp/outside.txt", cfg).action, "approval")
        out = io.StringIO()
        with contextlib.redirect_stdout(out): main(["status"])
        self.assertFalse(json.loads(out.getvalue())["read_only"])
        self.assertFalse(sync.export_sync(cfg)["device"]["read_only"])
        self.assertTrue(any(e.get("decision") == "set_readonly" for e in logger.read_all()))
    def test_toggle_on_restores_approval(self):
        import io, contextlib
        from core.cli import main
        from core.config import load
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["set-readonly", "on"]), 0)
        self.assertTrue(load().read_only)
        r = executor.run("touch readonly-on.txt", load())
        self.assertFalse(r["ok"]); self.assertEqual(r["decision"], "approval"); self.assertIn("pending_id", r)
        self.assertFalse((self.ws / "readonly-on.txt").exists())
        executor.reject_pending(r["pending_id"])

class GptReviewFixTest(unittest.TestCase):
    """XB-01/02/03/04/05/08 regression tests."""
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
        from core import pending
        for x in pending.list_all(): pending.remove(x["id"])
    def test_xb03_path_argv0_rejected(self):
        for cmd in ("./ls", "/tmp/echo hi", "FOO=bar ls", "../bin/cat x"):
            self.assertEqual(safety.check(cmd, self.cfg).action, "block", cmd)
    def test_xb03_trusted_resolution_and_clean_env(self):
        d = safety.check("echo ok", self.cfg)
        self.assertTrue(d.argv[0].startswith("/")); self.assertIn(os.path.dirname(d.argv[0]), safety.TRUSTED_DIRS)
        env = safety.clean_env({"PATH": "/tmp/evil", "LD_PRELOAD": "/tmp/x.so", "PYTHONPATH": "/tmp", "HOME": "/home/u"})
        self.assertEqual(env["PATH"], safety.TRUSTED_PATH)
        self.assertNotIn("LD_PRELOAD", env); self.assertNotIn("PYTHONPATH", env)
        # planted same-name binary in workspace is never executed
        evil = self.ws / "echo"; evil.write_text("#!/bin/sh\necho PWNED\n"); evil.chmod(0o755)
        r = executor.run("echo ok", self.cfg)
        self.assertEqual(r["stdout"].strip(), "ok"); evil.unlink()
    def test_ubuntu_rust_coreutils_symlink_allowed(self):
        # Ubuntu 26.04: /usr/bin/echo -> ../lib/cargo/bin/coreutils/echo
        from unittest import mock
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            td = Path(td); bindir = td/"usr"/"bin"; libdir = td/"usr"/"lib"/"cargo"/"bin"/"coreutils"
            bindir.mkdir(parents=True); libdir.mkdir(parents=True)
            real = libdir/"echo"; real.write_text("#!/bin/sh\necho hi\n"); real.chmod(0o755)
            (bindir/"echo").symlink_to(real)
            evil = td/"evil"; evil.write_text("#!/bin/sh\necho PWNED\n"); evil.chmod(0o755)
            (bindir/"ls").symlink_to(evil)
            with mock.patch.object(safety, "TRUSTED_DIRS", (str(bindir),)), \
                 mock.patch.object(safety, "TRUSTED_PATH", str(bindir)), \
                 mock.patch.object(safety, "SYSTEM_TARGET_DIRS", (str(td/"usr"/"lib"),)), \
                 mock.patch.object(safety, "_is_system_owned", return_value=True):
                self.assertEqual(safety.resolve_command("echo"), str(bindir/"echo"))
                self.assertIsNone(safety.resolve_command("ls"))  # escape to non-system target refused
    def test_xb01_sudo_credential_missing_fast_fail(self):
        from unittest import mock
        import time as _t
        from core.config import load_state, save_state
        s = load_state(); s["unlock_until"] = _t.time() + 900; save_state(s)
        with mock.patch.object(executor, "sudo_credential_cached", return_value=False):
            r0 = executor.run("sudo apt update", self.cfg)
            r = approve(r0["pending_id"], self.cfg)
        self.assertFalse(r["ok"]); self.assertEqual(r["error_code"], "sudo_credential_missing")
        self.assertIn("sudo -v", r["stderr"])
        executor.lock(); self.assertFalse(executor.unlock_active())
    def test_xb02_auto_backup_before_overwrite_and_delete(self):
        f = self.ws / "victim.txt"; f.write_text("important")
        r = approve(executor.run("rm victim.txt", self.cfg)["pending_id"], self.cfg)
        self.assertTrue(r["ok"]); self.assertFalse(f.exists()); self.assertEqual(len(r["backups"]), 1)
        backup.restore(r["backups"][0]["backup"], workspace=self.ws)
        self.assertEqual(f.read_text(), "important")
        g = self.ws / "src.txt"; g.write_text("new")
        r2 = approve(executor.run("cp src.txt victim.txt", self.cfg)["pending_id"], self.cfg)
        self.assertEqual(len(r2["backups"]), 1)  # dest backed up before overwrite
    def test_xb08_restore_traversal_and_symlink_refused(self):
        import json as _json
        from core.config import backup_dir
        f = self.ws / "a2.txt"; f.write_text("v1")
        meta = backup.backup_before(f)
        mf = Path(meta["backup"] + ".json"); orig = mf.read_text()
        tampered = _json.loads(orig); tampered["original"] = "/etc/cron.d/evil"
        mf.write_text(_json.dumps(tampered))
        with self.assertRaises(PermissionError): backup.restore(meta["backup"], workspace=self.ws)
        mf.write_text(orig)
        with self.assertRaises(PermissionError): backup.restore("/etc/passwd", workspace=self.ws)
        link = self.ws / "link.txt"
        if link.exists() or link.is_symlink(): link.unlink()
        link.symlink_to("/etc/passwd")
        tampered = _json.loads(orig); tampered["original"] = str(link)
        mf.write_text(_json.dumps(tampered))
        with self.assertRaises(PermissionError): backup.restore(meta["backup"], workspace=self.ws)
        mf.write_text(orig); link.unlink()
    def test_xb04_xb05_pending_state_machine_and_concurrency(self):
        from core import pending
        import threading
        ids = []
        def add(i): ids.append(pending.add(f"touch c{i}.txt", "h", "r")["id"])
        ts = [threading.Thread(target=add, args=(i,)) for i in range(20)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(len(pending.list_pending()), 20)  # no lost updates under lock
        pid = ids[0]
        with self.assertRaises(ValueError): pending.transition(pid, "succeeded")
        r = approve(pid, self.cfg)
        self.assertTrue(r["ok"])
        item = pending.get(pid)
        self.assertEqual(item["status"], "succeeded")
        self.assertEqual([h["status"] for h in item["history"]],
                         ["pending", "approved", "running", "succeeded"])
        self.assertNotIn(pid, [x["id"] for x in pending.list_pending()])
        r2 = executor.reject_pending(ids[1])
        self.assertTrue(r2["ok"]); self.assertEqual(pending.get(ids[1])["status"], "rejected")

class AuditFixTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), language="zh"); save(self.cfg)
    def test_approved_unknown_command_fails_gracefully(self):
        r = approve(executor.run("xdbridge-no-such-cmd-xyz --help", self.cfg)["pending_id"], self.cfg)
        self.assertFalse(r["ok"]); self.assertEqual(r.get("error_code"), "exec_failed")
    def test_logger_concurrent_append_chain_intact(self):
        import threading
        def add(i): logger.append({"command": f"echo c{i}", "result": "ok"})
        ts = [threading.Thread(target=add, args=(i,)) for i in range(20)]
        [t.start() for t in ts]; [t.join() for t in ts]
        ok, msg = logger.verify(); self.assertTrue(ok, msg)

class Round2FixTest(unittest.TestCase):
    """Second code-review round: batches 2-6 regression tests."""
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
        from core import pending
        for x in pending.list_all(): pending.remove(x["id"])
    def test_env_printenv_not_allowlisted(self):
        for cmd in ("env", "printenv", "env HOME"):
            self.assertNotIn(cmd.split()[0], safety.ALLOWLIST)
            self.assertEqual(safety.check(cmd, self.cfg).action, "approval", cmd)
    def test_unlock_requires_real_sudo_credential(self):
        from unittest import mock
        with mock.patch.object(executor, "sudo_credential_cached", return_value=False):
            r = executor.unlock(15, self.cfg)
            self.assertFalse(r["ok"]); self.assertEqual(r["error_code"], "sudo_credential_missing")
            self.assertFalse(executor.unlock_active())
        with mock.patch.object(executor, "sudo_credential_cached", return_value=True):
            self.assertTrue(executor.unlock(15, self.cfg)["ok"])
            self.assertTrue(executor.unlock_active())
        executor.lock()
    def test_approval_cannot_be_forged_or_reused(self):
        # No pending id -> dangerous command only queues, never runs.
        r = executor.run("touch forged.txt", self.cfg)
        self.assertEqual(r["decision"], "approval"); self.assertFalse((self.ws / "forged.txt").exists())
        # A pending id bound to another command does not authorize this one.
        r2 = executor.run("touch other.txt", self.cfg, _approved_pending_id=r["pending_id"])
        self.assertEqual(r2["decision"], "approval"); self.assertFalse((self.ws / "other.txt").exists())
        # CLI has no --approve flag anymore.
        from core.cli import main
        with self.assertRaises(SystemExit):
            main(["run", "touch x.txt", "--approve"])
    def test_corrupt_files_quarantined_not_silent(self):
        from core import pending
        from core.config import pending_path, state_path, config_path, load_state, load, CorruptFileError
        pending_path().write_text("{broken")
        with self.assertRaises(CorruptFileError): pending.list_pending()
        self.assertTrue(list(Path(_tmp).glob("pending.json.corrupt-*")))
        self.assertEqual(pending.list_pending(), [])  # after explicit error + quarantine
        state_path().write_text("not json")
        with self.assertRaises(CorruptFileError): load_state()
        config_path().write_text("[1,2]")
        with self.assertRaises(CorruptFileError): load()
        save(self.cfg)  # restore valid config for other tests
    def test_backup_failure_blocks_edit_and_meta_task_id(self):
        from unittest import mock
        f = self.ws / "guarded.txt"; f.write_text("keep me")
        with mock.patch.object(backup, "backup_before", side_effect=OSError("disk full")):
            r0 = executor.run("rm guarded.txt", self.cfg)
            r = approve(r0["pending_id"], self.cfg)
        self.assertFalse(r["ok"]); self.assertEqual(r["error_code"], "backup_failed")
        self.assertTrue(f.exists())  # edit blocked
        meta = backup.backup_before(f, task_id="task-123")
        self.assertEqual(meta["task_id"], "task-123"); self.assertEqual(meta["result"], "ok")
    def test_serial_execution_busy(self):
        import threading, time as _t
        cfg = Config(workspace=str(self.ws), language="zh", timeout_seconds=10); save(cfg)
        # allowlisted sleep is not allowlisted; use approved pending sleep via python? use core lock directly
        results = {}
        def first():
            with executor._exec_lock() as got:
                results["first"] = got; _t.sleep(0.6)
        th = threading.Thread(target=first); th.start(); _t.sleep(0.15)
        r = executor.run("echo ok", cfg)
        self.assertFalse(r["ok"]); self.assertEqual(r["error_code"], "busy")
        th.join()
        self.assertTrue(executor.run("echo ok", cfg)["ok"])
    def test_keep_awake_unsupported_explicit(self):
        from unittest import mock
        from core import keepawake
        with mock.patch.object(keepawake.sys, "platform", "win32"):
            r = keepawake.set_keep_awake(True, self.cfg)
        self.assertFalse(r["ok"]); self.assertFalse(r["supported"])
        self.assertEqual(r["error_code"], "keep_awake_unsupported")
        self.assertTrue(keepawake.set_keep_awake(False, self.cfg)["ok"])

class Round2LeftoverTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
    def test_mcp_cannot_self_approve_without_token(self):
        r = executor.run("touch selfapprove.txt", self.cfg)
        pid = r["pending_id"]
        no = executor.approve_pending(pid, self.cfg)
        self.assertFalse(no["ok"]); self.assertEqual(no["error_code"], "approval_token_required")
        wrong = executor.approve_pending(pid, self.cfg, token="deadbeef")
        self.assertFalse(wrong["ok"]); self.assertEqual(wrong["error_code"], "approval_token_invalid")
        self.assertFalse((self.ws / "selfapprove.txt").exists())
        # token not leaked in pending listing / run result
        self.assertNotIn("approval_token_hash", str(_pending.list_pending()))
        self.assertNotIn(_pending.read_local_token(pid), str(r))
        ok = approve(pid, self.cfg)
        self.assertTrue(ok["ok"]); self.assertTrue((self.ws / "selfapprove.txt").exists())
        # single use: reuse fails
        r2 = executor.run("touch selfapprove2.txt", self.cfg)
        self.assertFalse(executor.approve_pending(r2["pending_id"], self.cfg,
                        token=_pending.read_local_token(pid) or "x")["ok"])
    def test_token_expiry_and_binding(self):
        import time as _t
        from core.config import pending_path
        import json as _j
        r = executor.run("touch bound.txt", self.cfg); pid = r["pending_id"]
        token = _pending.read_local_token(pid)
        # token bound to exact command: verify against other id fails
        r2 = executor.run("touch bound2.txt", self.cfg)
        self.assertFalse(_pending.verify_approval_token(r2["pending_id"], token)[0])
        items = _j.loads(pending_path().read_text())
        for x in items:
            if x["id"] == pid: x["approval_expires_at"] = _t.time() - 1
        pending_path().write_text(_j.dumps(items))
        self.assertEqual(_pending.verify_approval_token(pid, token), (False, "approval_token_expired"))
    def test_dir_backup_restore_and_coverage_honesty(self):
        d = self.ws / "proj"; d.mkdir(exist_ok=True); (d / "f.txt").write_text("keep")
        meta = backup.backup_before(d)
        self.assertEqual(meta["kind"], "dir")
        import shutil; shutil.rmtree(d)
        backup.restore(meta["backup"], workspace=self.ws)
        self.assertEqual((d / "f.txt").read_text(), "keep")
        cov = safety.backup_coverage(["/usr/bin/python3", "x.py"], self.ws)
        self.assertFalse(cov["covered"]); self.assertIn("NOT auto-backed-up", cov["note"])
        cov2 = safety.backup_coverage(["/usr/bin/rm", "-rf", "proj"], self.ws)
        self.assertTrue(cov2["covered"])
    def test_edit_file_covered_interface(self):
        self.cfg.read_only = True
        self.assertFalse(backup.edit_file("e.txt", "v1", self.cfg)["ok"])
        self.cfg.read_only = False
        r = backup.edit_file("e.txt", "v1", self.cfg)
        self.assertTrue(r["ok"] and r["created"])
        r2 = backup.edit_file("e.txt", "v2", self.cfg)
        self.assertTrue(r2["ok"] and r2["backup"])
        backup.restore(r2["backup"]["backup"], workspace=self.ws)
        self.assertEqual((self.ws / "e.txt").read_text(), "v1")
        self.assertFalse(backup.edit_file("/etc/passwd", "x", self.cfg)["ok"])
    def test_events_emitted_and_sync_export(self):
        from core import events, sync
        executor.run("echo events-ok", self.cfg)
        r = executor.run("touch ev-pending.txt", self.cfg)
        types = [e["type"] for e in events.read_recent(100)]
        self.assertIn("task_started", types); self.assertIn("task_completed", types)
        self.assertIn("task_waiting_approval", types); self.assertIn("task_output", types)
        snap = sync.export_sync(self.cfg)
        self.assertTrue(snap["recent_events"])
        self.assertTrue(all("task_id" in e and "ts" in e for e in snap["recent_events"]))
    def test_stop_kills_children_and_orphan_reconcile(self):
        import threading, time as _t
        self.cfg.timeout_seconds = 30
        holder = {}
        def go():
            holder["r"] = approve(executor.run(
                "bash -c 'sleep 20 & wait'", self.cfg)["pending_id"], self.cfg)
        th = threading.Thread(target=go); th.start()
        _t.sleep(1.0)
        res = executor.stop()
        self.assertTrue(res["killed_tasks"])
        th.join(timeout=10); self.assertFalse(th.is_alive())
        # orphan: fake dead task entry reconciles without killing
        from core.config import update_state
        update_state(lambda s: s.__setitem__("running_tasks",
                     {"dead1": {"pid": 999999, "command": "sleep", "proc_starttime": 1}}))
        orphans = executor.reconcile_orphans()
        self.assertEqual([o["task_id"] for o in orphans], ["dead1"])
    def test_config_concurrent_and_corrupt(self):
        import threading
        from core.config import load, config_path, CorruptFileError, update_state, load_state
        def w(i):
            c = Config(workspace=str(self.ws), language="zh", device_name=f"d{i}"); save(c)
            update_state(lambda s: s.__setitem__(f"k{i}", i))
        ts = [threading.Thread(target=w, args=(i,)) for i in range(10)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertTrue(load().workspace)
        self.assertEqual(len([k for k in load_state() if k.startswith("k")]), 10)
        config_path().write_text("{broken")
        with self.assertRaises(CorruptFileError): load()
        save(self.cfg)  # restore for other tests

class FinalReviewFixTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh")
        save(self.cfg)
        for x in _pending.list_all(): _pending.remove(x["id"])
        from core.config import update_state
        update_state(lambda s: (s.__setitem__("stopped_tasks", {}),
                                s.__setitem__("stop_requested_at", 0),
                                s.__setitem__("running_tasks", {}),
                                s.pop("running_pid", None)))

    def test_skill_requires_space_creation_and_self_check(self):
        skill = (Path(__file__).resolve().parents[1] / "skill" / "SKILL.md").read_text(encoding="utf-8")
        for phrase in ("Mandatory Space control-panel creation and self-check",
                       "Read `space/SPEC.md` in full",
                       "user's own Muse Space",
                       "Run the complete self-check",
                       "Never claim the control panel was created successfully"):
            self.assertIn(phrase, skill)

    def test_events_redact_cap_and_rotate(self):
        from core import events
        old_max = os.environ.get("XDBRIDGE_EVENTS_MAX_BYTES")
        old_archives = os.environ.get("XDBRIDGE_EVENTS_MAX_ARCHIVES")
        os.environ["XDBRIDGE_EVENTS_MAX_BYTES"] = "4096"
        os.environ["XDBRIDGE_EVENTS_MAX_ARCHIVES"] = "2"
        try:
            secret = "sk-proj-abcdefghijklmnopqrstuvwxyz123456"
            for i in range(30):
                events.emit(
                    "task_output", "redact-task", stream="stdout",
                    line=(f"i={i} api_key={secret} password=hunter2 "
                          f"Authorization: Bearer abcdefghijklmnop "
                          f"https://user:p4ss@example.invalid/x " + "x" * 700),
                    token="plain-token-value")
            files = sorted(Path(_tmp).glob("events.jsonl*"))
            self.assertLessEqual(len(files), 3)  # active + 2 archives
            blob = "\n".join(p.read_text(encoding="utf-8") for p in files
                             if p.name != "events.lock")
            for leaked in (secret, "hunter2", "abcdefghijklmnop", "p4ss",
                           "plain-token-value"):
                self.assertNotIn(leaked, blob)
            self.assertIn("[truncated]", blob)
            recent = events.read_recent(5)
            self.assertEqual(len(recent), 5)
            self.assertTrue(all(e["task_id"] == "redact-task" for e in recent))
        finally:
            if old_max is None: os.environ.pop("XDBRIDGE_EVENTS_MAX_BYTES", None)
            else: os.environ["XDBRIDGE_EVENTS_MAX_BYTES"] = old_max
            if old_archives is None: os.environ.pop("XDBRIDGE_EVENTS_MAX_ARCHIVES", None)
            else: os.environ["XDBRIDGE_EVENTS_MAX_ARCHIVES"] = old_archives

    def test_stop_final_state_is_not_overwritten_by_failed(self):
        import threading, time as _t
        from core import activity, events
        self.cfg.timeout_seconds = 30; save(self.cfg)
        pending_result = executor.run("bash -c 'sleep 20 & wait'", self.cfg)
        pid = pending_result["pending_id"]
        holder = {}
        th = threading.Thread(
            target=lambda: holder.__setitem__("r", approve(pid, self.cfg)))
        th.start(); _t.sleep(1.0)
        stopped = executor.stop()
        self.assertIn(pid, stopped["killed_tasks"])
        th.join(timeout=10); self.assertFalse(th.is_alive())
        self.assertEqual(holder["r"]["error_code"], "stopped")
        task_events = [e for e in events.read_recent(200) if e["task_id"] == pid]
        self.assertEqual(task_events[-1]["type"], "task_stopped")
        self.assertNotIn("task_failed", [e["type"] for e in task_events])
        act = activity.get_activity()
        self.assertEqual(act["status"], "idle")
        self.assertEqual(act["last_completed"]["result"], "stopped")

    def test_backup_metadata_integrity_binding(self):
        import json as _json
        f = self.ws / "integrity.txt"; f.write_text("original-v1")
        meta = backup.backup_before(f, task_id="integrity-task")
        self.assertEqual(meta["version"], 2)
        self.assertTrue(meta["sha256"]); self.assertTrue(meta["integrity"])
        listed = [x for x in backup.list_backups() if x["backup"] == meta["backup"]]
        self.assertTrue(listed and listed[0]["integrity_valid"])

        # Tampering original to another workspace file must be detected.
        other = self.ws / "integrity-other.txt"; other.write_text("do-not-overwrite")
        meta_file = Path(meta["backup"] + ".json")
        tampered = _json.loads(meta_file.read_text(encoding="utf-8"))
        tampered["original"] = str(other)
        meta_file.write_text(_json.dumps(tampered), encoding="utf-8")
        with self.assertRaises(PermissionError):
            backup.restore(meta["backup"], workspace=self.ws)
        self.assertEqual(other.read_text(), "do-not-overwrite")

        # Restoring valid metadata, then tampering backup content, also fails.
        meta_file.write_text(_json.dumps(meta), encoding="utf-8")
        Path(meta["backup"]).write_text("tampered-content")
        with self.assertRaises(PermissionError):
            backup.restore(meta["backup"], workspace=self.ws)

        # Legacy unsigned metadata is unverifiable and refused.
        legacy = {k: meta[k] for k in ("backup", "original", "ts", "task_id", "result", "kind")}
        meta_file.write_text(_json.dumps(legacy), encoding="utf-8")
        with self.assertRaises(PermissionError):
            backup.restore(meta["backup"], workspace=self.ws)

    def test_unittest_main_is_at_file_end(self):
        source = Path(__file__).read_text(encoding="utf-8")
        self.assertGreater(source.rfind('if __name__ == "__main__":'),
                           source.rfind("\nclass "))
        self.assertTrue(source.rstrip().endswith("unittest.main()"))

class ReadOnlySettingsBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
    def test_settings_writes_need_approval_when_readonly(self):
        for cmd in ["gsettings set org.gnome.desktop.interface gtk-theme Yaru-dark",
                    "gsettings reset org.gnome.desktop.interface gtk-theme",
                    "dconf write /org/gnome/desktop/interface/gtk-theme 'Yaru'",
                    "systemctl --user enable foo", "systemctl --user start foo",
                    "crontab -e", "git config user.name x", "npm config set registry x",
                    "pip config set global.index-url x", "date 010100002027", "hostname newname"]:
            self.assertEqual(safety.check(cmd, self.cfg).action, "approval", cmd)
    def test_settings_reads_allowed_when_readonly(self):
        for cmd in ["gsettings get org.gnome.desktop.interface gtk-theme",
                    "dconf read /org/gnome/desktop/interface/gtk-theme",
                    "crontab -l", "git config --get user.name", "git status",
                    "npm config get registry", "pip list", "date", "hostname"]:
            # allow if binary exists on this machine, else trusted-block; never approval-as-write
            self.assertIn(safety.check(cmd, self.cfg).action, ("allow","block"), cmd)
    def test_settings_write_allowed_when_readonly_off(self):
        self.cfg.read_only=False
        self.assertEqual(safety.check("gsettings set org.gnome.desktop.interface gtk-theme Yaru-dark", self.cfg).action, "allow")
        self.assertEqual(safety.check("systemctl --user start foo", self.cfg).action, "allow")
        self.assertEqual(safety.check("systemctl start foo", self.cfg).action, "approval")
    def test_settings_write_allowed_when_approved(self):
        self.assertEqual(safety.check("gsettings set a b c", self.cfg, approved=True).action, "allow")


class GatewayDoctorTest(unittest.TestCase):
    def test_gateway_allows_core_commands(self):
        from core.gateway import parse_original
        self.assertEqual(parse_original("~/.local/bin/xdbridge run \"echo hi\""), ["run", "echo hi"])
        self.assertEqual(parse_original("xdbridge status"), ["status"])
        self.assertEqual(parse_original("xdbridge approve abc --token xyz"), ["approve", "abc", "--token", "xyz"])
        self.assertEqual(parse_original("xdbridge stop"), ["stop"])
    def test_gateway_blocks_bypass_attempts(self):
        from core.gateway import parse_original
        for bad in ["", "bash", "sh -c id", "id", "scp -t /tmp", "sftp",
                    "xdbridge run \"echo hi\"; rm -rf ~",
                    "xdbridge status && cat /etc/passwd",
                    "xdbridge status | tee /tmp/x",
                    "xdbridge approval-code abc",
                    "xdbridge approve abc",
                    "xdbridge init", "xdbridge pair-code",
                    "env FOO=1 xdbridge status",
                    "/tmp/xdbridge status; id",
                    "xdbridge run $(id)"]:
            self.assertIsNone(parse_original(bad), bad)
    def test_doctor_statuses(self):
        from core import doctor
        with tempfile.TemporaryDirectory() as td:
            with __import__('unittest.mock',fromlist=['mock']).patch.dict(os.environ, {"XDBRIDGE_HOME": td}):
                result = doctor.diagnose()
                statuses = {c["check"]: c["status"] for c in result["checks"]}
                self.assertIn(statuses["tailscale_login"], ("ok", "warn", "not_configured"))
                self.assertIn("summary", result)
                for c in result["checks"]:
                    self.assertIn(c["status"], ("ok", "warn", "error", "not_configured"))


class PolicyAuthTest(unittest.TestCase):
    def setUp(self):
        self.ws = Path(_tmp) / "ws"; self.ws.mkdir(exist_ok=True)
        self.cfg = Config(workspace=str(self.ws), assistant_name="小豆", language="zh"); save(self.cfg)
    def _cli(self, argv):
        import io, contextlib
        from core import cli
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cli.main(argv)
        return rc, buf.getvalue()
    def test_remote_readonly_off_refused_without_code(self):
        rc, out = self._cli(["set-readonly", "off"])
        self.assertEqual(rc, 2); self.assertIn("policy_auth_required", out)
        from core.config import load
        self.assertTrue(load().read_only)
    def test_valid_code_allows_once_only(self):
        from core import policy_auth
        rc, out = self._cli(["set-readonly", "off"])
        aid = __import__("json").loads(out)["auth_id"]
        code = policy_auth.read_local_code(aid)
        rc, out = self._cli(["set-readonly", "off", "--auth-token", code])
        self.assertEqual(rc, 0)
        from core.config import load
        self.assertFalse(load().read_only)
        # reuse of the same code must fail
        self._cli(["set-readonly", "on"])
        rc, out = self._cli(["set-readonly", "off", "--auth-token", code])
        self.assertEqual(rc, 2)
    def test_expired_code_refused(self):
        from core import policy_auth
        req = policy_auth.request("set-readonly off")
        code = policy_auth.read_local_code(req["id"])
        items = policy_auth._load()
        for x in items: x["expires_at"] = 0
        policy_auth._save(items)
        ok, err, _ = policy_auth.verify("set-readonly off", code)
        self.assertFalse(ok); self.assertEqual(err, "policy_auth_expired")
    def test_forged_and_cross_action_codes_refused(self):
        from core import policy_auth
        rc, out = self._cli(["set-readonly", "off", "--auth-token", "deadbeef"])
        self.assertEqual(rc, 2)
        req = policy_auth.request("unlock 15")
        code = policy_auth.read_local_code(req["id"])
        ok, err, _ = policy_auth.verify("set-readonly off", code)
        self.assertFalse(ok)
    def test_remote_workspace_and_unlock_gated(self):
        rc, out = self._cli(["set-workspace", str(self.ws / "elsewhere")])
        self.assertEqual(rc, 2); self.assertIn("policy_auth_required", out)
        rc, out = self._cli(["unlock", "--minutes", "15"])
        self.assertEqual(rc, 2); self.assertIn("policy_auth_required", out)
    def test_readonly_on_and_local_tty_allowed(self):
        rc, out = self._cli(["set-readonly", "on"])
        self.assertEqual(rc, 0)
        from core import policy_auth
        self.assertTrue(policy_auth.authorize("set-readonly off", None, local_tty=True)["ok"])
    def test_refusal_audited(self):
        self._cli(["set-readonly", "off"])
        entries = logger.read_all()
        self.assertTrue(any(e.get("decision") == "policy_auth_refused" for e in entries))

class KeyFingerprintDoctorTest(unittest.TestCase):
    PUB = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFYJAWl6+1Ndm/m6ddLfj8iyXTJ6dmnOFq0CstqlRehl renamed-comment"
    def _audit(self, ak_lines):
        from core import keys
        with tempfile.TemporaryDirectory() as td:
            ak = Path(td) / "authorized_keys"
            ak.write_text("\n".join(ak_lines) + "\n")
            return keys.audit_authorized_keys(ak)
    def setUp(self):
        from core import keys
        keys.register(self.PUB)
    def test_comment_without_xdbridge_still_identified_unrestricted(self):
        audit = self._audit([self.PUB])
        self.assertEqual(len(audit["entries"]), 1)
        self.assertFalse(audit["entries"][0]["safe"])
    def test_wrong_forced_command_not_safe(self):
        audit = self._audit([f'restrict,command="/bin/bash" {self.PUB}'])
        self.assertFalse(audit["entries"][0]["safe"])
    def test_missing_restrict_not_safe(self):
        audit = self._audit([f'command="/home/u/.local/bin/xdbridge-gateway" {self.PUB}'])
        self.assertFalse(audit["entries"][0]["safe"])
    def test_correct_restriction_safe_and_duplicates_reported(self):
        line = f'restrict,command="/home/u/.local/bin/xdbridge-gateway" {self.PUB}'
        audit = self._audit([line, line])
        self.assertTrue(all(e["safe"] for e in audit["entries"]))
        self.assertEqual(len(audit["duplicates"]), 1)

class BootstrapTest(unittest.TestCase):
    def test_safe_extract_and_traversal_refused(self):
        import io, zipfile
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import bootstrap
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z: z.writestr("XDBridge-main/README.md", "hi")
        with tempfile.TemporaryDirectory() as td:
            out = bootstrap.safe_extract(buf.getvalue(), Path(td))
            self.assertTrue((out / "README.md").exists())
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z: z.writestr("../evil.txt", "x")
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):
                bootstrap.safe_extract(buf.getvalue(), Path(td))

if __name__ == "__main__":
    unittest.main()

