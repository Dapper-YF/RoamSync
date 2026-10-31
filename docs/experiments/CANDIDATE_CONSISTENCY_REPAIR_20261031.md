# Candidate execution and answer consistency

VERIFIED 2026-10-31: local3000 business source02e0d8bb73c1 deployed from official main. API/Worker image27e1b8543604; Web imagee932713320b9 reuses fe11083 with byte-identical Web source. All three runtime source/artifact checks pass. No3002/GitHub operation.

## What actually happened in production

| Request | Before | Actual execution | After |
|---|---|---|---|
| First ambiguous replacement, decd1c1f | draft439cd8f0 v1 / preparede12533b6 | select_capabilities raised ValidationError: required candidate_command missing. No prepare/publish. Recovery prose improperly promised automatic recovery. | No new version; both days unchanged. |
| Reduce-one-stop, 6a770296 | Same v1 | Selected create; preparation/publication/shared answer completed. Reduction intent/effect was not enforced. | v2 / preparedc4892598, but all five scheduled visits unchanged. Only optional观前街 disappeared, change_summary empty. |

V1 and v2 scheduled day1拙政园、平江路、苏州博物馆(本馆), day2留园、山塘街. Immutable prepared snapshots retain activity/place identities and times. Latest-only draft storage does not retain the full v1 raw plan. The next browser request carried the exact v2 binding: the browser had received v2, whose scheduled stops were unchanged. Historical DOM and raw GLM wire were not archived; neither is reconstructed as evidence.

Workflow requirement records from the failed edit changed conditions_hash and falsely invalidated content. A repeated no-save record reproduced another false invalidation. Separately, prepared map evidence has a roughly five-minute deadline, which old cards did not represent reliably.

Budget request72d1170f split multiple reads; a capability-free question was incorrectly subjected to place-argument resolution. Later real tests exposed saved-Trip fallback for current candidate discussion and actual deletion of correct budget/hotel sentences by companion_graph→control_draft.

## Final changes

- Ambiguous replacement/reduction asks which actual scheduled visit; pending intent and known conditions remain. 留园 no longer matches保留园林.
- Actual scheduled removal/net counts/named replacements are checked before publication. Removing an optional window cannot satisfy reduce-one-stop. Protected-day plan provenance and public stops/windows/routes remain unchanged.
- Assistant-created optional suggestions without user identity/time constraints stay explicitly unscheduled instead of blocking adoption on invented mappings. Explicit user constraints still use the original Validator.
- Condition hashes exclude workflow edits and deduplicate equivalent records; original authorization evidence is retained.
- Server-bound candidate consultations use the existing answer-only shared provider. Explicit Trip reads, other-city/external-tool/calculation/write scopes retain their existing routes. The candidate answer no longer falls through to the saved-Trip reader or legacy sentence removal.
- Compound budget/lodging/walking verification requires natural paragraphs for the requested aspects in one model generation. Delivery joins them unchanged; no canned answer, second reviewer or added retry. Missing paragraphs fail instead of silently reporting completion.
- Current facts distinguish requested budget, generic activity allowances, absent hotel quotes, trip dates and map-only walking. Verification excludes prior assistant guesses. Execution context records real before/after counts and does not reuse earlier assistant claims as planning reasons.
- Evidence expiry retains content/version, explains rechecking and hides saving. Explicit unchanged reprepare reuses the stored plan and existing authorization/prepare/publication path. Formal writer, Validator, CAS, cancellation and delivery fencing remain mandatory.
- Failed execution no longer generates an unsupported automatic-recovery promise.

## Engineering and real evidence

VERIFIED167 directed backend tests, including actual PostgreSQL formal-save/idempotency/CAS/cancel/message-competition checks;33 frontend tests including version/removal rendering, displayed binding, adoption continuity and expiry. Build checks are separate from acceptance.

| Real API request on isolated copy of existing candidate | Result |
|---|---|
| Explicit unchanged reprepare | v2→v3, same five visits, fresh preparation, unsaved |
| Replace山塘街 with艺圃 | v3→v4; day1 stops/windows/routes unchanged |
| Ambiguous reduce-one-stop | Clarifies留园/艺圃; no version change |
| Explicit remove留园 | v4→v5; day2 only艺圃; day1 unchanged; unsaved |
| Further explicit substitutions | v5→v6留园, final-source v6→v7艺圃; real equal-count replacements |
| Final budget/lodging/walking verification | All three answered; allowances not actual prices, hotel unquoted, on-site/all-day walking unverified |
| Old displayed binding | Rejected before model invocation; current version preserved |

Final-source batch: discussion12.50s, replacement25.85s, verification8.96s, stale rejection0.25s; five model responses across four API requests. No parameter tuning or90s budget increase; these measurements are not a20s SLA.

Final model paragraphs equal delivered paragraphs. PostgreSQL/API/actual browser DOM agree on v7: day1 original three places, day2艺圃. At browser inspection the evidence had truly expired: content/version remained and saving was hidden. The browser restored the persisted session; in-place streaming update is covered by frontend integration tests rather than another browser model request.

All failures remain in local artifacts: incomplete early place-cache fixture, missing preference-table initialization, Windows-host Docker proxy mismatch, Proactor UI-host startup, earlier model omissions/legacy filtering, and exhausted parallel tests. Final fixtures use complete migrations and a single temporary PG container, now removed. No frozen new model decisions substitute for these real requests.

Limits: one Suzhou candidate, not multi-city certification. General garden-effort wording remains model opinion, not verified on-site accessibility. There is no hotel quotation/full spending ledger or guarantee of sufficient budget/low walking. Live requests intentionally never formally saved; isolated PG tests exercise that writer. Final product experience acceptance remains the user's3000 trial.

## Release and rollback

Before/after count/content fingerprints match for trips, day_plans, activities, trip_arrangement_items, trip_preferences;182 trips and migration20261026_0039 unchanged. Seven Chengdu files and the existing startup script match their original archive byte-for-byte. Old experiments remain preserved and unmerged.

Local evidence: artifacts/candidate-consistency-20261031/{release-audit.json,serial-release,ui-release.json,ui-candidate-v7.png,production-verification.json,production-data-check.json}, plus serial test logs. Full historical/request IDs, hashes and activity identities are in these gitignored artifacts, not this handoff.

Backup: E:/Study/RoamSync-deployment-backups/candidate-consistency-20261031 contains original1d268f4 images, fresh pre-release SQL dump/fingerprints, isolated acceptance dump, and preserved overlay/startup archive. Data-preserving rollback, prepared but not executed:

```powershell
python scripts/rollback-release.py --backup E:/Study/RoamSync-deployment-backups/candidate-consistency-20261031
```
