# Build and verification

Initialize records what the generator ran. Maintain this repository-owned file by PR (medium floor under `docs/agents/`). Builder runs and checks these procedures. Planner uses them for ticket Verification.

## Commands

<!-- For product smoke and the first runnable product, follow [Product smoke](after-merge.md#product-smoke).
Only at Initialize with confirmed “not applicable”, replace the table with:
There is no runnable product yet. -->

<!-- List successful build and test commands in Builder order, with prerequisites such as services or offline operation. -->

| Purpose | Command |
| --- | --- |
| <purpose> | `<command>` |

## CI

<!-- For each PR or default-branch workflow list jobs, triggers, path filters and required checks. Name each required check's covered Verification commands (on the head, or on the synthetic merge commit for `merge_commit`), or state none covered; only commands so declared covered may skip a local pre-push rerun — when in doubt about the commit difference, keep the command local. State each PR job's `checkout.ref` from the inspection: `merge_commit` means PR CI tests GitHub's synthetic merge commit and covers the unit and integration commands that job runs on that commit, but no exact-head or merge-base-sensitive command (such checks stay local); `pr_head` covers only the commands that job runs on the head; `uncertain` claims no coverage and says why. A workflow the generator could not read claims no coverage. Without CI, record the governance gate as the only required check. -->

## Actions secrets

<!-- List each Actions secret a workflow uses, GITHUB_TOKEN aside. With none, say that CI uses no Actions secret. -->

| Name | Purpose | Issuing service |
| --- | --- | --- |
| `<NAME>` | <purpose> | <issuing service> |

For the owner action follow `AGENTS.md`, Secrets. Use the ticket fields from `planner.md`, Tickets.
