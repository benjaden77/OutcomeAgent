# Two local chats, one project

**English** · [简体中文](README.zh-CN.md) · [繁體中文](README.zh-TW.md) · [OutcomeAgent](../README.md)

The existing Codex chat gathers evidence and implements authorized changes. A separate ChatGPT Work chat evaluates the evidence independently and sends corrections back. Both use the same Mac folder and exchange records in `.outcome-control/`. No changes to the global v3 installation are needed.

## 1. Initialize once

Use Python 3.9+ and two desktop chats that can run local commands in the same project root. Select the same checkout, even if developers later use isolated worktrees. Replace the project path below and run from the OutcomeAgent clone.

```bash
PROJECT="$HOME/Developer/your-project"
python3 -I -B handoff/bridge.py init --project "$PROJECT" --mode inspect --limit 10
```

The default objective is to audit the latest real delivery. Add `--goal 'Objective, acceptance criteria and scope'` at initialization to narrow it. The installer refuses to overwrite an existing control folder. It copies the bridge and both role instructions and stores a local objective and journal. Desktop schedules must be set up separately.

- `inspect` limits both roles to reading existing evidence and writing handoff records.
- `local` permits only expressly authorized local changes by the developer. Keep the existing v3 queue and its budget. Stop when either limit is reached.
- Neither mode authorizes data downloads, training, backtesting, pushing, deployment or live trading. Approval closes the current objective.

## 2. Send one message per chat

**Developer** · Send in the existing local Codex chat.

```text
Create a scheduled task in this chat every 15 minutes, using this local
project root. On each run read .outcome-control/DEVELOPER.md and follow
it once. Claim only developer. Honor WAIT and pause. Never reset budgets,
restart old work or publish. Disable only this schedule at a terminal
phase or tell me once if you cannot. Avoid duplicate schedules. Confirm
the actual location and registration. If supported, process the first
real handoff now. Skip demos. Reply in English.
```

**Reviewer** · Start a new ChatGPT Work desktop chat in the same folder. Keep the development chat and its conclusions out of the new conversation.

```text
Create a scheduled task in this chat every 15 minutes, using this local
project root. On each run read .outcome-control/REVIEWER.md and follow
it once. Claim only reviewer. Record your independent assessment before
reading the developer summary. Request revisions, approve or block within
scope. Never edit code or start a new phase. Honor WAIT and pause. Disable
only this schedule at a terminal phase or tell me once if you cannot.
Avoid duplicates. Confirm the location and registration. If supported,
check for a real delivery now. Skip demos. Reply in English.
```

Confirm that each task is registered in the desktop app with the correct folder. If needed, select a supported interval. Stop if local execution or scheduling is unavailable. A web-only schedule cannot access this Mac folder. Keep the Mac awake, online and the app open. Polling can consume usage allowances. See [scheduled tasks](https://learn.chatgpt.com/docs/automations) and [local file access](https://learn.chatgpt.com/docs/use-chatgpt-for-work).

## 3. Inspect progress

Run from the actual project root.

```bash
python3 -I -B .outcome-control/bridge.py status
```

`last_poll` shows the most recent active poll per role in UTC. It confirms past calls only. The round counter advances only on a new developer claim.

| Phase | Meaning |
| --- | --- |
| `READY` | Awaiting the first claim or a requested revision |
| `DEVELOPING` | The developer holds a ticket |
| `READY_FOR_REVIEW` | Evidence manifest submitted |
| `REVIEWING` | The reviewer sees evidence without the development summary |
| `FINALIZING` | The initial finding is recorded and the summary is available |
| `APPROVED` | The current objective passed |
| `BLOCKED`, `EXHAUSTED`, `STALE` | Missing prerequisites, budget spent or changed evidence. Dispatch stops. |

A `REVISE` decision becomes the developer’s next `request`. An adverse first verdict prevents immediate approval. The bridge uses a file lock, one-time tickets and atomic updates. The manifest records relative paths and SHA-256 digests for 1–64 regular project files. The bridge checks them on review claim, first verdict and final decision. Only listed files are covered. Keep development conclusions out of the raw evidence.

## 4. Owner controls and privacy

From the project root, the project owner can use these commands.

| Action | Command |
| --- | --- |
| Pause handoffs | `python3 -I -B .outcome-control/bridge.py pause` |
| Resume a paused nonterminal plan | `python3 -I -B .outcome-control/bridge.py resume` |
| View the final report | `python3 -I -B .outcome-control/bridge.py report` |

Pausing does not kill work in progress. An active claim older than two hours raises one warning without reassigning work. If a ticket is lost, pause, confirm that both chats are idle and run `printf '%s\n' 'reason' | python3 -I -B .outcome-control/bridge.py recover --round 2` using the actual round number. This invalidates the old ticket without refunding attempts. Use `resume` if budget remains. After a terminal state, stop both schedules before archiving the control directory or starting another plan.

The bridge uses only local files. Its nested `.gitignore` excludes control records from normal Git staging. Never force-add them. Both chats share the same OS account. Blind review is a workflow convention. It cannot enforce separate filesystem permissions or erase prior chat context. Only use materials approved for the model service. Keep secrets, account information and restricted market data out of the handoff. Stronger separation requires independent access controls.

[Developer](DEVELOPER.md) · [Reviewer](REVIEWER.md) · [Bridge](bridge.py) · [Guard tests](test_guards.py)
