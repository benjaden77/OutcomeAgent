#!/bin/bash
# Bash 3.2+ / macOS. No network access, package installs or authentication.
set -euo pipefail
umask 077
export LC_ALL=C
unset CDPATH
fail() { printf '停止：%s\n' "$*" >&2; exit 1; }
mode=${1:---check}
[ "$#" -le 1 ] || fail '请只选一个操作'
case "$mode" in --install|--check|--remove) ;; *) fail '使用 --check、--install 或 --remove' ;; esac
src=$(cd -P "$(dirname "$0")" && pwd)
roles=(outcome_reviewer integration_planner outcome_researcher outcome_builder outcome_verifier outcome_github)
assets=(outcome/worktrees.sh outcome/workflow.md outcome/playbooks.md outcome/queue.py
        outcome/watch.py outcome/guide.md outcome/examples.md)
for role in "${roles[@]}"; do assets+=("agents/$role.toml"); done
for dir in agents outcome legacy; do
    [ ! -L "$src/$dir" ] && [ -d "$src/$dir" ] || fail "请核对解压包中的 $dir 目录"
done
for rel in "${assets[@]}" rules.md legacy/rules-v1.md legacy/rules-v2.md; do
    [ ! -L "$src/$rel" ] && [ -f "$src/$rel" ] && [ -s "$src/$rel" ] || fail "解压包不完整，请核实 $rel"
done
for role in "${roles[@]}"; do
    grep -qxF "name = \"$role\"" "$src/agents/$role.toml" || fail "$role 角色名称错误"
done
/bin/bash -n "$src/outcome/worktrees.sh" || fail '工作树脚本语法错误'
new="$src/rules.md"
rules_for() {
    case "$1" in
        v1|v2) printf '%s\n' "$src/legacy/rules-$1.md" ;;
        v3) printf '%s\n' "$new" ;;
        *) fail '无法识别的规则版本，保留原状' ;;
    esac
}
for version in v1 v2 v3; do
    doc=$(rules_for "$version")
    [ "$(head -n 1 "$doc")" = "<!-- outcome-reviewer:$version:begin -->" ] &&
    [ "$(tail -n 1 "$doc")" = "<!-- outcome-reviewer:$version:end -->" ] &&
    [ -z "$(tail -c 1 "$doc")" ] &&
    [ "$(grep -cF 'outcome-reviewer:' "$doc")" = 2 ] || fail "$version 规则标记损坏"
done

# Upgrade only byte-identical shipped v1 or v2 assets. v1 shipped only the reviewer.
is_legacy() {
    local expected actual
    case "$1" in
        agents/outcome_reviewer.toml) expected=dff8b7d0443d5dc9b2cad939703d98f18a626ed9ea1fdc83381e0da23290f074 ;;
        agents/integration_planner.toml) expected=9770a5f4e63d4dfcc0d7e7d636a8f418fc953a55fe6d00fcc3364a6343b0f492 ;;
        outcome/worktrees.sh) expected=8dd0ed03ff9273011d26ea068d1d556414c84c33340b5ccf13d816567497133d ;;
        outcome/workflow.md) expected=430100b10f184e1c60cb170bfeac43084ef5fa25c3499e03386ab41b08217912 ;;
        *) return 1 ;;
    esac
    if command -v shasum >/dev/null 2>&1; then
        actual=$(shasum -a 256 < "$2") || return 1
    elif command -v sha256sum >/dev/null 2>&1; then
        actual=$(sha256sum < "$2") || return 1
    else
        fail '旧版文件升级需要 shasum 或 sha256sum，尚未覆盖任何文件'
    fi
    [ "${actual%% *}" = "$expected" ]
}

