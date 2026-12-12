# Machine and skill copies

Start with [Build and verification](../agents/build.md) for the ordered checks and
habit-only commands. This reference describes the current state.

Run `python3 machine/scripts/machine.py --help` for commands. They print Chinese reports and exit 0
when nothing failed, 1 when an item or line failed or the wizard stopped at a step, and 2 on a
refusal. The forward-only check precedes all writes. `machinelib/__init__.py` names the layout; `install.py`'s and
`wizard.py`'s docstrings give the steps.

- **The ready command**: see [habit-only commands](../agents/build.md#commands-only-habit-runs).
- **The account wizard command**: see [habit-only commands](../agents/build.md#commands-only-habit-runs).

  It reads each login with `gh auth status --hostname github.com --active --json hosts`. From
  gh 2.98.0's source (`pkg/cmd/auth/status/status.go`, `internal/config/config.go`, read
  2026-11-04): with `--json` it always exits 0, no login prints `{"hosts":{}}`, the token is
  dropped from the output, a keychain token's `tokenSource` is `keyring`, a plain-text one's
  the `hosts.yml` path, and `scopes` is the `X-OAuth-Scopes` header, comma-separated.
  `gh auth login --web` stays interactive on a terminal and may ask whether to set up git's
  credential; either answer is fine, since the wizard runs `gh auth setup-git` itself. Its
   credential step conservatively models Git's `credential.c` and `urlmatch.c` (read
   2026-11-05): system and global helpers in config order; only an unconditional or exact
   `https://github.com[/]` / `github.com[/]` match may apply an empty reset. Only canonical
   literal lowercase DNS HTTPS hosts other than github.com are certainly excluded. Other
   URL spellings (including username/port qualifiers, parse failures, patterns, paths and
   normalization such as a trailing host dot) add uncertainty, never clear earlier helpers
   or prove gh's route; a later
   certain reset clears that uncertainty too. Residual uncertainty stops the step in Chinese.
   `fill` stops at the first helper that answers and `approve` stores to every one, so the
   step passes only with exactly gh's helper and no uncertainty (AC-48's Acceptance A1).
   Repository-dependent conditional includes can stay inactive when the wizard reads outside a repository.
   Follow the [wizard's checklist](../../machine/scripts/machinelib/wizard.py) for those routes.
   Keep test invocations of `gh` out of macOS login shells. The login profile reorders PATH and can select a real `gh` with keychain access.
- **Codex's real behaviour**, recorded under `tests/fixtures/machine/` from the ChatGPT app's
  CLI: `codex execpolicy check --rules <file> <words...>` takes no `--` (it would become a
  command word), exits 0 whatever the decision, and omits `decision` when no rule matches.
  `codex debug prompt-input` prints no budget warning; it shortens descriptions and drops
  entries silently, in name order, so the check compares the listed names with the home's skills.
- **The Antigravity app** (public documentation, read 2026-11-26). Its global instruction
  files, from <https://antigravity.google/docs/rules> ("Antigravity App file locations") and
  <https://antigravity.google/docs/customization-discovery> (personal scope), are
  `~/.gemini/AGENTS.md`, `~/.gemini/GEMINI.md`, `~/.gemini/config/AGENTS.md`,
  `~/.gemini/config/GEMINI.md` and modular rules in `~/.gemini/config/rules/*.md`; it loads
  every one it finds. The install links the first listed, `~/.gemini/AGENTS.md`, to
  `~/.agents/AGENTS.md`; the check fails each of the other three instruction files, as it does
  `~/.dsh/AGENTS.md`, and reports a rule file in `~/.gemini/config/rules/` or in an installed
  plugin's `rules/` (global plugins live in `~/.gemini/config/plugins/`, per
  <https://antigravity.google/docs/plugins>) as a `说明` line that never fails. Its
  permission rules live in its settings UI and no file is documented for them
  (<https://antigravity.google/docs/agent-settings>, <https://antigravity.google/docs/permissions>),
  so the install leaves the permission settings to the UI. The separate global hook
  has its own check and [recovery procedure](#antigravity-desktop-hook). The app finds the
  machine skill root without configuration, as habit observed on #321.
- **Codex's user-only key** is read by its effective value in one detector,
  `machinelib.skills.codex_policy`, which the copies share. Only `false` is user-only. Codex
  ignores an `agents/openai.yaml` that real YAML refuses (repeated keys, tabs, open quotes, a
  plain value continued after a comment or by a line holding `: `), or where a field it
  types, such as `interface`, `dependencies.tools` or a `policy` field, holds the wrong type.
  So a shape the detector can't read safely is `unclear`, flow collections, escapes and a
  value's next line that isn't plain text included, which fails a machine skill and never
  reads as user-only. `tests/fixtures/machine/codex-policy-shapes.json` is the shared shape
  set; a new shape the detector reads as `false` joins it and its real recording,
  `codex-prompt-input-policy-shapes.json`, re-recorded with the shape's skill.
  A block scalar's first nonblank content line fixes its content indentation for the
  whole scalar: deeper lines may return to it, but a line below it (even above the
  key's indentation) is `unclear`. Leading-blank, tab and hidden-policy refusals remain.
  The generated `PolicyShapes` tests exercise both consumers and copies' byte-preserving
  acceptance or refusal. The 2026-11-02 recording uses the installed ChatGPT CLI,
  `codex-cli 0.166.0-alpha.5.1`, invoked as
  `/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex debug prompt-input x`
  through `Home.run_codex`: synthetic HOME, XDG configuration/state/data/cache and
  TMPDIR, plus disposable CODEX_HOME and cwd, all inside scratch space. No model,
  authentication or network call is needed. All shared shapes are present as
  inputs; `no-policy` is the listable control, and no old shape changes visibility.
  The recording normalizes only home, disposable CODEX_HOME and cwd paths as above.
When a fixture home's skills change, re-record its output with the real Codex CLI and replace the scratch-home path with `/fixture-home`.

## Skill copies

The [skill-copy manifest contract](../../skill-copies/scripts/copylib.py) defines the upstream layout and allowed local change.

- **An update PR** refreshes every copy from one upstream commit with
  `python3 skill-copies/scripts/refresh.py --commit <sha>`, which replaces `skills/`,
  `LICENSE` and the manifest and refuses, writing nothing, when a relied-on skill is missing,
  a user-invoked one has no `agents/openai.yaml` or a policy that one appended block can't
  make user-only (one that isn't `false`, or `unclear`), or an upstream path fails stored form.
- **Verification**: `python3 skill-copies/scripts/verify.py` fetches each recorded commit and
  prints a PASS or FAIL line per copy and for the license, then each added Codex key. CI has
  no network, so the Builder runs it on the PR head and the Reviewer reruns it. For a planted
  change, pass `--copies` a modified copy of `skill-copies/` in a temporary directory.
- **The change list**: `python3 skill-copies/scripts/changes.py --to <newer sha>` prints, in
  plain Chinese, what changed per copy since the recorded commit, quoting up to ten changed
  lines per file, for the Merge summary; `--from` names another older commit.
- Only these evidence runs reach GitHub, read-only. Suites pass `--upstream` a local
  repository built at test time instead.

## Antigravity desktop hook

The install adds the `agent-repo-governance` group to `~/.gemini/config/hooks.json`.
This is an account-wide file also read by the IDE and CLI. Use an exclusive installation
or recovery window and close customization editors. The machine command serializes its
own hook changes. Other programs can write the same file independently. [Hook contract](https://antigravity.google/docs/hooks.md)

The registered command uses the absolute system Python and a self-contained Python archive in
`~/.agents/governance/hooks/`, outside the directory replaced when the machine tools are
updated. The archive includes the shared output redactor. Its arguments carry the machine
rules’ forbidden command prefixes.
Install stages the candidate and feeds it inert denied and ordinary inputs before it
atomically replaces the active script. It records whether the hooks file originally
existed before publishing the group. Existing groups survive installation and repair.
A linked path, ambiguous JSON or an unowned name collision needs attention in the external
terminal. Install and recovery compare the current group with the recorded managed
registration before replacing or removing it. If a personal group now uses that name,
rename the personal group to preserve it, then retry. Editing or disabling a managed
group also changes its fingerprint. If its ownership is confirmed, follow the manual
removal procedure below and repeat install.

The [desktop guard](../../machine/scripts/antigravity_guard.py) classifies literal commands and interactive input fragments.
Instruction limits also apply outside that matcher’s scope, including API writes.

**External recovery.** From a terminal outside the app, run
`/usr/bin/python3 ~/.agents/governance/machine/scripts/machine.py recover-antigravity`.
It removes the managed group from the *current* file before removing the script. Other
groups and their subsequent edits survive. If the file was originally absent and no
groups remain, it restores absence. Repeating recovery is safe. Retry an ordinary command
in the app. Machine check reports the missing registration until install restores it.

If Python, the installed command or its recovery record is unavailable, close editors
of the hook configuration and open `~/.gemini/config/hooks.json` from an external
terminal in a text editor. Verify ownership, then remove only the top-level
`agent-repo-governance` member, keeping valid JSON and all other groups. Remove the empty
file only if its original absence is known. If JSON is damaged, repair it there first.
Keep the script in place until the group is gone. If the recovery record itself is lost
or invalid, move the verified managed files `~/.agents/governance/hooks/initial-hooks`
and `antigravity_guard.pyz` in that same directory aside before repeating install.
Repair Command Line Tools if system Python is unavailable.

**Evidence.** Machine check reads the registration and recovery record, compares the guard’s
SHA-256 digest to the installation record and checks the configured Python runtime. It cannot establish
that a running desktop session loaded the group. E-2 qualifies a temporary hook. Its
approval-prompt evidence applies to the Default and Request Review presets. Its execution
matrix for children, background tasks and interactive input applies to Auto. Group
precedence, UI rewriting and command interpretation remain unqualified for the managed
guard. [E-2 evidence and limits](https://github.com/Habit130/agent-repo-governance/issues/420#issuecomment-7405428799)

When habit installs, record the installed commit, desktop version, presets and execution
surfaces tested, benign deny and approval-control outcomes, and recovery result on
[#390](https://github.com/Habit130/agent-repo-governance/issues/390) before updating
an ADR or governance claim about enforcement.

## Merge-handoff notify hook

Install publishes an executable hook at `~/.agents/governance/hooks/merge-handoff-notify`
that invokes the installed machine notification wrapper
(`machine/scripts/merge_handoff_notify.py`) under the isolated system Python.
The hook is dormant until the version 10 handoff-confirmation producer (ticket #521)
pipes one JSON payload on stdin when a manual Maintainer merge is required; the
wrapper sends one concise Apple Watch push through the local `bark-notify` utility
and never writes to stdout. It stays silent when
`bark-notify` is absent or `GOVERNANCE_MERGE_HANDOFF_NOTIFY_DISABLE` is set, skips
both sandbox repositories unless `GOVERNANCE_MERGE_HANDOFF_NOTIFY_SANDBOX` is set,
and deduplicates by `(repository, pr, head_sha)` under an exclusive `fcntl` lock in a
user-owned `0700` temporary directory. Exit code `0` and uncertain `2` (and inner
timeout) record the dedup marker without retrying; exit code `1` does not. The
`merge-handoff notify` Machine check item verifies the hook's presence, executable
mode and exact content read-only; Install republishes it to repair drift. No
credential reaches argv, stdin or disk, and no Actions secret is involved.
