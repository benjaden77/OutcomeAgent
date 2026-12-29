# OutcomeAgent

**English** · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md)

**Give Codex an outcome and a way to verify it.** OutcomeAgent v3 coordinates development in one local Codex conversation on macOS. A planner splits the work, builders make isolated changes, and separate agents test the result and review the evidence.

A CSV export can pass every unit test and still drop page two. Ask the verifier to reopen the file and match every ID against the filtered records. If one is missing, the team has a reproducible failure to fix.

| Component | What you get | Where it runs |
| --- | --- | --- |
| [OutcomeAgent v3](outcome/guide.md) | Six engineering roles, a task queue, Git worktrees and PR checks | Install once per Codex home |
| [QuantRoles 1.0](QuantRoles/README.md) | Six research roles and eight tools for Taiwan and US equities | Optional, per project |
| [QuantLab v14](QuantLab/README.md) | An offline catalog of 184 candidate features, 66 labels and 37 model or method cards | Open directly from the clone |

All three editions of this guide cover the same workflow. Agent instructions, installer messages, technical manuals and the research catalog are primarily in Simplified Chinese. You can request replies in your preferred language.

## 1. Install on macOS

Use a local Codex client with custom subagents and the system Bash. Keep this clone outside your application repository. The installer works without Python. The queue and PR watcher use Python 3.9+. For worktrees, use Git 2.28+ and a repository with an initial commit.

```bash
mkdir -p "$HOME/Developer"
git clone https://github.com/benjaden77/OutcomeAgent.git "$HOME/Developer/OutcomeAgent"
cd "$HOME/Developer/OutcomeAgent"
less install.sh
```

Press **q** to exit the preview. Read [the global rules](rules.md) before installing. If you already have a clone, use that folder and skip the clone step.

```bash
/bin/bash install.sh --install && /bin/bash install.sh --check
```

The installer uses `CODEX_HOME` or `~/.codex`. It installs six TOML files under `agents/`, copies helpers to `outcome/`, and manages a marked section of `AGENTS.md` and any existing nonempty `AGENTS.override.md`. It backs up changes under `outcome-backup.*` and leaves `config.toml` alone. No administrator access or GitHub sign-in is required for installation.

## 2. Verify that Codex loaded the roles

Open a **new local chat in your own project**. Paste this message in Codex.

```text
OutcomeAgent v3, read-only exercise. Reply in English.
Delegate independently to integration_planner and outcome_reviewer.
A reading app says “Saved” on page 37. After restart it opens on page 1
and the note is gone. Unit tests pass. What evidence would you check?
Name the agents actually invoked and give a verdict. No writes, network,
task queue or worktrees.
```

Look for both delegations in the activity log. A useful review checks the restored page and the note separately and rejects the result. A successful `--check` confirms the installed files. A live delegation confirms the client loaded the roles. If delegation fails, check the Codex home, project overrides and client support.

Invoke **OutcomeAgent v3** in plain language. The installer does not register a `$outcome-agent` shortcut, start a scheduler or connect separate chats.

**Two local chats on a Mac** · [Set up independent review](handoff/README.md) with separate developer and reviewer roles. The optional bridge keeps a local evidence manifest and returns requested changes to the developer.

## 3. Run a bounded development task

```text
OutcomeAgent v3, fix CSV export in this project. Include every page of the
active filter and exclude other users’ records. Reproduce the bug first.
Use isolated local worktrees. Have another agent reopen the CSV and check
the exact IDs, count, total and an empty result. Review the same commit.
Allow 6 attempts, at most 2 tasks at once. Do not push. Report the commit,
evidence and remaining risks.
```

| Role | Responsibility |
| --- | --- |
| `integration_planner` | Map dependencies, write boundaries and integration order |
| `outcome_researcher` | Investigate evidence and propose a small testable experiment |
| `outcome_builder` | Reproduce, implement and run developer checks |
| `outcome_verifier` | Independently retest the user path, counterexamples and regressions |
| `outcome_reviewer` | Compare the same revision with the original acceptance criteria |
| `outcome_github` | Inspect PRs, CI and review status in read-only mode |

