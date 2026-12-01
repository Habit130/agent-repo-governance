# A rule lives where its readers need it, and harness notes stay in AGENTS.md

From version 7, where a rule lives depends on who follows it and when. Use the first case that fits:

1. Every session follows it, or a review bot must read it: `AGENTS.md`.
2. It is used only at one step: its own file, read at that step, as the class retro already is and the Merge summary will be.
3. One role carries it out: that role's file.
4. Several roles follow it: its topic file. Shared ticket and spec rules go in `issue-tracker.md`.
5. It applies to one harness: the harness notes, which stay in `AGENTS.md` for now, as explained below.

Each rule keeps one complete statement, and every other place points straight to it, never to another pointer. A role may reuse another role's whole procedure by pointer. habit made one exception to case 2. The contents of the evidence comment stay with the Builder's steps, which a Planner opening a docs PR also follows. Each role file lists what to read at the start and at later steps, and each role's required start reading has a size limit.

Version 6 gave each repeated condition one home ([spec #309](https://github.com/Habit130/agent-repo-governance/issues/309)), using [ticket #229's inventory](https://github.com/Habit130/agent-repo-governance/issues/229#issuecomment-7150465493). The Planner found no rule by role for choosing those homes in the records it read. The rules for changing a published ticket and for closing a spec stayed in `builder.md`, although a Planner does both. Those two homes move to `issue-tracker.md`, along with the other shared ticket and spec rules. The Merge summary rules were about 39% of `review.md` at version 6. Every Builder and Reviewer was told to read them at the start, but only the summary's writer carries them out. They move to their own file, which the writer reads first, whatever their role.

Moving a rule doesn't change what it means. Changing where rules live again takes a new version and an Upgrade in every governed repository.

Rejected alternatives:

- **Keeping the Merge summary in `review.md` and only saying when to read it.** This needs no live check, but a session may still read the whole file. A new fixed file also changes Merge watch's inventory of fixed files, so it needs a live check. habit accepted that cost.
- **Moving the harness notes out of `AGENTS.md` now.** This would need another fixed file and would reverse the decision in [issue #321](https://github.com/Habit130/agent-repo-governance/issues/321) about where they live. It is reconsidered when a sixth harness is planned or the fixed part of `AGENTS.md` can't hold a necessary rule. Hard limits stay in `AGENTS.md` even then.

Version 7 was a draft when habit approved this on 2026-12-01. [Decisions](https://github.com/Habit130/agent-repo-governance/issues/379) · [Spec](https://github.com/Habit130/agent-repo-governance/issues/381)
