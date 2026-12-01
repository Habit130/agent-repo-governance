# A rule lives where its readers need it, and harness notes stay in AGENTS.md

From version 7, where a rule lives depends on who follows it and when:

- Every session follows it, or a review bot must read it: `AGENTS.md`.
- One role carries it out: that role's file.
- Several roles follow it: its topic file. Shared ticket and spec rules go in `issue-tracker.md`.
- It is used only at one step: its own file, read at that step, as the class retro already is.
- It applies to one harness: the harness notes.

habit also decided three placements directly:

- **The Merge summary** moves to its own file. Whoever writes a Merge summary reads that file first, whatever their role.
- **The contents of the evidence comment** move to `builder.md`, because only a Builder writes it. A Planner opening a docs PR follows the Builder's steps.
- **The harness notes** stay in `AGENTS.md` for now, as a stated exception.

Each rule keeps one complete statement, and every other place points straight to it, never to another pointer. A role may reuse another role's whole procedure by pointer. Each role file lists what to read at the start and at later steps, and each role's required start reading has a size limit.

Version 6 gave repeated conditions one home each ([spec #309](https://github.com/Habit130/agent-repo-governance/issues/309)), using [ticket #229's inventory](https://github.com/Habit130/agent-repo-governance/issues/229#issuecomment-7150465493). The Planner found no rule by role for choosing those homes in the records it read. The rules for changing a published ticket and for closing a spec stayed in `builder.md`, although a Planner may do both. Those two homes move to `issue-tracker.md`, along with the other shared ticket and spec rules. The Merge summary was about 39% of `review.md` at version 6. Every Builder and Reviewer was told to read it at the start, but only the summary's writer carries it out.

Moving a rule doesn't change what it means. Changing where rules live again takes a new version and an Upgrade in every governed repository.

Rejected alternatives:

- **Keeping the Merge summary in `review.md` and only saying when to read it.** This needs no live check, but a session may still read the whole file. The new file changes Merge watch's inventory of fixed files and two pointers in its script, so it needs a live check. habit accepted that cost.
- **Moving the harness notes out of `AGENTS.md` now.** This would reverse [issue #321's decision](https://github.com/Habit130/agent-repo-governance/issues/321#issuecomment-7180945790) to put the new harness's notes in `AGENTS.md`, like the other four harnesses'. It is reconsidered when a sixth harness is planned or the fixed part of `AGENTS.md` can't hold a necessary rule. Hard limits stay in `AGENTS.md` even then.

Version 7 was a draft when habit approved this on 2026-12-01. [Decisions](https://github.com/Habit130/agent-repo-governance/issues/379) · [Spec](https://github.com/Habit130/agent-repo-governance/issues/381)
