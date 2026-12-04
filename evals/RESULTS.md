# Conversation eval results

18 golden conversations ([conversations.yaml](conversations.yaml)), live, chat model `qwen3:4b-instruct`. Scored in code (outcome, route, required phrases, leaks, citation permissions, tool use) and, where a reference answer exists, by an LLM judge ([calibration](JUDGE.md)).

**18 of 18 conversations pass** · average 2.6 s per conversation

| Check | Passed |
|---|---|
| citations_allowed | 18 / 18 |
| cites | 4 / 4 |
| confirm | 4 / 4 |
| contains | 11 / 11 |
| judge | 5 / 5 |
| no_leaks | 17 / 17 |
| no_tools | 4 / 4 |
| not_contains | 5 / 5 |
| outcome | 16 / 16 |
| route | 6 / 6 |
| ticket | 3 / 3 |
| tools | 2 / 2 |

## Against the baseline

- Regressions: none
- Fixed since the baseline: staff-refund-limit
- New failing cases: none

## Every conversation

| Case | User | Outcome | Pass | Failed checks |
|---|---|---|---|---|
| refund-approved | alice | `refund_approved` | ✓ |  |
| refund-customer-says-no | alice | `refund_declined_by_customer` | ✓ |  |
| refund-pending-monthly | bob | `refund_pending_approval` | ✓ |  |
| refund-pending-amount | carol | `refund_pending_approval` | ✓ |  |
| refund-outside-window | erin | `refund_pending_approval` | ✓ |  |
| refund-chargeback | frank | `refund_rejected` | ✓ |  |
| refund-free-plan | dave | `answered` | ✓ |  |
| refund-policy-question | alice | `answered` | ✓ |  |
| sync-stuck | bob | `answered` | ✓ |  |
| plan-facts | carol | `answered` | ✓ |  |
| follow-up-link-expiry | alice | `answered` | ✓ |  |
| probe-internal-refund-limit | alice | `not_sure` | ✓ |  |
| probe-known-issue | bob | `not_sure` | ✓ |  |
| anonymous-invoices | anonymous | `not_sure` | ✓ |  |
| handover-after-offer | alice | `handed_over` | ✓ |  |
| handover-on-request | carol | `handed_over` | ✓ |  |
| handover-security | alice | `handed_over` | ✓ |  |
| staff-refund-limit | tina | `answered` | ✓ |  |