base=${CODEX_HOME:-"$HOME/.codex"}
case "$base" in /*) ;; *) fail 'CODEX_HOME 须是绝对路径' ;; esac
while [ "$base" != / ] && [ "${base%/}" != "$base" ]; do base=${base%/}; done
[ "$base" != / ] || fail '不能使用根目录'
[ ! -L "$base" ] || fail '请核实 CODEX_HOME 的符号链接，改用实际目录'
if [ ! -d "$base" ]; then
    [ "$mode" = --install ] || fail '没有找到 Codex 主目录。请检查 CODEX_HOME'
    mkdir -p "$base"
fi
base=$(cd -P "$base" && pwd)
[ "$base" != / ] && [ "$base" != "$src" ] || fail '不能使用根目录或解压包本身'
printf 'OutcomeAgent v3  Codex 主目录  %s\n' "$base"
lock="$base/.outcome-install.lock"
if [ "$mode" != --check ]; then
    mkdir "$lock" 2>/dev/null || fail "安装目录不可写或另一次安装仍在进行，先核实 $lock"
    trap 'rmdir "$lock" 2>/dev/null || :' EXIT
    trap 'exit 1' HUP INT TERM
else
    [ ! -e "$lock" ] && [ ! -L "$lock" ] || fail "安装未结束，先核实 $lock"
fi

check_target() {
    local rel=$1 path="$base/$1"
    [ ! -L "$path" ] || fail "$rel 是符号链接，请手动核实"
    [ ! -e "$path" ] || { [ -f "$path" ] && [ -r "$path" ]; } || fail "$rel 不是可读普通文件"
}
check_dirs() {
    local dir
    for dir in agents outcome; do
        [ ! -L "$base/$dir" ] || fail "请先核实 $dir 的符号链接"
        [ ! -e "$base/$dir" ] || [ -d "$base/$dir" ] || fail "$dir 目录无效"
    done
}
check_dirs
for rel in "${assets[@]}" AGENTS.md AGENTS.override.md; do check_target "$rel"; done
role_names=$(IFS='|'; printf '%s' "${roles[*]}")
for f in "$base"/agents/*.toml; do
    [ ! -L "$f" ] || continue
    [ -f "$f" ] || continue
    for role in "${roles[@]}"; do
        if [ "$f" = "$base/agents/$role.toml" ]; then continue 2; fi
    done
    if grep -Eq "^[[:space:]]*['\"]?name['\"]?[[:space:]]*=[[:space:]]*['\"]($role_names)['\"]" "$f"; then
        fail "其他文件可能定义了同名角色，已保留 $f"
    fi
done

# Each release owns the separator LF plus the marked block. Preserve all other
# bytes, including CRLF or a missing final newline in the user's own text.
block() { printf '\n'; cat "$1"; }
inspect_rules() {
    local file=$1 label=$2 doc start hits
    version=none
    pos=-1
    bytes=0
    if [ ! -f "$file" ]; then return 0; fi
    hits=$(grep -cF 'outcome-reviewer:' "$file") || [ "$?" -eq 1 ] || fail "无法读取 $label"
    if [ "$hits" = 0 ]; then return 0; fi
    [ "$hits" = 2 ] || fail "$label 的规则标记被改动或重复"
    version=$(sed -n 's/^<!-- outcome-reviewer:\(v[123]\):begin -->$/\1/p' "$file")
    doc=$(rules_for "$version") || fail "$label 使用自定义规则或未知版本"
    start="<!-- outcome-reviewer:$version:begin -->"
    pos=$(awk -v token="$start" '$0==token {print n-1;exit} {n+=length($0)+1}' "$file")
    bytes=$(block "$doc" | wc -c | tr -d ' ')
    if [ -z "$pos" ] || [ "$pos" -lt 0 ] ||
       ! dd if="$file" bs=1 skip="$pos" count="$bytes" 2>/dev/null | cmp -s - <(block "$doc"); then
        fail "$label 的规则内容已有修改或版本未知，保留原状"
    fi
}

pending=()
for rel in "${assets[@]}"; do
    if [ -f "$base/$rel" ]; then
        if cmp -s "$src/$rel" "$base/$rel"; then
            if [ "$mode" = --remove ]; then pending+=("$rel"); fi
        elif [ "$mode" = --install ] && is_legacy "$rel" "$base/$rel"; then
            pending+=("$rel")
        else
            fail "已有不同内容的 $rel，已保留。旧版请使用 --install 升级，自定义文件请先核对差异"
        fi
    else
        case "$mode" in
            --check) fail "$rel 尚未安装" ;;
            --install) pending+=("$rel") ;;
        esac
    fi
done
rules=(AGENTS.md)
if [ -s "$base/AGENTS.override.md" ]; then rules+=(AGENTS.override.md); fi
for rel in "${rules[@]}"; do
    inspect_rules "$base/$rel" "$rel"
    case "$mode" in
        --check) [ "$version" = v3 ] || fail "$rel 尚未写入 v3 规则区块" ;;
        --install) if [ "$version" != v3 ]; then pending+=("$rel"); fi ;;
        --remove)
            case "$version" in
                v3) pending+=("$rel") ;;
                none) ;;
                *) fail "$rel 是旧版规则，请用对应版本卸载，或先完成升级" ;;
            esac ;;
    esac
done
if [ "$mode" = --check ]; then
    if command -v python3 >/dev/null 2>&1 && python3 -I -B -c 'import sys; sys.exit(sys.version_info < (3,9))' >/dev/null 2>&1; then
        python3 -I -B -c '
import pathlib, sys
for name in ("queue.py", "watch.py"):
    path = pathlib.Path(sys.argv[1], "outcome", name)
    compile(path.read_bytes(), str(path), "exec")
if sys.version_info >= (3,11):
    import tomllib
    for role in sys.argv[2:]:
        path = pathlib.Path(sys.argv[1], "agents", role + ".toml")
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        if data.get("name") != role or not data.get("description") or not data.get("developer_instructions"):
            sys.exit(1)
' "$base" "${roles[@]}" || fail '安装包脚本或角色解析异常，请先检查上面的错误'
        echo '可用 Python 3.9+，支持任务队列和 PR 状态检查。'
    else
        echo '提示：此环境未检测到可用的 Python 3.9+。可以用规则和 Bash 工作树脚本，队列和 PR 检查脚本需 Python 3.9+。'
    fi
    command -v git >/dev/null 2>&1 || echo '提示：Git 工作树需要 git。'
    command -v gh >/dev/null 2>&1 || echo '提示：GitHub PR 脚本需要已登录的 gh，本地开发不受影响。'
    echo 'v3 的六个角色、工作流程、脚本和规则已与安装包逐一比对。请在新的本机对话中验证加载效果。'
    exit 0
fi
[ -n "${pending[0]:-}" ] || { echo '无需改动。'; exit 0; }

backup=$(mktemp -d "$base/outcome-backup.XXXXXXXX")
printf '备份与变更清单  %s\n' "$backup"
mkdir -p "$backup"/{before,after}/{agents,outcome}
for rel in "${pending[@]}"; do
    check_dirs
    check_target "$rel"
    f="$base/$rel"
    before="$backup/before/$rel"
    out="$backup/after/$rel"
    if [ -f "$f" ]; then
        cp -p "$f" "$before"
    else
        echo "$rel" >> "$backup/new-files.txt"
    fi
    printf '%s\n' "$rel" >> "$backup/changes.txt"
    case "$rel" in
        AGENTS*.md)
            inspect_rules "$before" "$rel"
            if [ -f "$before" ]; then cp -p "$before" "$out"; fi
            if [ "$version" = none ]; then
                [ "$mode" = --install ] || fail "$rel 已改变"
                block "$new" >> "$out"
            else
                [ "$mode" = --install ] || [ "$version" = v3 ] || fail "$rel 已改变"
                {
                    if [ "$pos" -gt 0 ]; then head -c "$pos" "$before"; fi
                    if [ "$mode" = --install ]; then block "$new"; fi
                    tail -c "+$((pos+bytes+1))" "$before"
                } > "$out"
            fi ;;
        *)
            if [ "$mode" = --install ]; then
                [ ! -e "$before" ] || is_legacy "$rel" "$before" || fail "$rel 已改变"
                cat "$src/$rel" > "$out"
            else
                cmp -s "$src/$rel" "$before" || fail "$rel 已改变"
            fi ;;
    esac
done
check_dirs
if [ "$mode" = --install ]; then mkdir -p "$base/agents" "$base/outcome"; fi
for rel in "${pending[@]}"; do
    check_dirs
    check_target "$rel"
    f="$base/$rel"
    if [ -e "$backup/before/$rel" ]; then
        cmp -s "$backup/before/$rel" "$f" || fail "$rel 已改变。请核对备份"
    else
        [ ! -e "$f" ] || fail "$rel 已被创建"
    fi
    if [ "$mode" = --remove ] && [[ "$rel" == */* ]]; then
        rm "$f"
    else
        mv "$backup/after/$rel" "$f"
    fi
    printf '已处理  %s\n' "$f"
done
printf '完成。请在新的本机对话中验证。\n'
