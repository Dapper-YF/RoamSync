# Four-turn Chat–Planner repair, 2026-10-31

## Actual production investigation
VERIFIED pre-release API and Worker sources/artifacts match e7b8177; Web remains the previously preserved Chengdu-overlay image. Evidence: artifacts/four-turn-repair-20261031/runtime-before.json.

The exact four-turn production session was located by its first user message. Local private evidence actual-session.json and api.log is retained under artifacts/four-turn-repair-20261031; it is not copied into handoff or committed conversation archives.

Turn2 selected intent=direct/stable_knowledge, but recommendation_scope gated on adaptation plus any recommendation keyword. “不喜欢赶景点” supplied the 景点 keyword. Model boundary therefore requested adapted_place_recommendations instead of natural prose. render_recommendations authored 主选/备选, 呼应你提到的, and the universal terrain/shelter footer. Historical model raw JSON was not retained; names/role selection came through that model schema, but its exact raw payload cannot be reconstructed. These claims are source and persisted-output findings, not an invented raw transcript.

Turn3 stored budget200000fen/trip_total and party_size2, but incorrectly replaced Suzhou with origin Shanghai. Start2026-11-14 survived; duration2 was rejected as unverified_numeric_value because the scalar guard did not recognize the abbreviated inclusive calendar range. Preferences survived. Thus the surface acknowledgement overstated memory correctness.

Turn4 request c454fa41-43bb-4ae4-b7f5-798e7f0c1d86 failed in12.662s during selection: completed GLM call, then candidate_command.plan value_error/plan_day_sequence. answer_attempts0, empty selection, no run/candidate. It did not reach build_candidate, AMap, publish_candidate or shared answer. Historical raw day indexes are unavailable; do not assert their exact values or blame timeout/network.

## Changes
- Preference nouns no longer qualify as an explicit recommendation request. Positive recommendation/comparison requests preserve the existing structured mode. Remove per-place verbatim interest echo and make uncertainty footer relevant to walking/rain when asked.
- Origin declarations cannot overwrite destination. Explicit affirmative inclusive date ranges retain both start and duration through the existing memory validator. Selector receives authoritative retained conditions; existing exact day-count schema remains enforced.
- Preserve original authorization/validation. Real four-turn replay exposed an additional nested-span problem: model supplied a valid affirmative authorization and a longer command quote ending in a read question. bind_generation_source now accepts either nesting direction only when both spans are current/unique and the supplied authorization independently passes the unchanged action guard. No new adopt/discard permission, invented quote, retry or model auditor.
- Add bounded day-index/expected-day and candidate prepare/publication diagnostics. Parse/preparation failures report no published candidate. Post-publication answer failure explicitly reports candidate retained/unsaved. Persist execution summary on completed candidate replies. CAS/latest-message/cancel fences and formal save remain unchanged.
- Completed answer still uses shared provider once. Supply measured inter-stop routes with explicit exclusion of venue/hotel walking. No text-deletion gate was added.

## Engineering evidence
VERIFIED340 targeted tests in tests-release.log,39 real PostgreSQL promotion/CAS/authorization tests in promotion-tests-configured.log,73 overlapping source-binding regressions in binding-final-tests.log,51 overlapping memory/protocol/shared-answer regressions in memory-final-tests.log. Early failures and fixture skips remain in local logs; fixed assertions had required the obsolete mandatory disclaimers/interest echoes. No claim that these tests prove prose quality.

## Bounded real model evidence
Same four literal user turns in isolated PostgreSQL with production GLM/AMap settings; no browser and no writes to formal travel tables. Turn2 format=general_knowledge_reply; actual delivered prose has no 主选/备选/呼应/universal shelter footer. Turn3 persisted city苏州/start2026-11-14/duration2/party2/budget200000fen/trip_total, plus preference and coverage requirements.

First isolated turn4 returned relative indexes[1,2], then authorization refusal. Raw selection/output retained. The exact recorded selection was frozen and replayed through fixed binding, real preparation/AMap and publish, followed by one real shared GLM answer:4 stops, ready/preview_published/not_saved,15.242s total excluding original selector. This is not a fresh final-code first-attempt end-to-end success claim.

That first natural answer overstated relative walking effort. Final handoff adds actual21/17minute inter-stop evidence and unknown total/venue effort scope. One answer-only final-context check retained raw output and response_text equality; no re-planning, reasoning-setting change or best-of sampling. Paths: live-results/raw.json, turn-4-fixed.json, raw-fixed.json, final-answer.json; machine checks in checks.json. General venue/effort wording still requires user acceptance: instructions and measured scope are not a formal factuality proof. We do not claim every future answer is free of unsupported generalizations.

## Release and rollback
VERIFIED main product6503240 (with d2b481d and d3fcb9c), built from committed Git archive and deployed using unchanged official launcher. API/Worker source-ref checks and health pass. Web source-ref check fails because preserved overlay is outside Git; exact image remains b1fd325e9330ff849ae1dbf571831cfea25b4e0f60fd9b9b98835c3989e1b726, independently verified. It is not a clean all-component source-ref pass.

Five formal travel table fingerprints and migration unchanged;182 trips. Startup script and Chengdu overlay hashes unchanged. No3002/GitHub. Temporary rehearsal removed. Backup, full database.dump and validated image manifest: E:/Study/RoamSync-deployment-backups/four-turn-20261031. Rollback command from official root: python scripts/rollback-release.py --backup E:/Study/RoamSync-deployment-backups/four-turn-20261031. It restores recorded e7b8177 backend/Web images while retaining current database; rollback itself was not executed.

Final acceptance remains the user's four-turn and modification experience on3000. Real test proved one natural preference answer and a real published candidate plus shared prose; it did not prove universal first-attempt reliability, walking suitability, live prices or product-wide acceptance.
