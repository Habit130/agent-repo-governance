---
name: wait-on-pr
description: Arm a Builder or Reviewer PR wait in Codex Desktop Local, the Antigravity desktop app, Claude Code, deepseekharness Desktop or OpenCode. Handle its notice or habit’s manual continuation.
---

# Wait on a PR

Use the installed helper in the assigned conversation and worktree for the assigned PR.
Follow the repository’s waiting rules for this harness. If they do not enable this route,
stop and report the outstanding condition. Keep the app’s current sandbox and approvals.
Codex defaults to `--harness codex`. In Antigravity append `--harness antigravity` to both
commands; in Claude Code append `--harness claude`; in deepseekharness append `--harness dsh`;
in OpenCode append `--harness opencode`.

The helper reads GitHub read-only with capped exponential backoff (15s, 30s, 60s, 120s,
240s, then every 300s) under a wall-clock deadline, so machine sleep counts. `role` and
`merge` waits expire after 50 minutes, inside the one-hour prompt cache; `codex` expires
after 30 and `copilot` after 15. At the deadline it emits one completion notice while the
cache is warm; the woken session reports what it still awaits, keeps its worktree and
stops. It never re-arms or sends a heartbeat.

## On entry

An **Antigravity idle reminder** (about every 30 awake minutes) requires zero tool calls.
Leave the waiter running and end the turn. Handle a matching
`wait-on-pr OWNER/REPO#NUMBER event=EVENT nonce=UUID` from Antigravity, Claude Code,
deepseekharness or OpenCode, and the queued Codex completion, as a completion. A replaced
task’s exit without this line leaves the current waiter running. Manual “继续” or “continue”
from habit in the original conversation takes precedence over a delayed completion.

On first entry, manual continuation or matching completion, run:

```sh
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" stop OWNER/REPO NUMBER
```

For completion only, use `stop OWNER/REPO NUMBER --notice UUID` with the notice’s nonce. Use the normal Codex
sandbox. For **every** Antigravity stop, including startup cleanup, use a foreground
`run_command` with `BypassSandbox: true` under the Auto preset’s normal approval flow.
The whole installed helper runs outside the sandbox and updates the private wait directory
without contacting GitHub.

| Stop result | Action |
| --- | --- |
| `stopped` | Proceed on first entry, manual continuation or startup cleanup. |
| Validated event | On completion use the returned `change`, `merged`, `closed` or `deadline`. |
| `late or duplicate` | End the turn with the current waiter untouched. |

On failure or unexpected output, report the outstanding condition and stop.
After validation reread the assigned PR on GitHub. Follow current role rules, including
same-head replies even with a successful status. Confirm merge or closure there. On a
deadline report the outstanding condition, keep the worktree and stop. On manual continuation
or change, re-arm only if still needed.

## Arm after the last GitHub write

Finish replies, resolutions and evidence edits. Name the PR and wait kind.

| Kind | Deadline |
| --- | --- |
| `copilot` | 15 minutes |
| `codex` | 30 minutes |
| `role` | 50 minutes |
| `merge` | 50 minutes |

A `role` wait is broad and wakes on any change. Name a direction for a Builder–Reviewer
handoff, so a mid-round write cannot wake the caller before the other role finishes.

| Direction | Caller | Wakes on |
| --- | --- | --- |
| none | Any `role` or `codex` or `copilot` wait | Any change on the PR. |
| `--direction review` | Builder waiting for Reviewer | A new or updated `Reviewer` commit status on the current head (a new head that drops a previously present status also wakes), a new Merge summary from the agent account or the repository owner’s account, a comment by the repository owner’s account (habit), merge, close or deadline. |
| `--direction builder` | Reviewer waiting for Builder | A new or edited Evidence comment from the agent account bound to the current head (opening with a head marker or an Evidence heading, and the head SHA in the body), a comment by the repository owner’s account (habit), merge, close or deadline. |

A `merge` wait wakes on merge, close, a comment by the repository owner’s account (habit),
a changed head, status or review, or the deadline. An owner comment is a comment by the
login in `repository.owner.login`, which is habit’s account in a governed repository. A
Merge summary or Evidence marker counts only when the agent account or that owner wrote it.

```sh
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" arm OWNER/REPO NUMBER KIND
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" arm OWNER/REPO NUMBER role --direction review
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" arm OWNER/REPO NUMBER role --direction builder
```

- **Antigravity**. Start one native background `run_command` under Auto with
  `WaitMsBeforeAsync: 500`, `IsDaemon: false`, and `BypassSandbox: true`. Omit
  `NotificationTimeoutSeconds`. Describe the scope for normal approval. The installed
  helper runs outside the sandbox, reads GitHub via the machine account’s `gh`, writes its
  private wait directory and prints one completion line.
- **Codex Desktop Local**. Use one native background `exec_command` with
  `yield_time_ms: 1000`, `sandbox_permissions=require_escalated` and no persistent prefix
  rule. Name the PR, deadline, GitHub reads and one queued notice with resume to this chat
  in the justification.
- **Claude Code**. Use one native background Bash command running the same arm line. The
  helper gates the conversation on `CLAUDE_CODE_SESSION_ID`, writes its private wait
  directory, prints one completion line and exits; that completion reaches this
  conversation. Run a foreground stop before acting on the PR after a completion.
- **deepseekharness Desktop**. Use one native background `bash` command
  (`run_in_background`) running the same arm line with `--harness dsh`. The helper gates
  the conversation on `DSH_SESSION_ID`, writes its private wait directory, prints one
  completion line and exits; that completion wakes this conversation. The wake was verified
  under `danger-full-access`; a narrower sandbox that refuses the start stops and reports.
  Run a foreground stop before acting on the PR after a completion.
- **OpenCode**. Use one native background `shell` command running the same arm line with
  `--harness opencode`. The helper gates the conversation on `OPENCODE_SESSION_ID`, writes
  its private wait directory, prints one completion line and exits; that completion wakes
  this conversation. Run a foreground stop before acting on the PR after a completion.

Until `Armed`, exit or the startup limit, poll the original task in bounded intervals
with Antigravity `manage_task` status, the original Codex terminal, the Claude Code
background task, the deepseekharness background job or the OpenCode background shell job.
`Registration nonce=UUID` alone does not confirm startup. On a successful Antigravity,
Claude Code, deepseekharness or OpenCode exit without a completion line, end the turn.
Codex receives its completion in the queued chat message.

Allow one retry after the first `Baseline unavailable`. A second reaches the startup
limit. On `Recheck GitHub`, reread the PR after `Armed` for activity during recovery.
At the limit, on recheck failure, or when the recheck finds work, use
`stop OWNER/REPO NUMBER --registration UUID` with this task’s registration nonce. Require
`stopped` before acting. Apply the stop table above. Report unavailable evidence and stop.
Once armed and still waiting, end the turn with the task running.

A denied command, missing or conflicting identity or other startup failure ends the attempt.
Report the cause and outstanding condition. Codex may poll at most five minutes at a time or
stop. Only a resumed conversation confirms a wake. Never resend or re-arm solely because
delivery is ambiguous.