The main chat owns the queue and integration. Use **Swarm** for independent changes, **Arena** to compare alternatives from one baseline, or **Hillclimb** to improve a metric while keeping correctness checks fixed. The default plan allows six attempts with two tasks in flight. Candidates and retries consume that budget.

**Resume** by naming the plan and asking Codex to check the queue, revisions, active owners and remaining attempts. Keep one coordinator per plan.

**GitHub delivery** is optional. Remote workflows require push access and an authenticated GitHub CLI (`gh`). Give the main chat an explicit repository, base branch and permission to push an accepted integration branch and create or update its draft PR. Ask it to check CI against the latest commit. Merging and deployment require separate instructions. See the [Git workflow](outcome/workflow.md).

## 4. Try the optional research tools

### QuantRoles · project installation

Run these commands **from the root of a separate research project** containing `.git` or `AGENTS.md`. Adjust the clone path if needed. Use Python 3.9+ with IANA time zone data.

```bash
OA="$HOME/Developer/OutcomeAgent"
python3 -I -B "$OA/QuantRoles/install.py" --install
python3 -I -B "$OA/QuantRoles/install.py" --check
```

This writes project instructions, `.codex/agents/quant_*.toml` and `.outcome-quant/`. Review local changes before committing. In a new local chat, try this read-only request.

```text
OutcomeAgent v3, ask quant_data and quant_risk to audit the data we have.
Separate stock selection from high-frequency execution. Explain what five
levels of quotes can prove about cancellations. No downloads, writes,
training, backtests or orders. Reply in English.
```

### QuantLab · offline lookup

From the clone, open the local HTML file or run the Python 3.10+ standard-library queries.

```bash
cd "$HOME/Developer/OutcomeAgent"
open QuantLab/methods.html
python3 -I -B QuantLab/plan.py route HF01
python3 -I -B QuantLab/plan.py route MF04
python3 -I -B QuantLab/plan.py pipeline QF10
```

`HF01` and `MF04` show high- and medium-frequency research routes. `QF10` explains how to investigate accepted orders with zero fills. These queries read local definitions. Catalog entries describe research options. They provide no evidence of trained models or profitability.

**Try a synthetic example** without installing either extension. Run both commands from the clone.

```bash
python3 -I -B QuantRoles/tools/opening.py QuantRoles/examples/opening_demo.jsonl --as-of 2025-05-06T09:00:00+08:00
python3 -I -B QuantRoles/tools/opening.py QuantRoles/examples/opening_demo.jsonl --as-of 2025-05-06T09:00:00.030+08:00
```

The first view should show an unknown opening trade. The second should show 4,000 shares at 100. The 30 ms gap tests when information becomes available. Keep market data, credentials and private experiment logs outside this repository. The suite does not place live orders.

## 5. Test, update or remove

Run these offline checks from the clone. Core Git tests use temporary local repositories and a mock GitHub CLI. The two QuantLab patterns cover documentation and planning checks only.

```bash
python3 -I -B -m unittest discover -s tests
python3 -I -B -m unittest discover -s QuantRoles/tests
python3 -I -B -m unittest discover -s QuantLab/tests -p 'test_*_docs.py'
python3 -I -B -m unittest discover -s QuantLab/tests -p 'test_*_plan.py'
```

- **Update** the clone with `git pull --ff-only`, review changes and repeat the core install and check. Check QuantRoles separately and keep the original installer until the update is verified. QuantLab reads directly from the clone.
- **Conflicts** stop installation. Back up local edits and compare the named file with the packaged version before retrying. Run the checks in the same environment as Codex.
- **Remove QuantRoles** from the target project root with `python3 -I -B "$HOME/Developer/OutcomeAgent/QuantRoles/install.py" --remove`.
- **Remove the core** from the clone with `/bin/bash install.sh --remove`. This removes matching managed files and sections. Project history, worktrees and backups remain.

## Reference

[Examples](outcome/examples.md) · [Acceptance cases](cases.md) · [Playbooks](outcome/playbooks.md) · [Detailed guide](GUIDE.zh-CN.md) · [Configuration and maintenance](CodexGlobal.md) · [Research pipeline](QuantLab/PIPELINE.md)

The workflow draws inspiration from Lauren Tan’s [pstack](https://github.com/cursor/plugins/blob/main/pstack/README.md). OutcomeAgent runs independently of pstack and Cursor.
