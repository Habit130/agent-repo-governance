# Generator command line

Start with [Build and verification](../agents/build.md) for the ordered checks and
habit-only commands. This reference describes the current state.

`generator/govern-repository/scripts/govern.py` is the generator's one entry. Its
subcommands (`store`, `change-note`, `render`, `compare`, `materialize`, `owner-command`,
`handover`, `identity`, `mend-markers`, and the mechanical core's `preconditions`, `mode`, `inspect`, `read` and `accept-invitation`) print JSON
and exit 0 on good facts; 1 when exact comparison finds differences, a precondition or a file read fails, or
the mode is stop; and 2 on a refusal, with the reason under `error`.

- For committed reads and marker repair, see [checkout.py](../../generator/govern-repository/scripts/govlib/checkout.py)
  and [render.py](../../generator/govern-repository/scripts/govlib/render.py).
- **Literal default branches** use Git's rules, not a punctuation allowlist. Both render
  and compare run `git check-ref-format refs/heads/<name>` as an argument vector without
  a shell, plus Git's branch-only leading-`-` and `HEAD` restrictions. They never use
  `--branch`, which expands `@{-n}` using checkout history, or normalize the spelling.
  A name containing the exact substring `${{` is explicitly unsupported: both commands
  return exit 2 and a JSON `error` identifying the unsupported Actions-expression marker
  before writes. This is the chosen support boundary, not a claim of platform
  impossibility; no expression-based encoding (including a static string expression) is
  generated. Dollar signs and braces without that substring remain supported.
- [Branch filter encoding](../../generator/govern-repository/scripts/govlib/render.py) implements the Git, Actions and YAML rules below.
  Primary sources read 2026-11-02: [Git naming and shorthand rules](https://git-scm.com/docs/git-check-ref-format#_description),
  [Git's branch-only checks](https://github.com/git/git/blob/master/refs.c) (`check_branch_ref`),
  [Actions branch filters and filter grammar](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#filter-pattern-cheat-sheet),
  [YAML quoted scalar escapes](https://yaml.org/spec/1.2.2/#73-flow-scalar-styles).
  Git forbids the filter operators `*`, `?`, `[` and backslash in literal branch names;
  `+` repeats the preceding character, and leading `!` negates a filter. YAML quoting
  alone does not escape those filter operators.
- The generator skill leaves draft opt-in and scenario settings to the runners.
- For changes to confirmed values, follow [Governance files](../../AGENTS.md#governance-files).
- **Harness eligibility** follows [How to start](../../AGENTS.md#how-to-start).
  The [shell probes](../../tests/fixtures/generator/harness-probes.json) record the observed variables and harness versions.
- The [mechanical core](../../generator/govern-repository/scripts/govlib/) documents preconditions, drift and inspection in the corresponding modules.
- **Antigravity's project scope.** `inspect` reads `GEMINI.md` and the files under
  `.agents/`, `_agents/`, `.agent/` and `_agent/` (rules, hooks, MCP servers, plugins,
  custom subagents, workflows and skills). The root `.gemini/config.json` can name a
  personal folder in `personal_customization_dir`. Inspection lists the config separately
  from Gemini Code Assist's rules. See [Customization discovery](https://antigravity.google/docs/customization-discovery.md),
  read on 2026-11-27. The public documentation, read on 2026-11-26, says the app keeps project
  permissions in its settings UI (Settings > Projects) and names no storage location for
  them, so no repository location gets the same treatment.
- For redaction and its source-to-output inventory, see [secrets.py](../../generator/govern-repository/scripts/govlib/secrets.py)
  and [credential_support.py](../../tests/suites/credential_support.py).
- **GitHub's facts the core relies on**, as the agent account, a write collaborator, read on
  2026-10-29 from Habit130/governance-sandbox and Habit130/agent-repo-governance, and from
  GitHub's REST reference pages for rules, branches and invitations the same day:
  - `GET repos/{r}` gives `permissions` and the five merge settings; `security_and_analysis`
    is null, and `actions/permissions` and `actions/permissions/workflow` answer 403. That is
    the blind spot the owner script checks.
  - `GET repos/{r}/rulesets/{id}` returns `bypass_actors` as null (the reference: "only
    returned if the user making the API request has write access to the ruleset"), and adds
    `pull_request` parameters the owner script never sends.
  - `GET repos/{r}/rules/branches/{b}` lists each active rule on the branch with its
    `ruleset_id`; rules of `evaluate` or `disabled` rulesets aren't returned, so whether such
    a ruleset applies is reported as unknown unless its patterns name the branch outright.
  - `GET repos/{r}/branches/{b}` returns `protection.enabled`, undocumented: `true` on
    python/cpython's `main`, which has classic protection and no ruleset, and `false` on the
    two repositories above, protected by rulesets only. It is the classic-protection fact;
    `.../protection` needs admin.
  - On a private repository, #17's revision (phase 1 on Free, phase 2 on Pro, and its lapse
    simulation, run 2026-10-23 and 2026-10-26): `GET repos/{r}/rulesets` and
    `GET repos/{r}/rules/branches/{b}` answer 403 "Upgrade to GitHub Pro or make this
    repository public to enable this feature." when the rules can't bind, and 200 when they
    can, the rules read listing `deletion`, `non_fast_forward`, `pull_request`,
    `required_status_checks` and `update`; the agent's push, force-push and merge were
    accepted in the first case and rejected in the second. Seam A's stand-in answers both
    reads that way under `rulesets_forbidden`.
  - `GET user/repository_invitations` lists the agent's open invitations;
    `PATCH user/repository_invitations/{id}` accepts one and answers 204.
