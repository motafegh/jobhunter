# Source brief conditions and company context

December 9, 2026. This is the first corrective increment after the [ten-ad replay](2026-12-08_P16_TEN_AD_SOURCE_BRIEF_RECEIPT.md), based on `c180407`. It addresses the conditions and context problems recorded for cases C, D and E. Qualification-strength review remains open.

| Reported problem | Local evidence check |
| --- | --- |
| Labeled location or working hours missing or unresolved | When a standalone original block contains a recognized label and a value, retain the exact block and show it under working conditions. Preserve its revision and section evidence. |
| Closing invitation inherits an employment-conditions label | Treat a standalone invitation based on interest in the work as context. A conditional passage about evening availability stays visible under conditions. |
| Company introduction inherits a benefits label | An explicit company-introduction heading supplies the context. Genuine benefits in the preceding section and a qualification in the following required section remain separate. |

Two fabricated English and Persian examples reproduced the failures on the published base. Both now pass through the existing read-only `jobs source-brief` entry point. The tests cover the condition, benefit, context and required groups and check the heading evidence. A separate fabricated control checks evening availability. The focused run passed 95 tests, with 22 skips for private fixtures.

The change is limited to brief presentation over B2v7 and the existing original DOM anchors. The output schema and integrity rules are the same. The full suite passed 1,970 tests with warnings treated as errors, with 57 skips for private fixtures.

## Retained replay

After WSL reconnected, code commit `14a99c0` produced all ten briefs and passed all 16 existing sealed checks. The read-only replay verified the retained revision IDs, source digests and evidence offsets. The replay database fingerprint matched before and after the run. The seven untargeted briefs were identical to the published baseline.

| Case | Observed change |
| --- | --- |
| C | Two exact passages moved from unresolved to working conditions. They state the work location and schedule. |
| D | One closing invitation moved from working conditions to context. The actual work arrangement stayed visible. |
| E | Two company-introduction passages moved from benefits to context. The heading is now cited as section evidence for both passages. The genuine benefits remained visible. |

Across the ten briefs, 65 duty items and 164 qualification items kept their roles and strength labels. Board eligibility fields and alternative counts matched the baseline. The item count moved from 305 to 304 because the company heading now appears as section evidence. The captures and full outputs remain private on WSL.

Ambiguous source prose still needs interpretation. Qualification-strength review and the independent gate remain open under [Stage B](../P16_STAGE_B_SOURCE_GROUNDED_BILINGUAL_IMPLEMENTATION_PLAN.md#b5--fresh-independent-verification-do-not-tune-on-this-cohort).

**Qualification-strength follow-up.** The [subsequent replay](2026-12-09_P16_SOURCE_BRIEF_QUALIFICATION_STRENGTH.md) records the exposed strength corrections and the successor checks.
