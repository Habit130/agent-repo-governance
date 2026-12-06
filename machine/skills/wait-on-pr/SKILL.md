---
name: wait-on-pr
description: Arm a Builder or Reviewer PR wait in Codex Desktop Local or the Antigravity desktop app. Handle its notice or habit’s manual continuation.
---

# Wait on a PR

Use the installed helper in the assigned conversation and worktree for the assigned PR.
In Antigravity, follow the repository’s waiting rules. If they do not enable this route,
stop and report the outstanding condition. Keep the app’s current sandbox and approvals.
Codex defaults to `--harness codex`. Append `--harness antigravity` to both commands in Antigravity.

## On entry

An **Antigravity idle reminder** (about every 30 awake minutes) requires zero tool calls.
Leave the waiter running and end the turn. Handle a matching
`wait-on-pr OWNER/REPO#NUMBER event=EVENT nonce=UUID` as a completion. A replaced task’s
exit without this line leaves the current waiter running. Manual “继续” or “continue” from
habit in the original conversation takes precedence over a delayed completion.

On first entry, manual continuation or matching completion, run:

```sh
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" stop OWNER/REPO NUMBER
```

For completion only, use `stop OWNER/REPO NUMBER --notice UUID` with the notice’s nonce. Use the normal Codex
sandbox. For **every** Antigravity stop, including startup cleanup, use a foreground
`run_command` with `BypassSandbox: true` under the Auto preset’s normal approval flow.
The whole installed helper runs outside the sandbox and updates the private wait directory without contacting GitHub.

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
| `role` | 24 hours |
| `merge` | 24 hours |

```sh
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" arm OWNER/REPO NUMBER KIND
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

Until `Armed`, exit or the startup limit, poll the original task in bounded intervals
with Antigravity `manage_task` status or the original Codex terminal.
`Registration nonce=UUID` alone does not confirm startup. Handle an Antigravity completion
through **On entry**. On a successful Antigravity exit without a completion line, end the
turn. Codex receives its completion in the queued chat message.

Allow one retry after the first `Baseline unavailable`. A second reaches the startup
limit. On `Recheck GitHub`, reread the PR after `Armed` for activity during recovery.
At the limit, on recheck failure, or when the recheck finds work, use
`stop OWNER/REPO NUMBER --registration UUID` with this task’s registration nonce. Require
`stopped` before acting. Apply the stop table above. Report unavailable evidence and stop.
Once armed and still waiting, end the turn with the task running.

A denied command, missing or conflicting identity or other startup failure ends the attempt. Report the
cause and outstanding condition. Codex may poll at most five minutes at a time or stop.
Only a resumed conversation confirms a wake. Never resend or re-arm solely because delivery is ambiguous.
