#!/bin/bash
# OutcomeAgent v3. Bash 3.2+. Keep v2 run state and branch names for upgrades.
set -euo pipefail
umask 077
export LC_ALL=C GIT_OPTIONAL_LOCKS=0
unset CDPATH
die() { printf '停止：%s\n' "$*" >&2; exit 1; }
usage() {
  cat <<'HELP'
/bin/bash worktrees.sh plan|init RUN BASE SLOT [SLOT ...]
/bin/bash worktrees.sh status RUN
/bin/bash worktrees.sh integrate|revise RUN SLOT FULL_SLOT_SHA
/bin/bash worktrees.sh verify RUN FULL_INTEGRATION_SHA
/bin/bash worktrees.sh gate RUN FULL_INTEGRATION_SHA REPORT_FILE
/bin/bash worktrees.sh publish RUN FULL_INTEGRATION_SHA REMOTE BASE_BRANCH
/bin/bash worktrees.sh pr RUN FULL_INTEGRATION_SHA REMOTE BASE_BRANCH OWNER/REPO PUBLIC_BODY_FILE
/bin/bash worktrees.sh archive RUN FULL_INTEGRATION_SHA REMOTE BASE_BRANCH OWNER/REPO REPORT_FILE --allow-private-archive
Only publish, pr and archive request remote operations. No cleanup or merge to the default branch.
HELP
}
case "${1:-}" in -h|--help|'') usage; exit 0;; esac
[ "$#" -ge 2 ] || { usage; exit 2; }
op=$1; run=$2; shift 2
scripts=$(cd -P "$(dirname "$0")" && pwd)
safe() { [[ "$1" =~ ^[a-z0-9][a-z0-9_-]*$ ]] && [ "${#1}" -le 60 ] || die "仅用小写字母、数字、短横线、下划线，首位字母或数字，最多 60 字符：$1"; }
safe "$run"
[ -z "${GIT_DIR:-}${GIT_WORK_TREE:-}${GIT_INDEX_FILE:-}${GIT_COMMON_DIR:-}${GIT_NAMESPACE:-}" ] || die '请在普通 Git 工作目录中运行，勿指定 Git 路径覆盖变量'
[ "$(git rev-parse --is-inside-work-tree)" = true ] || die '需要非裸 Git 工作目录'
top=$(git rev-parse --show-toplevel)
common=$(cd "$(git rev-parse --git-common-dir)" && pwd -P)
state="$common/outcome-v2/$run"
prefix="codex/$run"
branch="$prefix/integrate"
case "$top$common" in *$'\n'*) die '路径不得含换行';; esac
[ ! -L "$common/outcome-v2" ] && [ ! -L "$state" ] || die '状态目录链接异常'
lock_run() {
    mkdir "$state/lock" 2>/dev/null || die '该任务正在写入或存在未释放的锁，请核实。'
    trap 'rmdir "$state/lock" 2>/dev/null || :' EXIT
}
event() { printf '%s\t%s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*" >>"$state/events.tsv"; }
case "$op" in
  plan|init)
    [ "$#" -ge 2 ] || die '请提供基线和至少一个开发任务'
    ref=$1; shift
    [[ "$ref" != -* ]] || die '基线不能以 - 开始'
    base=$(git rev-parse --verify "$ref^{commit}") || die '需要已提交、明确且可定位的基线'
    [ ! -e "$state" ] || die '任务号已使用，请查 status 或更换任务号'
    parent=${OUTCOME_WORKTREE_ROOT:-"$(dirname "$top")"}
    parent=$(cd -P "$parent" && pwd) || die '工作树父目录须已存在'
    root="$parent/$(basename "$top")-outcome-$run"
    case "$root" in "$top"/*|"$common"/*|*$'\n'*) die '工作树须独立于源码与 Git 元数据目录';; esac
    [ ! -e "$root" ] && [ ! -L "$root" ] || die "目标目录已存在：$root"
    seen=' '
    printf 'base %s\nroot %s\n' "$base" "$root"
    for s in integrate "$@"; do
        safe "$s"
        case "$seen" in *" $s "*) die "重复或保留任务名：$s";; esac
        seen="$seen$s "
        if git show-ref --verify --quiet "refs/heads/$prefix/$s"; then die "已有同名分支 $prefix/$s"; fi
        printf '%s\t%s\n' "$prefix/$s" "$root/$s"
    done
    if [ -n "$(git status --porcelain --untracked-files=normal)" ]; then
        echo '注意：原目录有本地修改。只从所选提交开始，不带入、暂存或覆盖它们。'
    fi
    if [ "$op" = plan ]; then exit 0; fi
    mkdir -p "$common/outcome-v2"
    mkdir "$state" || die '任务号已占用'
    lock_run
    printf '%s\n' "$root" >"$state/root"
    printf '%s\n' "$base" >"$state/base"
    printf '%s\n' "$@" >"$state/slots"
    mkdir "$state/merged" "$root"
    event "INIT $base"
    for s in integrate "$@"; do
        git worktree add -b "$prefix/$s" "$root/$s" "$base" || die '创建中断；保留现场，检查 git worktree list 和本任务 status'
        event "ADD $s $base"
    done
    touch "$state/ready"
    exit 0;;
  status|integrate|revise|verify|gate|publish|pr|archive) ;;
  *) usage; exit 2;;
esac
[ -f "$state/slots" ] || die "找不到队列：$run"
root=$(cat "$state/root"); base=$(cat "$state/base")
integ="$root/integrate"
if [ "$op" = status ]; then
    printf 'run %s\nbase %s\nroot %s\nstate %s\n' "$run" "$base" "$root" "$state"
    [ -f "$state/ready" ] || echo '初始化未完成'
    [ ! -d "$state/lock" ] || echo '队列写入锁存在'
    { echo integrate; cat "$state/slots"; } | while IFS= read -r s; do
        printf '%s\t' "$s"
        if [ -e "$root/$s/.git" ]; then
            git -C "$root/$s" rev-parse HEAD
            git -C "$root/$s" status --short --branch
        else echo '工作树不在登记位置'; fi
        if [ -f "$state/merged/$s" ]; then printf 'accepted %s\n' "$(cat "$state/merged/$s")"; fi
    done
    if [ -f "$state/pending" ]; then printf '待复核整合 %s\n' "$(cat "$state/pending")"; fi
    if [ -f "$state/events.tsv" ]; then tail -n 15 "$state/events.tsv"; fi
    if [ -f "$state/gate" ]; then head -n 3 "$state/gate"; else echo '没有当前验收记录'; fi
    if [ -f "$state/archived" ]; then printf '上次未通过验收的私有归档 %s\n' "$(cat "$state/archived")"; fi
    exit 0
fi
[ -f "$state/ready" ] || die '初始化未完成，不允许继续写入'
lock_run
check_tree() {
    local slot="$1" dir="$root/$1" d gitroot flags
    [ -d "$dir" ] && [ ! -L "$dir" ] && [ -f "$dir/.git" ] || die "工作树缺失：$slot"
    d=$(git -C "$dir" rev-parse --git-common-dir)
    gitroot=$(cd "$dir" && cd "$d" && pwd -P)
    [ "$gitroot" = "$common" ] || die "$slot 仓库不符"
    [ "$(git -C "$dir" symbolic-ref -q HEAD)" = "refs/heads/$prefix/$slot" ] || die "分支与分工不符：$slot"
    flags=$(git -C "$dir" status --porcelain --untracked-files=all --ignore-submodules=none) || die '无法读取工作区状态'
    [ -z "$flags" ] || die "$slot 有未提交、未跟踪或冲突文件，先核实"
    d=$(git -C "$dir" rev-parse --absolute-git-dir)
    for flag in MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD rebase-merge rebase-apply sequencer; do
        [ ! -e "$d/$flag" ] || die "$slot 还有未结束的 Git 操作"
    done
    git -C "$dir" merge-base --is-ancestor "$base" HEAD || die "$slot 已偏离基线"
}
head_of() { git -C "$root/$1" rev-parse HEAD; }
next_slot() {
    local s
    while IFS= read -r s; do
        if [ ! -f "$state/merged/$s" ]; then echo "$s"; return; fi
    done <"$state/slots"
}
check_tree integrate
head=$(head_of integrate)
next=$(next_slot)
if [ "$op" = integrate ] || [ "$op" = revise ]; then
    [ "$#" -eq 2 ] || die '请提供任务名和已检查的完整提交 SHA'
    s=$1; sha=$2; safe "$s"
    grep -Fxq "$s" "$state/slots" || die '未登记的工作树'
    if [ "$op" = integrate ]; then
        [ "$next" = "$s" ] || die "下一项为 ${next:-已全部整合，更新请使用 revise}"
    else
        [ -z "$next" ] || die "尚未完成首轮整合：$next"
    fi
    check_tree "$s"
    [ "$sha" = "$(head_of "$s")" ] || die '任务 SHA 已改变，重新审查'
    if [ -f "$state/pending" ]; then
        read -r prev_op prev_slot prev_sha before <"$state/pending"
        [ "$prev_op $prev_slot $prev_sha" = "$op $s $sha" ] || die '尚有其他整合未结束，请先核对 status'
    else
        before=$head
    fi
    if [ "$head" = "$before" ]; then
        if git merge-base --is-ancestor "$sha" "$head"; then die '任务没有独立的新提交，不跳过验收'; fi
        if [ "$op" = revise ]; then
            git merge-base --is-ancestor "$(cat "$state/merged/$s")" "$sha" || die '任务历史发生改写'
            git merge-base --is-ancestor "$head" "$sha" || die '请先把最新整合提交同步至本次修订工作树并复测'
        else
            while IFS= read -r other; do
                [ "$other" != "$s" ] || continue
                otherhead=$(git rev-parse --verify "refs/heads/$prefix/$other")
                if [ "$otherhead" != "$base" ] && git merge-base --is-ancestor "$otherhead" "$sha" && ! git merge-base --is-ancestor "$otherhead" "$head"; then
                    die "包含其他未整合任务：$other"
                fi
            done <"$state/slots"
        fi
        printf '%s %s %s %s\n' "$op" "$s" "$sha" "$head" >"$state/pending"
        event "BEGIN $op $s $sha $head"
        if ! git -C "$integ" -c merge.autoStash=false merge --no-ff --no-edit -m "merge($run): $s @ $sha" "$sha"; then
            die "整合暂停，保留现场。解决冲突后在 $integ 完成原合并提交，再重跑相同命令。"
        fi
    fi
    check_tree integrate
    result=$(head_of integrate)
    [ "$(git -C "$integ" show -s --format=%P "$result")" = "$before $sha" ] || die '合并父提交不符，保持暂停'
    [ "$sha" = "$(head_of "$s")" ] || die "交接期间任务分支被移动，暂停并复核"
    printf '%s\n' "$sha" >"$state/merged/$s"
    rm "$state/pending"
    event "ACCEPT $s $sha $result"
    printf '已整合 %s  %s\n' "$s" "$result"
    exit 0
fi
[ ! -e "$state/pending" ] && [ -z "$next" ] || die "队列尚未完成，下一项 $next"
[ "$#" -ge 1 ] && [ "$1" = "$head" ] || die '整合 SHA 不等于当前完整提交，需重新验收'
shift
while IFS= read -r s; do
    check_tree "$s"
    accepted=$(cat "$state/merged/$s")
    [ "$accepted" = "$(head_of "$s")" ] || die "整合后任务 $s 出现新提交，请复核并执行 revise"
    git merge-base --is-ancestor "$accepted" "$head" || die "整合版本遗漏 $s"
done <"$state/slots"
git diff --check "$base" "$head" || die '发现空白或冲突标记问题'
if git diff --quiet "$base" "$head"; then die '相对于基线没有有效改动'; fi
report_ok() {
    [ -f "$1" ] && [ ! -L "$1" ] && [ "$(sed -n '1p' "$1")" = "sha=$head" ] &&
      [ "$(sed -n '2p' "$1")" = tests=PASS ] && [ "$(sed -n '3p' "$1")" = outcome=PASS ] &&
      sed -n '4p' "$1" | grep -Eq '^evidence=[^[:space:]]'
}
github_repo() {
    command -v gh >/dev/null || die '需要已认证的 GitHub CLI'
    export GH_PROMPT_DISABLED=1
    case "$pushurl" in
        https://github.com/*) repo=${pushurl#https://github.com/};;
        git@github.com:*) repo=${pushurl#git@github.com:};;
        ssh://git@github.com/*) repo=${pushurl#ssh://git@github.com/};;
        *) die '仅支持标准 GitHub.com 同仓库操作';;
    esac
    repo=${repo%.git}
    [[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || die '无法核对 GitHub 仓库名'
}
private_only() {
    local info
    info=$(gh repo view "github.com/$repo" --json nameWithOwner,visibility,defaultBranchRef \
        --jq '[.nameWithOwner,.visibility,.defaultBranchRef.name] | @tsv') || die '无法核实私有仓库'
    [ "$info" = "$repo"$'\tPRIVATE\t'"${default#refs/heads/}" ] || die '仓库所有者、名称、私有状态或默认分支不符'
}
archive_report() {
    [ -f "$1" ] && [ ! -L "$1" ] && [[ "$1" != -* ]] &&
    awk -v sha="$head" '
      NR==1 && $0=="sha=" sha {n++}
      NR==2 && $0=="tests=PASS" {n++}
      NR==3 && /^outcome=(UNKNOWN|FAIL)$/ {n++}
      NR==4 && /^evidence=[^[:space:]]/ {n++}
      NR==5 && $0=="independent=YES" {n++}
      NR==6 && $0=="sanitized=YES" {n++}
      END {exit !(NR==6 && n==6)}' "$1"
}
case "$op" in
    verify)
        [ "$#" -eq 0 ] || die '参数过多'
        echo "本地 Git 结构检查通过 $head，仍须独立审查并登记结果"
        git diff --stat "$base" "$head";;
    gate)
        [ "$#" -eq 1 ] && [[ "$1" != -* ]] || die '需要验收记录文件路径'
        if [ -f "$state/gate" ]; then mv "$state/gate" "$state/gate.previous"; fi
        report_ok "$1" || die '验收记录缺失、未通过或版本不符，请查 workflow.md'
        cp "$1" "$state/gate.tmp"
        report_ok "$state/gate.tmp" || die '验收记录在复制时改变'
        mv "$state/gate.tmp" "$state/gate"
        event "GATE $head"
        echo "已登记本地复核 $head。未连接远端。";;
    publish|pr|archive)
        if [ "$op" = pr ]; then
            [ "$#" -eq 4 ] || die '需要远端、基线分支、OWNER/REPO 和脱敏的 PR 正文路径'
        elif [ "$op" = archive ]; then
            [ "$#" -eq 5 ] && [ "$5" = --allow-private-archive ] || die '缺少未通过成果归档的明确授权参数'
            archive_report "$4" || die '归档要求精确版本、测试通过、效果未通过或待验证、独立复核和脱敏记录'
            if [ -f "$state/gate" ]; then mv "$state/gate" "$state/gate.previous"; fi
            event "NOT_ACCEPTED $head"
            branch="research/$run/$head"
        else
            [ "$#" -eq 2 ] || die '需要远端名称和目标基线分支'
        fi
        remote=$1; target=$2
        [[ "$remote" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || die '远端名称非法'
        [[ "$target" != -* ]] && git check-ref-format "refs/heads/$target" && [ "$target" != "$branch" ] || die '基线分支不合法'
        [ "$op" = archive ] || report_ok "$state/gate" || die '当前版本没有有效的验收记录，禁止推送'
        if [ "$op" != archive ] && { [ -e "$common/outcome-v3/board.json" ] || [ -L "$common/outcome-v3/board.json" ]; }; then
            command -v python3 >/dev/null || die '已有 v3 队列，请先恢复 Python 3.9+'
            python3 -I -B "$scripts/queue.py" allow "$run" "$head" >/dev/null || die '队列状态不允许发布'
        fi
        fetchurl=$(git remote get-url --all "$remote") || die '远端不存在'
        pushurl=$(git remote get-url --all --push "$remote") || die '无法确认推送地址'
        [[ "$fetchurl" != *$'\n'* ]] && [ "$pushurl" = "$fetchurl" ] && [ -n "$pushurl" ] || die '多地址或读写端点不一致，请人工核对'
        [ "$(git config --bool --get "remote.$remote.mirror" || :)" != true ] || die '禁止镜像推送'
        if [ "$op" = archive ]; then
            github_repo
            [ "$repo" = "$3" ] || die '归档 OWNER/REPO 不匹配'
        fi
        dest="refs/heads/$branch"
        refs=$(git ls-remote --symref "$remote" HEAD "refs/heads/$target" "$dest") || die '无法读取远端状态'
        default=$(printf '%s\n' "$refs" | awk '$1=="ref:" && $3=="HEAD" {print $2}')
        [ "$default" != "$dest" ] || die '禁止推送远端默认分支'
        current=$(printf '%s\n' "$refs" | awk -v ref="refs/heads/$target" 'NF==2 && $2==ref{print $1}')
        [ -n "$current" ] && git merge-base --is-ancestor "$current" "$head" 2>/dev/null || die '基线缺失或已前进，需同步基线并重新验收'
        git merge-base --is-ancestor "$base" "$current" || die '远端基线与初始基线的历史不一致，请重新规划'
        if git merge-base --is-ancestor "$head" "$current" || git diff --quiet "$current" "$head"; then die '目标没有可发布的改动'; fi
        actual=$(printf '%s\n' "$refs" | awk -v ref="$dest" 'NF==2 && $2==ref{print $1}')
        endpoint=$(printf '%s\n' "$pushurl" | git hash-object --stdin)
        if [ -f "$state/destination" ]; then
            [ "$(cat "$state/destination")" = "$remote $target $endpoint" ] || die '任务的推送目标发生改变'
        fi
        if [ "$op" = archive ]; then
            [ ! -e "$state/pr-pending" ] || die '存在未确认的 PR 操作'
            [[ "$default" = refs/heads/* ]] && [ -z "$actual" ] || die '未确认默认分支或归档已存在，只允许新建'
            private_only
            [ "$head" = "$(head_of integrate)" ] && archive_report "$4" || die '整合版本或归档证据已变更'
            printf '%s %s %s\n' "$remote" "$target" "$endpoint" >"$state/destination"
            event "ARCHIVE_ATTEMPT $remote $branch $head"
            # An empty expected value is a create-only lease. Never overwrite an existing ref.
            git -c push.followTags=false push --no-follow-tags --recurse-submodules=no \
                "--force-with-lease=$dest:" "$remote" "$head:$dest" || die '归档状态未确认，先核查远端，勿盲目重试'
            after=$(git ls-remote "$remote" "$dest") || die '归档可能已上传，未能回读'
            [ "$after" = "$head"$'\t'"$dest" ] || die '归档可能已上传，版本未确认'
            event "ARCHIVE_REF $remote $branch $head"
            private_only
            printf '%s %s %s\n' "$remote" "$branch" "$head" >"$state/archived"
            event "ARCHIVED $remote $branch $head"
            echo "已核对私有归档 $remote $branch。效果仍未通过，不创建 PR。"
            exit 0
        fi
        if [ "$op" = pr ] || [ -f "$state/pr" ]; then
            github_repo
            if [ "$op" = pr ]; then
                [ "$repo" = "$3" ] || die '目标 OWNER/REPO 不匹配'
                [ -f "$state/pushed" ] && [ "$(cat "$state/pushed")" = "$head" ] && [ "$actual" = "$head" ] || die '请先核实并推送通过验收的确切版本'
            fi
            find_pr() {
                gh pr list --repo "github.com/$repo" --head "$branch" --state all --limit 100 \
                  --json number,state,baseRefName,headRefName,headRefOid,isCrossRepository,url \
                  --jq '.[] | select(.isCrossRepository == false) | [.number,.state,.baseRefName,.headRefName,.headRefOid,.url] | @tsv'
            }
            row=$(find_pr) || die '查询 PR 失败，请先确认访问权限'
            if [ -z "$row" ]; then
                [ ! -e "$state/pr" ] || die '已登记的 PR 无法查到，禁止重复创建'
                [ "$op" = pr ] && [ ! -e "$state/pr-pending" ] || die '上一次创建 PR 的结果不明，先在 GitHub 核对'
                [[ "$4" != -* ]] && [ -s "$4" ] && [ -f "$4" ] && [ ! -L "$4" ] || die '需要已脱敏并核对过的 PR 正文文件'
                printf '%s\n' "$head" >"$state/pr-pending"
                gh pr create --repo "github.com/$repo" --head "$branch" --base "$target" --draft \
                   --title "[$run] Integration review" --body-file "$4" || die 'PR 提交未确认，请先查询状态，不能盲目重试'
                row=$(find_pr) || die '创建后未能回读 PR，请先核查'
            fi
            [[ -n "$row" && "$row" != *$'\n'* ]] || die 'PR 结果为空或不唯一，请人工核查'
            read -r prnum prstatus prbase prhead prsha prurl <<< "$row"
            [[ "$prnum" =~ ^[0-9]+$ ]] && [ "$prstatus" = OPEN ] && [ "$prbase" = "$target" ] && [ "$prhead" = "$branch" ] && [ "$prsha" = "$actual" ] || die 'PR 已关闭、基线或头提交不符，请先复核'
            if [ -e "$state/pr" ]; then
                [ "$(cat "$state/pr")" = "$prnum" ] || die '已登记的 PR 编号发生变化'
            fi
            if [ "$op" = pr ]; then
                printf '%s\n' "$prnum" >"$state/pr"
                if [ -f "$state/pr-pending" ]; then rm "$state/pr-pending"; fi
                event "PR $prnum $prsha"
                printf '已核对唯一的开放 PR %s  %s。仍需核对 CI 和用户验收。\n' "$prurl" "$prsha"
                exit 0
            fi
        fi
        [ ! -e "$state/pr-pending" ] || die '上次创建 PR 尚未确认，请先核对'
        if [ "$actual" != "$head" ]; then
            if [ -f "$state/pushed" ]; then
                [ "$actual" = "$(cat "$state/pushed")" ] || die '远端整合分支已变动，停止推送并核对'
            else
                [ -z "$actual" ] || die '远端已有未登记的同名分支'
            fi
            [ -z "$actual" ] || git merge-base --is-ancestor "$actual" "$head" || die '非快进更新'
            [ "$head" = "$(head_of integrate)" ] || die '整合版本变化'
            printf '%s %s %s\n' "$remote" "$target" "$endpoint" >"$state/destination"
            git -c push.followTags=false push --no-follow-tags --recurse-submodules=no "$remote" "$head:$dest" || die '推送未确认，重新查询远端后再决定'
        fi
        after=$(git ls-remote "$remote" "$dest" "refs/heads/$target") || die '回读失败，禁止盲目重推'
        [ "$(printf '%s\n' "$after" | awk -v ref="$dest" 'NF==2 && $2==ref{print $1}')" = "$head" ] || die '远端版本未确认'
        printf '%s %s %s\n' "$remote" "$target" "$endpoint" >"$state/destination"
        printf '%s\n' "$head" >"$state/pushed"
        event "PUSH $remote $branch $head"
        [ "$(printf '%s\n' "$after" | awk -v ref="refs/heads/$target" 'NF==2 && $2==ref{print $1}')" = "$current" ] || die '已推送但基线同时变化，暂停 PR 流程并重新验证'
        echo "远端已核对 $remote $branch $head。此命令未创建或合并 PR。";;
esac
