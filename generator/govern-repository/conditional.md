# Conditional generator instructions

## Antigravity files and rules manifests

Antigravity's own files follow the `removed` rule too, so its sessions read `AGENTS.md`'s
policy. In every step, `_agents/` follows `.agents/` and `_agent/` follows `.agent/`.
Apply the reader's byte-identity check to every Antigravity file, including each file a
`rules.json` selects. Name a failing file by location only. If the root `.gemini/config.json`
passes, list it with the folder its `personal_customization_dir` names and propose removing
the config. Throughout the run, keep files inside the named personal folder in place.
Exclude them from the general Rules classification, manifest sorting, removals and skill
moves, including every `GEMINI.md` and any file selected by a `rules.json`. Keep a manifest with such an
unexamined entry until habit decides. Sort the rules of every `GEMINI.md`, every `.agents/`
`AGENTS.md`, `GEMINI.md` and `rules/` file, and every `.agent/` rule that passes as a root
`CLAUDE.md`'s, then class the file `removed`. List `.agents/` hooks (`hooks.json`), MCP
servers (`mcp_config.json`), `plugins/`, custom subagents (`agents/`) and `workflows/` for
habit and propose removing them, as `.codex/`. For a `rules.json` that passes, list each
of its entries for habit, sort the rules of each file it selects that passes, and keep
such a file when it lies outside `.agents/` and `.agent/`. A `rules.json` that fails, or a
selected file that fails, keeps the manifest until habit decides. Class the manifest
`removed` once every entry is accounted for. When an entry selects a directory, uses a
filter, inherits another manifest, or resolves to a link or to no tracked regular file,
name it for habit with the rules it leaves unaccounted for, and keep the manifest until
habit decides on that entry. List workspace skills under `.agents/skills/` for habit and
keep them, since other harnesses may read them. The legacy `.agent/` directory follows the
same groups: the same files, hooks, MCP servers, plugins, subagents, workflows and skills,
handled the same way. At Upgrade to version 6 or later, each file of the first two groups
that passes the check conflicts with the new fixed rule: sort its rules and propose its
removal, a `rules.json` only once every entry is accounted for; a file that fails is named
by location only. At Upgrade to version 6 or later, the verified personal-folder config is
also a conflict; remove it only at habit's confirmation. At Repair, list each for habit and change nothing.

## Policies before version 7

Use After merge in `store/<version>/templates/docs/agents/builder.md` beside this skill.
Only version 7 or later permits “not applicable”. At high an older policy still requires
product CI or a local smoke chosen in advance, including an Upgrade from version 6 to 7.
In version 1, count only a default-branch product build or test on the exact squash commit.
State its absence if only governance audits, PR CI or a Release dispatch ran.
For a proposed local smoke, confirm the permitted product check, prerequisites, success
criterion and what it proves and leaves untested with habit.

- The Upgrade to version 4 is still high.
- When retiring the older Bugbot rule file, tell habit to disconnect the Cursor GitHub App
  once its rule file is gone.
- Under version 4, try enabled review bots in confirmed order for one slot. When exhausted,
  medium takes a substituting Reviewer or habit's slot waiver. At high, habit waits or
  waives the slot.
- For the version 4 transition on a version 3 base only, an existing owner/exact-head
  `reviewer` waiver leaves that check to the Builder: check the old review bots before
  merge. Versions 1 and 2 still require the Reviewer status.
- **Adopted policy below version 4:**
  Before any after-merge report, reread from GitHub, for the PR's exact head at merge:
  each required review's result, at medium and high the Comment review and the `Reviewer`
  status, and the Merge summary. The report states only what that reading shows.
- **Adopted policy version 4:** reread the Comment review and `Reviewer` status only when
  a Reviewer ran.
