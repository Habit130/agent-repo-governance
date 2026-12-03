---
name: wait-on-pr
description: Arm a Builder or Reviewer PR wait in Codex Desktop Local or the Antigravity desktop app. Handle its notice or habit’s manual continuation.
---

# Wait on a PR

In Antigravity, use this route when the repository's waiting rules enable it or when
habit explicitly assigns the real-PR trial with `wait-on-pr` in the role's start
instruction. For other Antigravity waits, follow the repository's stop-and-report rule.

Use the installed helper in the assigned conversation and its worktree. Take the repository
and PR from the role assignment. The helper reads the conversation UUID from the process
environment. Codex uses `CODEX_THREAD_ID`. Antigravity uses `ANTIGRAVITY_CONVERSATION_ID`
and requires `--harness antigravity` on both `arm` and `stop`. Keep each app's current
settings, sandbox and approval mode. A denied command ends that attempt.

## On entry

- **Antigravity idle reminder** (about every 30 awake minutes): leave the waiter running,
  make zero tool calls and end the turn.
- **Completion**: look for the helper's line `wait-on-pr OWNER/REPO#NUMBER event=EVENT nonce=UUID`
  for the assigned PR. An `Armed` line is startup output. A replaced task can exit with no
  completion line. Ignore that exit and leave the current waiter running.
- **Manual continuation**: if a network interruption stalled the wake, habit can say
  “继续” or “continue” in the original conversation. Use manual continuation even when
  the app also shows a delayed completion. Handle the current GitHub state once.

On first entry, manual continuation or a matching completion, run the following command.
For a completion only, append `--notice UUID` with its nonce.

```sh
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" stop OWNER/REPO NUMBER
```

In Codex, run `stop` in the normal sandbox. For every Antigravity `stop`, including
startup cleanup, append `--harness antigravity` and use one foreground `run_command`
with `BypassSandbox: true` under the existing Auto preset's normal approval flow.
The whole installed helper runs outside the sandbox. This command reads and updates
the private wait directory locally. It makes no GitHub request.

Proceed only after a successful stop. On first entry or manual continuation, require
`stopped`. On completion, take the event from the validated receipt returned by
`stop --notice`: `change`, `merged`, `closed` or `deadline`. For `late or duplicate`,
ignore the notice and leave the current waiter running. If the command fails or its
result is unexpected, report the outstanding condition and end the turn there.

After validation, reread the assigned PR on GitHub. Apply the role's current rules,
including same-head replies even with a successful status. Confirm a merge or closure
on GitHub. On a deadline, report the outstanding condition, keep the worktree and stop.
On manual continuation or a change, arm a fresh wait only if still needed.

## Arm after the last GitHub write

Finish the role's replies, resolutions and evidence edits. Name the assigned PR and wait
kind. Use `copilot` for 15 minutes, `codex` for the Codex review bot (30 minutes), or
`role` or `merge` for 24 hours. The helper reads GitHub as the machine agent every
60 seconds and makes no model calls.

```sh
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" arm OWNER/REPO NUMBER KIND
```

- **Antigravity desktop app**: append `--harness antigravity`. Start one native background
  `run_command` under the existing Auto preset, with `WaitMsBeforeAsync: 500`,
  `IsDaemon: false`, and `BypassSandbox: true`. Omit `NotificationTimeoutSeconds`.
  Use the normal approval flow for this command. Describe the full scope: the installed
  helper runs outside the sandbox, reads GitHub through the machine account's `gh`,
  writes its private wait directory, and prints one completion line before exiting.
- **Codex Desktop Local**: run the command as shown in one native background terminal
  with `exec_command`, initial `yield_time_ms: 1000`, `sandbox_permissions=require_escalated`
  and no persistent prefix rule. Name the PR, deadline, GitHub reads and one queued
  notice with resume to this chat in the justification.

Stay in the arming turn until the same task prints `Armed`, exits, or reaches the
startup limit below. If the initial
command returns a running task, poll its output in bounded intervals: use `manage_task`
status on the original Antigravity handle or read the original Codex terminal. A
registration nonce alone is insufficient. If an Antigravity completion is already
present, handle it through **On entry**. If Antigravity exits successfully without a
completion line, leave the current registration alone and end the turn. Codex receives
its completion in the queued chat message.

After the first failed baseline read, allow one retry at the next interval. A second
`Baseline unavailable` message reaches the startup limit. If startup reports `Recheck GitHub`,
reread the PR after `Armed`: activity during failed reads may already be in the baseline.
If startup reaches that limit, the recheck fails, or the recheck finds work to do,
append `--registration UUID` to the stop command, using this task's initial
`Registration nonce=UUID`. Require `stopped` before acting. On `late or duplicate`,
end the turn. For unavailable evidence, report the outstanding condition and stop.
Once armed and still waiting, end the turn with the task running.

Missing or conflicting identity, a denied arming request or any other startup failure
ends that attempt. Report the cause and outstanding condition. Codex can use its current
fallback (poll at most five minutes at a time, or stop). The private receipt records the
delivery attempt. Only a resumed conversation can confirm a wake. Never resend a notice
or re-arm either route solely because delivery is ambiguous.
