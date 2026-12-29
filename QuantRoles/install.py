"""Install the optional QuantRoles project overlay. Python 3.9+, standard library."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys


SOURCE = Path(__file__).resolve().parent
RECEIPT = ".outcome-quant/installation.json"
PREFIX = b"<!-- outcome-quant:"
START = PREFIX + b"v1:begin -->"
END = PREFIX + b"v1:end -->"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    require(not path.is_symlink(), f"拒绝符号链接 {path}")
    if not path.exists():
        return None
    require(path.is_file() and path.stat().st_nlink == 1, f"目标须为普通独立文件 {path}")
    return path.read_bytes()


def project(raw):
    p = Path(raw)
    require(p.is_absolute(), "--project 须指定绝对路径")
    require(not p.is_symlink() and p.is_dir(), f"项目目录不存在或是链接 {p}")
    p = p.resolve()
    require(p != SOURCE and SOURCE not in p.parents, "请切换到实际量化项目，不能在安装包内安装")
    home = Path.home().resolve()
    require(p not in (home, Path(p.anchor)) and ".git" not in p.parts,
            "请使用普通项目根目录")
    for d in [home / ".codex", home / ".agents",
              Path(os.environ.get("CODEX_HOME") or home / ".codex")]:
        d = d.resolve()
        require(p != d and d not in p.parents and d not in
                ((p / ".codex").resolve(), (p / ".outcome-quant").resolve()),
                "拒绝操作全局配置目录")
    git = p / ".git"
    require(not git.is_symlink(), "项目 .git 不能为链接")
    require(git.is_dir() or git.is_file() or (p / "AGENTS.md").is_file(),
            "请在含 .git 或 AGENTS.md 的量化项目根目录操作")
    return p


def package():
    rules = read(SOURCE / "project.md")
    require(rules and rules.strip() and PREFIX not in rules, "缺少或无效的 project.md")
    rules.decode("utf-8")
    block = b"\n\n" + START + b"\n" + rules.rstrip(b"\n") + b"\n" + END + b"\n"
    files = {}
    for section, pattern in [("agents", "quant_*.toml"), ("handbook", "**/*"),
                             ("templates", "**/*"), ("tools", "*.py")]:
        src = SOURCE / section
        require(src.is_dir() and not src.is_symlink(), f"缺少或无效的目录 {src}")
        before = len(files)
        for f in sorted(src.glob(pattern)):
            rel = f.relative_to(src)
            if any(item.startswith(".") or item == "__pycache__" for item in rel.parts):
                continue
            require(not f.is_symlink(), f"安装包中发现链接 {f}")
            if f.is_dir():
                continue
            dest = ".codex" if section == "agents" else ".outcome-quant"
            name = f"{dest}/{section}/{rel.as_posix()}"
            files[name] = read(f)
            require(files[name] is not None, f"源文件丢失 {f}")
        require(len(files) > before, f"安装包缺少 {section} 文件")
    return files, block


def directories(files):
    names = {str(parent) for f in files for parent in Path(f).parents if str(parent) != "."}
    return sorted(names, key=lambda s: (s.count("/"), s))


def inspect_dirs(root, names):
    missing = []
    for name in names:
        d = root / name
        require(not d.is_symlink(), f"拒绝目录链接 {d}")
        if d.exists():
            require(d.is_dir(), f"需要目录但路径已占用 {d}")
        else:
            missing.append(name)
    return missing


def receipt(files, block, rules, new_rules, owned, created):
    hashes = {k: hashlib.sha256(data).hexdigest() for k, data in files.items()}
    hashes[rules] = hashlib.sha256(block).hexdigest()
    rec = dict(format=1, rules=rules, new_rules=new_rules, owned=owned,
               created_dirs=created, sha256=hashes)
    # Catch accidental edits of the ownership list before uninstall.
    rec["receipt_sha256"] = hashlib.sha256(json.dumps(rec, sort_keys=True).encode()).hexdigest()
    return (json.dumps(rec, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()


def set_file(path, old, new):
    require(read(path) == old, f"期间有其他改动 {path}")
    if new is None:
        path.unlink()
    elif old is None:
        f = path.open("xb")
        identity = os.fstat(f.fileno())
        try:
            with f:
                f.write(new)
        except (OSError, KeyboardInterrupt):
            if os.path.samestat(identity, path.lstat()):
                path.unlink()
            raise
    else:
        # Only the existing instructions file is edited. Preserve its mode and metadata.
        with path.open("r+b") as f:
            require(f.read() == old, f"期间有其他改动 {path}")
            f.seek(0)
            try:
                f.write(new)
                f.truncate()
                f.flush()
            except (OSError, KeyboardInterrupt):
                f.seek(0)
                f.write(old)
                f.truncate()
                raise


def apply(root, dirs, changes):
    done, made = [], []
    try:
        for name in dirs:
            path = root / name
            require(path.parent.resolve() == path.parent, f"父目录已变更 {path}")
            path.mkdir()
            made.append(path)
        for name, old, new in changes:
            path = root / name
            require(path.parent.resolve() == path.parent, f"父目录已变更 {path}")
            set_file(path, old, new)
            done.append((path, new, old))
    except (OSError, ValueError, KeyboardInterrupt):
        for path, expected, previous in reversed(done):
            try:
                require(path.parent.resolve() == path.parent, "目录已变更")
                set_file(path, expected, previous)
            except (OSError, ValueError):
                print(f"请手动检查 {path}", file=sys.stderr)
        clean(made)
        raise


def clean(paths):
    for d in reversed(paths):
        try:
            if d.resolve() == d:
                d.rmdir()  # Never delete user content or recursively remove anything.
        except OSError:
            pass


def execute(root, op):
    files, block = package()
    dirs = directories(files)
    missing = inspect_dirs(root, dirs)
    old = {name: read(root / name) for name in files}
    meta = read(root / RECEIPT)
    normal, override = "AGENTS.md", "AGENTS.override.md"
    docs = {name: read(root / name) for name in (normal, override)}
    active = override if (docs[override] or b"").strip() else normal
    previous = docs[active]
    data = previous or b""
    data.decode("utf-8")
    require(b"\x00" not in data, f"请检查 {active} 编码")
    for name, doc in docs.items():
        if name != active:
            require(PREFIX not in (doc or b""), f"{name} 含有非活动规则，先核对覆盖设置")
    print(f"项目 {root}\n生效指令 {active}")
    if meta is None:
        require(PREFIX not in data, "已有规则标记但没有安装清单，保留现场")
        for name, contents in old.items():
            require(contents in (None, files[name]), f"同名文件不同，保留现场 {name}")
        if op == "remove":
            print("尚未安装，无需移除。")
            return
        require(op == "install", "本项目尚未安装。如需添加，请在同一目录运行 --install")
        owned = sorted(k for k in files if old[k] is None)
        record = receipt(files, block, active, previous is None, owned, missing)
        changes = [(k, None, files[k]) for k in owned]
        changes += [(active, previous, data + block), (RECEIPT, None, record)]
        apply(root, missing, changes)
        print(f"已安装。新增 {len(owned)} 份配套文件，保留 {len(files)-len(owned)} 份已有同内容文件。")
        print("请在此项目新建本机对话验证角色加载。")
        return

    rec = json.loads(meta)
    require(isinstance(rec, dict), "安装清单无效")
    owned, created = rec.get("owned"), rec.get("created_dirs")
    require(isinstance(owned, list) and owned == sorted(k for k in files if k in owned)
            and isinstance(created, list) and created == [k for k in dirs if k in created]
            and type(rec.get("new_rules")) is bool, "安装清单中的路径或标记无效")
    require(meta == receipt(files, block, active, rec["new_rules"], owned, created),
            "安装包、指令文件或安装清单与安装时不符，保留现场")
    require(data.count(PREFIX) == 2 and data.count(block) == 1,
            f"{active} 中的规则块缺失、重复或已改变，保留现场")
    for name, content in files.items():
        require(old[name] == content, f"本地文件有改动或缺失，保留现场 {name}")
    if op != "remove":
        n = sum(k.startswith(".codex/agents/") for k in files)
        print(f"项目配置与安装包一致，共 {n} 个量化角色。无需改动。")
        return
    restored = data.replace(block, b"", 1)
    if rec["new_rules"] and not restored:
        restored = None
    changes = [(k, files[k], None) for k in owned]
    changes += [(active, previous, restored), (RECEIPT, meta, None)]
    apply(root, [], changes)
    clean([root / k for k in created])
    print("已移除本次安装的项目配置。其他文件和记录保持原样。")


def main():
    parser = argparse.ArgumentParser(description="QuantRoles 项目安装助手，默认只检查")
    modes = parser.add_mutually_exclusive_group()
    for name in ("check", "install", "remove"):
        modes.add_argument("--" + name, action="store_const", const=name, dest="op")
    parser.add_argument("--project", default=os.getcwd(), help="目标项目绝对路径，默认当前目录")
    args = parser.parse_args()
    try:
        execute(project(args.project), args.op or "check")
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"停止。{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
