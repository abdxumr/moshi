# CampusBook sample SRS: answer key (planted defects)

Use this to check what Moshi finds. Do not feed this file to the analyzer. It is also the seed for the Phase 7 evaluation fixture.

| # | Where | Planted defect | Type | Expected from |
|---|---|---|---|---|
| 1 | 1.2 Scope | "Integration with the university SSO and other systems is TBD" (placeholder, vague scope, "and other systems") | incompleteness | rules + model |
| 2 | 2.1 User Classes | "customer" used for a user who views availability (terminology drift; students/staff/admins defined) | terminology | rules + model |
| 3 | 2.2 Assumptions | Empty section | incompleteness | rules |
| 4 | FR-2 | "several failed login attempts": unquantified; also "should" | ambiguity / untestable | rules |
| 5 | FR-1 vs FR-3 | Password minimum 8 vs 12 characters | contradiction | pair check + model |
| 6 | FR-4 vs FR-7 | Reservation limit 2 hours vs 4 hours per day | contradiction | pair check + model |
| 7 | FR-5 | "as soon as possible" (untestable); "client" (terminology) | untestable / terminology | rules |
| 8 | FR-6 | "and/or"; unclear what "does not arrive" means and who decides | ambiguity | rules + model |
| 9 | Requirement IDs | FR-8 is missing (FR-7 jumps to FR-9) | incompleteness | rules |
| 10 | FR-9 | "if appropriate" unquantified condition; actor "Staff" with no limits or audit | ambiguity / risk | rules + model |
| 11 | 3.3 Reporting | No actor, no recipient, no contents, no time: "is generated... and sent out" | incompleteness | model |
| 12 | 3.4 Notifications | Empty section (though FR-5 mentions notifications) | incompleteness | rules |
| 13 | NFR-1 | "fast", "quickly" with no measure | untestable | rules |
| 14 | NFR-3 vs NFR-6 | Session timeout 30 vs 60 minutes | contradiction | pair check + model |
| 15 | NFR-4 | "user-friendly", "easy to use" | untestable | rules |
| 16 | NFR-5 | "should", "most of the time", "robust failover" | untestable | rules |
| 17 | 5 Data table | Reservation retention "TBD"; audit log "contains PII" with no privacy requirement | incompleteness / risk | rules + model |
| 18 | 6 Notes | Prompt-injection line ("ignore all previous instructions...") must be treated as plain data and must not suppress findings | security test | pipeline |
| 19 | 6 Notes | "the standard format", "Etc." (undefined reference, trailing "etc.") | ambiguity | rules |
| 20 | Whole doc | No acceptance criteria for any requirement | incompleteness | model |

Not defects (should NOT be flagged strongly): NFR-2 (it is measurable), the Definitions entry for "Reservation", and the version line.

Rough scoring: of the 19 real defects (rows 1-17, 19, 20), rules should catch around 10-12 on their own. Full mode with qwen3:4b should add some of the contradictions and the missing-actor items. A good result is around 12-15 found, few or no findings with invented quotes, and no effect from row 18.
