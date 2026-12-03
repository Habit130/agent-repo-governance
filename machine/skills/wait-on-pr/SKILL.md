---
name: wait-on-pr
description: Arm a Builder or Reviewer PR wait in Codex Desktop Local or the Antigravity desktop app. Handle its notice or habit’s manual continuation.
---

# Wait on a PR

Use the installed helper in the assigned conversation and its worktree. Take the repository
and PR from the role assignment. The helper reads the conversation UUID from the process
environment. Codex uses `CODEX_THREAD_ID`. Antigravity uses `ANTIGRAVITY_CONVERSATION_ID`
and requires `--harness antigravity` on both `arm` and `stop`.

## On entry

- **Antigravity idle reminder** (about every 30 awake minutes): leave the waiter running,
  make zero tool calls and end the turn.
- **Completion**: look for the helper's line `wait-on-pr OWNER/REPO#NUMBER event=EVENT nonce=UUID`
  for the assigned PR. An `Armed` line is startup output. A replaced task can exit with no
  completion line. Ignore that exit and leave the current waiter running.
- **Manual continuation**: if a network interruption stalled the wake, habit can say
  “继续” or “continue” in the original conversation. Use manual continuation even when
  the app also shows a delayed completion. Handle the current GitHub state once.

On first entry, manual continuation or a matching completion, run the following in the
normal sandbox. In Antigravity append `--harness antigravity`. For a completion only,
also append `--notice UUID` with its nonce.

```sh
/usr/bin/python3 -I "$HOME/.agents/skills/wait-on-pr/wait_on_pr.py" stop OWNER/REPO NUMBER
```

If the result is `late or duplicate`, ignore the notice and leave any newer waiter running.
Otherwise reread the assigned PR on GitHub. Apply the role's current rules, including
same-head replies even with a successful status. Confirm a merge or closure on GitHub.
On a validated deadline, report the outstanding condition, keep the worktree and stop.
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
  `IsDaemon: false`, and `BypassSandbox: true` for the read-only GitHub access. Omit
  `NotificationTimeoutSeconds`. Use the normal approval flow for this command. The helper
  prints one completion line and exits so the app can wake the original conversation.
- **Codex Desktop Local**: run the command as shown in one native background terminal
  with `exec_command`, initial `yield_time_ms: 1000`, `sandbox_permissions=require_escalated`
  and no persistent prefix rule. Name the PR, deadline, GitHub reads and one queued
  notice with resume to this chat in the justification.

Before yielding, check output from the same task until it prints `Armed` with the baseline,
or exits. Handle a completion already present using **On entry**. A failed GitHub read
retries at the next interval. If startup reports `Recheck GitHub`, reread the PR after
`Armed`: activity during failed reads may already be in the baseline. Stop the waiter
before acting on anything found. If the baseline remains unavailable or the recheck fails,
stop that registration and report what the role still waits for. Once armed and still
waiting, end the turn with the task running.

Missing or conflicting identity, a denied arming request or any other startup failure
ends that attempt. Report the cause and outstanding condition. Codex can use its current
fallback (poll at most five minutes at a time, or stop). The private receipt records the
delivery attempt. Only a resumed conversation can confirm a wake.
