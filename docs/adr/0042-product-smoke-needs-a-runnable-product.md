# Product smoke needs a runnable product

From version 7, a high delivery records product smoke as "not applicable" when the repository has no runnable product and the change adds none. The record gives its basis, and the Reviewer checks it. If the change adds one, its ticket chooses a smoke in advance. If one is found before the merge, the ticket changes with habit's agreement before work continues. After the merge, the Builder checks the actual squash commit. If it still has none, the delivery continues, and "not applicable" is never recorded as a pass. If one has arrived, product smoke must pass before the owner script is handed over or any one-way-door step runs. Each one-way-door step still needs habit's go-ahead. When no product smoke ran, the request says so.

Each earlier rule missed a case. Version 1 said that a repository with no CI has no smoke check, even if it has a product. Version 2 fixed that by requiring a local smoke, chosen in advance, for a high delivery without default-branch product CI. Version 5 removed the last sentence that still said a repository with no CI has no smoke check. No version considered a repository with nothing to run. Initialize is always high, so from version 2 it stopped in those repositories before creating its ticket. The planning round found two earlier cases. One repository merged an empty project skeleton before it had governance, with no review or check recorded on GitHub, so that there was something to smoke. The other planned a comparison of documents, which can't test a product.

- **The test is what the repository contains.** Missing CI, run instructions or test commands don't prove that there is no runnable product. Relying on them would bring back version 1's gap. A submodule, or content that is unclear or can't be read, counts as a runnable product.
- **It covers every high delivery**, not only Initialize. Otherwise the same repository would stop at its next high delivery.
- **Sessions judge it, not a script.** At Initialize, the agent lists the repository's contents and its reasons, habit confirms them, and the Reviewer checks them independently. A script that sorts files by type would still leave unfamiliar files to judgment. Ordinary tickets couldn't use it, so they would need a second rule.
- **Keeping the stop was rejected.** Every Initialize would have a real smoke, but the first product code would always merge before governance.

Model scenarios aren't run ([ADR 0030](0030-no-model-scenarios-releases-checked-by-real-runs.md)), and the release sandbox has a product. The first real check will therefore be an Initialize of a repository with no runnable product after version 7 is installed.

Version 7 was a draft on 2026-12-01, when habit decided this. Initialize follows the version it renders, so the rule applies from version 7. Upgrade and Repair follow the version the repository has already adopted, so an Upgrade from version 6 to version 7 still follows version 6.

Decided in [Plan: let Initialize continue when a repository has nothing runnable, from version 7](https://github.com/Habit130/agent-repo-governance/issues/382).
