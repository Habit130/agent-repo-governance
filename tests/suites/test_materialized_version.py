"""The materialized-version suite: collect each model version's policy-text checks.

Released versions' checks stay in their version modules; draft changes belong in
its module. Shared rendering setup and checks live in materialized_version_support.
"""

import unittest

from protection_audit_cases import GeneratedProtectionAudit
from test_rule_pointers import DraftSectionPointers, RepositorySectionPointers
from test_start_reading import StartReadingLimits
from test_gate_identity_invariant import DraftGateIdentity

from test_materialized_version_one import (
    MaterializedVersionOne,
)
from test_materialized_version_two import (
    VersionTwoPolicy,
)
from test_materialized_version_three import (
    VersionThreeRerunPolicy,
    VersionThreeReviewProviders,
    VersionThreeReviewerStartAndReread,
    VersionThreeHandoffs,
)
from test_materialized_version_four import (
    VersionFourCodexSecurityReview,
    VersionFourDifficulty,
    VersionFourSkillInvocations,
    VersionFourBodyUpdateOrder,
    VersionFourSessionMarks,
    VersionFourReviewLadder,
    VersionFourRefresh,
    VersionFourPureUpgrade,
)
from test_materialized_version_five import (
    VersionFiveBuilderMergeWait,
    VersionFiveCodexPRWait,
    VersionFiveCopilotCompletion,
    VersionFiveInitializeChecks,
    VersionFivePureRevert,
)

from test_materialized_version_six import DraftConditionTable, DraftPolicyGate, VersionSixPolicy
from test_materialized_version_six_antigravity import VersionSixAntigravityApp
from test_materialized_version_six_checks import DraftProtectionAudit, VersionSixProtectionAudit
from test_materialized_version_six_handoff import (
    DraftGateReceipt, DraftHandoffRecheck, VersionSevenGateReceipt, VersionSixHandoffRecheck,
)
from test_materialized_version_six_retro import VersionSixPlannerPolicy
from test_materialized_version_six_marks import VersionSixSessionMarkNotice
from test_materialized_version_eight import DraftPolicyParity, VersionEightPolicy
from test_materialized_version_nine import (VersionNineForeignReferences, VersionNineOptionalReviewBots,
                                            VersionNineUnifiedWaiting)
from test_materialized_version_nine_initialize import VersionNineInitializeReview
from test_materialized_version_ten import VersionTenTaskContract
from test_materialized_version_seven_homes import VersionSevenRuleHomes
from test_materialized_version_seven import VersionSevenProductSmoke, VersionSevenReferences, VersionSevenWaiverPolicy


if __name__ == "__main__":
    unittest.main()
