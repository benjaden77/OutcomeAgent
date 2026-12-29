"""Offline macOS installer checks. All homes and backups are temporary."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
DOCS = ("AGENTS.md", "AGENTS.override.md")
ROLES = ("integration_planner", "outcome_reviewer", "outcome_researcher",
         "outcome_builder", "outcome_verifier", "outcome_github")
ASSETS = tuple(f"agents/{name}.toml" for name in ROLES) + tuple(
    "outcome/" + name for name in ("worktrees.sh", "workflow.md", "playbooks.md",
                                   "queue.py", "watch.py", "guide.md", "examples.md"))
PREFIX = "请保留\r\n第一行之后没有行尾换行".encode()
SUFFIX = "请保留末尾\r\n内容".encode()
V3 = b"\n" + (PACKAGE / "rules.md").read_bytes()


def snapshot(root):
    return {p.relative_to(root):
            os.readlink(p) if p.is_symlink() else
            (p.read_bytes(), p.stat().st_mtime_ns) if p.is_file() else None
            for p in root.rglob("*")}


class InstallerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="OutcomeAgent v3 ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.home = self.base / "Codex 配置"
        self.home.mkdir()

    def invoke(self, *args, ok=True, default=False, extra=None):
        env = dict(PATH="/usr/bin:/bin", HOME=str(self.base), BASH_COMPAT="3.2")
        if not default:
            env["CODEX_HOME"] = str(self.home)
        if extra:
            env.update(extra)
        result = subprocess.run(
            ["/bin/bash", PACKAGE / "install.sh", *args], env=env,
            cwd=self.base, capture_output=True, encoding="utf-8", timeout=45)
        self.assertEqual(result.returncode == 0, ok, (result.stdout, result.stderr))
        return result.stdout

    def reject(self):
        before = snapshot(self.base)
        for mode in ("--install", "--remove", "--check"):
            self.invoke(mode, ok=False)
            self.assertEqual(snapshot(self.base), before, mode)

    def test_v3_install_backup_remove_and_idempotence(self):
        for rel in DOCS:
            (self.home / rel).write_bytes(PREFIX)
        (self.home / "config.toml").write_bytes(b"# user config\n")
        (self.home / "agents").mkdir()
        (self.home / "agents/user.toml").write_text('name = "my_role"\n')
        self.invoke("--install")
        backup, = list(self.home.glob("outcome-backup.*"))
        self.assertEqual(set((backup / "changes.txt").read_text().splitlines()),
                         set(ASSETS + DOCS))
        self.assertEqual(set((backup / "new-files.txt").read_text().splitlines()),
                         set(ASSETS))
        for rel in DOCS:
            self.assertEqual((backup / "before" / rel).read_bytes(), PREFIX)
            self.assertEqual((self.home / rel).read_bytes(), PREFIX + V3)
            (self.home / rel).write_bytes(PREFIX + V3 + SUFFIX)
        for rel in ASSETS:
            self.assertEqual((self.home / rel).read_bytes(), (PACKAGE / rel).read_bytes())
        before = snapshot(self.home)
        self.invoke("--check")
        self.assertIn("无需改动", self.invoke("--install"))
        self.assertEqual(snapshot(self.home), before)
        self.invoke("--remove")
        self.assertFalse(any((self.home / rel).exists() for rel in ASSETS))
        for rel in DOCS:
            self.assertEqual((self.home / rel).read_bytes(), PREFIX + SUFFIX)
        self.assertEqual((self.home / "config.toml").read_bytes(), b"# user config\n")
        self.assertEqual((self.home / "agents/user.toml").read_text(), 'name = "my_role"\n')
        self.assertIn("无需改动", self.invoke("--remove"))

    def test_default_home_missing_asset_and_new_override(self):
        self.home = self.base / ".codex"
        self.invoke(ok=False, default=True)
        self.assertFalse(self.home.exists())
        self.invoke("--install", default=True)
        self.assertFalse((self.home / DOCS[1]).exists())
        (self.home / DOCS[1]).write_bytes(b"")
        self.invoke(default=True)
        (self.home / DOCS[1]).write_bytes(PREFIX)
        (self.home / "outcome/queue.py").unlink()
        self.invoke("--check", ok=False, default=True)
        self.invoke("--install", default=True)
        self.assertEqual((self.home / DOCS[1]).read_bytes(), PREFIX + V3)
        self.invoke("--check", default=True)

    def test_upgrade_both_prior_rule_blocks(self):
        for version, doc in zip(("v1", "v2"), DOCS):
            old = (PACKAGE / "legacy" / ("rules-" + version + ".md")).read_bytes()
            (self.home / doc).write_bytes(PREFIX + b"\n" + old + SUFFIX)
        old_docs = {doc: (self.home / doc).read_bytes() for doc in DOCS}
        self.invoke("--check", ok=False)
        self.invoke("--install")
        backup, = list(self.home.glob("outcome-backup.*"))
        for doc in DOCS:
            self.assertEqual((backup / "before" / doc).read_bytes(), old_docs[doc])
            self.assertEqual((self.home / doc).read_bytes(), PREFIX + V3 + SUFFIX)
        self.invoke("--check")

    def test_refuse_customized_files_or_mixed_markers(self):
        self.invoke("--install")
        for rel in ("outcome/worktrees.sh", "outcome/guide.md", "agents/outcome_builder.toml"):
            f = self.home / rel
            original = f.read_bytes()
            f.write_bytes(original + b"# local edits\n")
            self.reject()
            f.write_bytes(original)
        f = self.home / DOCS[0]
        for bad in (V3[1:], V3 + V3, V3.replace(b"begin -->\n", b"begin -->\nedit\n"),
                    V3 + b"\n" + (PACKAGE / "legacy/rules-v1.md").read_bytes(),
                    V3.replace(b":v3:", b":v4:"), V3[:-1]):
            f.write_bytes(PREFIX + bad)
            self.reject()

    def test_protect_links_duplicate_role_and_concurrent_install(self):
        for rel in ("outcome", "agents", *DOCS, "agents/outcome_builder.toml",
                    "outcome/queue.py", "outcome/worktrees.sh"):
            path = self.home / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(self.base / "not-managed")
            self.reject()
            path.unlink()
        path = self.home / "agents/custom.toml"
        path.write_text("  name = 'outcome_researcher'\n")
        self.reject()
        path.unlink()
        (self.home / ".outcome-install.lock").mkdir()
        self.reject()

    def test_wrong_invocation_never_installs(self):
        self.invoke("--install", "--remove", ok=False)
        self.invoke("--force", ok=False)
        self.invoke("--install", ok=False, extra={"CODEX_HOME": "relative"})
        self.assertEqual(list(self.home.iterdir()), [])

    def test_python_optional(self):
        bindir = self.base / "bin"
        bindir.mkdir()
        stub = bindir / "python3"
        stub.write_text("#!/bin/sh\nexit 1\n")
        stub.chmod(0o700)
        self.invoke("--install")
        result = self.invoke("--check", extra={"PATH": str(bindir) + ":/usr/bin:/bin"})
        self.assertIn("未检测到可用的 Python", result)


if __name__ == "__main__":
    unittest.main()
