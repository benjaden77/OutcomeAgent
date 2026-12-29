"""Black-box installer tests. Use a fake bundle, project and home directory."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


def snapshot(root):
    def value(p):
        if p.is_symlink():
            return ("link", os.readlink(p))
        if p.is_dir():
            return ("directory",)
        return (p.stat().st_mode, p.read_bytes())
    return {p.relative_to(root): value(p) for p in root.rglob("*")}


class InstallTests(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.temp = Path(holder.name).resolve()
        self.src = self.temp / "安装 包"
        self.target = self.temp / "我的 量化项目"
        self.home = self.temp / "私人目录"
        self.home.mkdir()
        self.src.mkdir()
        (self.target / ".git").mkdir(parents=True)
        self.script = self.src / "install.py"
        shutil.copyfile(Path(__file__).resolve().parents[1] / "install.py", self.script)
        for name, data in [
            ("project.md", "模拟研究，禁止下单。\n"),
            ("agents/quant_fake.toml", 'name = "quant_fake"\n'),
            ("templates/a/b.md", "模板\n"),
            ("handbook/intro.md", "手册\n"),
            ("tools/example.py", "raise RuntimeError()\n"),
        ]:
            p = self.src / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(data, encoding="utf8")
        self.doc = self.target / "AGENTS.md"
        self.override = self.target / "AGENTS.override.md"
        self.role = self.target / ".codex" / "agents" / "quant_fake.toml"
        self.template = self.target / ".outcome-quant" / "templates" / "a" / "b.md"

    def call(self, *args, fail=False, cwd=None):
        p = subprocess.run([sys.executable, "-I", "-B", str(self.script), *args],
                           cwd=str(cwd or self.target), capture_output=True,
                           text=True, encoding="utf8",
                           env={**os.environ, "HOME": str(self.home),
                                "CODEX_HOME": str(self.home / ".codex")})
        self.assertEqual(p.returncode, 1 if fail else 0, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def test_fresh_project_and_explicit_path(self):
        before = snapshot(self.temp)
        self.assertIn("尚未安装", self.call("--check", fail=True))
        self.assertEqual(before, snapshot(self.temp))
        self.call("--project", str(self.target), "--install", cwd=self.src)
        self.assertIn("禁止下单", self.doc.read_text(encoding="utf8"))
        self.assertTrue(self.role.is_file())
        self.assertTrue(self.template.is_file())
        self.assertTrue((self.target / ".outcome-quant/tools/example.py").is_file())
        installed = snapshot(self.temp)
        self.call("--install")
        self.call("--check")
        self.call()
        self.assertEqual(installed, snapshot(self.temp))
        self.call("--remove")
        self.call("--remove")
        self.assertEqual(before, snapshot(self.temp))

    def test_override_and_existing_equal_files_preserved(self):
        self.doc.write_bytes(b"base\r\n")
        self.override.write_bytes(b"keep me")
        self.role.parent.mkdir(parents=True)
        self.role.write_bytes((self.src / "agents/quant_fake.toml").read_bytes())
        before = snapshot(self.temp)
        self.call("--install")
        self.assertEqual(self.doc.read_bytes(), b"base\r\n")
        self.assertTrue(self.override.read_bytes().startswith(b"keep me\n"))
        self.call("--remove")
        self.assertEqual(before, snapshot(self.temp))

    def test_blank_override_and_non_git_preserve_other_edits(self):
        (self.target / ".git").rmdir()
        self.override.write_bytes(b"")
        self.doc.write_bytes(b"before")
        self.call("--install")
        self.assertIn(b"outcome-quant:", self.doc.read_bytes())
        self.doc.write_bytes(self.doc.read_bytes() + b"\nnew text")
        userfile = self.template.parent / "my-work.md"
        userfile.write_bytes(b"research")
        self.call("--remove")
        self.assertEqual(self.doc.read_bytes(), b"before\nnew text")
        self.assertEqual(userfile.read_bytes(), b"research")

    def test_conflict_detected_before_writes(self):
        self.template.parent.mkdir(parents=True)
        self.template.write_bytes(b"conflict")
        before = snapshot(self.temp)
        self.call("--install", fail=True)
        self.assertEqual(before, snapshot(self.temp))

    def test_modified_file_rejected(self):
        self.call("--install")
        self.template.write_bytes(b"changed by owner")
        before = snapshot(self.temp)
        for mode in ("--check", "--install", "--remove"):
            self.call(mode, fail=True)
            self.assertEqual(before, snapshot(self.temp))

    def test_modified_rules_rejected(self):
        self.call("--install")
        self.doc.write_bytes(self.doc.read_bytes().replace(b"v1:begin", b"other"))
        before = snapshot(self.temp)
        self.call("--remove", fail=True)
        self.assertEqual(before, snapshot(self.temp))

    def test_changed_receipt_cannot_remove_existing_instructions(self):
        self.doc.write_bytes(b"")
        self.call("--install")
        receipt = self.target / ".outcome-quant" / "installation.json"
        receipt.write_bytes(receipt.read_bytes().replace(b'"new_rules": false', b'"new_rules": true'))
        before = snapshot(self.temp)
        self.call("--remove", fail=True)
        self.assertEqual(before, snapshot(self.temp))

    def test_symlinks_rejected(self):
        for dest in (self.target / ".codex", self.target / ".outcome-quant",
                     self.doc, self.role, self.template):
            with self.subTest(dest=dest):
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.symlink_to(self.home / "dangling")
                before = snapshot(self.temp)
                self.call("--install", fail=True)
                self.assertEqual(before, snapshot(self.temp))
                dest.unlink()

    def test_unscoped_target_rejected(self):
        (self.src / ".git").mkdir()
        (self.home / ".codex/.git").mkdir(parents=True)
        (self.target / ".git").rmdir()
        before = snapshot(self.temp)
        self.call("--install", cwd=self.src, fail=True)
        self.call("--install", cwd=self.home / ".codex", fail=True)
        self.call("--install", fail=True)
        self.call("--project", ".", "--install", fail=True)
        self.assertEqual(before, snapshot(self.temp))


if __name__ == "__main__":
    unittest.main()
