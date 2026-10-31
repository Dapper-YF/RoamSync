# Candidate authorization repair — 2026-10-31

## Production request and evidence boundary
VERIFIED running API/Worker before work matched6503240; Web retained the known Chengdu overlay. Exact request2949d0ac-ba9f-4259-9f4e-894ecece6a9d in session28d0303f-b7b4-4fa7-a2da-ecddca0cae10: model returned a two-day candidate shape[1,2], then generation_authorization → validate_command failed. validate_decision caught ValueError and converted it to clarify/missing_arguments with the reported generic message. No candidate_prepare/publish/shared_answer events, no pending candidate or linked Run;26.006s, answer_attempts0. This was an authorization/source refusal, not a normal missing-condition clarification or a failed explanation.

Historical raw model output and both quoted spans were not persisted. The diagnostic only says candidate_authorization_not_verified. Therefore the exact historical quote values and disjunct inside validate_command cannot honestly be asserted. Local private sessions.json/api.log retain all available production evidence; no new trace can retroactively recreate missing values.

VERIFIED old6503240 validate_command with the complete literal user message as source raises on:
`inquiry and (not explicit_request or read_request)`.
The appended 我想看看具体怎么安排 supplies 怎么/看看 while the same broad quote also contains the affirmative preview directive. This is a deterministic reproduction of the unsafe scope conflation, not a claim that this exact quote was retained in production. A separate 暂时不要正式保存 is not itself a generation revocation in ACTION_VERBS. A model quoting only the inspection tail or an ambiguous short action also previously lost the user's clear preview authority.

The old session retained another earlier defect: city上海 came from 从上海出发. Budget200000fen/trip_total,party2,start2026-11-14 and four preferences survived; duration2 was retained by the repeated fourth request. The legacy destination is now recovered to苏州 only from the earlier exact user-sourced slot, after proving the present slot was authored by an origin declaration. No historical message or formal trip is rewritten. diagnostic-check.json proves recovery on the actual retained session.

## Control changes
Candidate generation remains a model-proposed action with a plan. bind_generation_source consumes literal current evidence and can recover a complete affirmative preview directive from the actual current user message when model quote coverage is wrong. Every consumed clause must be unique, complete according to action_clause and pass unchanged full-message authorization checks, including quotes, hypotheticals, negative instructions and later revocations. Auto whole-message recovery cannot hide duplicated directives. Model quote metadata does not create authority and cannot erase independent actual user authority.

This binding is only for generate. Modify/adopt/discard do not use the recovery. Formal save syntax, source checks, Validator, Accept and CAS remain. Explicit preview edits can coexist with a save prohibition; affirmative edit-and-save remains blocked from the preview-only adjustment path. No keyword whitelist for the exact Suzhou sentence, second model, new Planner, review loop, prompt/parameter tuning or retry was introduced.

CandidateAuthorizationError adds exact rule codes. Refusal diagnostics store action, source/authorization offsets and lengths, and the rule (e.g. candidate_source_inquiry, candidate_action_not_affirmative, candidate_source_not_unique), allowing reconstruction from the already persisted current message without logging an additional private transcript.

## Safety evidence
157 targeted engineering checks passed in engineering-final.log. Additional canonical/model-span checks plus existing command tests52 passed in model-span-tests.log (overlapping).40 actual PostgreSQL promotion/save/CAS/cancel/concurrent-delivery checks passed in sql-safety.log. Counterexamples include hypothetical, quotation, reported speech, no generation, later generation revocation, duplicated sources, read-only discussion, and inability to borrow preview authority for modify/adopt/discard. Earlier failed duplicate-source assertion and its correction are retained in logs.

## Live validation, all attempts retained
No frozen selector decisions were used in any full live run. Existing GLM/AMap configuration and90s turn budget remained. TestClient exercised actual application HTTP routes against disposable PostgreSQL, recording raw model output and delivered messages; its validate_decision wrapper only records inputs and returns the original function result.

Run1: the exact four original user turns succeeded through true model planning, AMap preparation, candidate publication4 stops/v1/unsaved in18.195s. Raw model JSON was syntactically completed but its prose stopped mid-sentence. This is model content quality, not authorization or delivery failure; raw equals delivered. Same-session explicit removal of拙政园 succeeded to3 stops/v2/unsaved with complete shared prose. An instrumentation KeyError occurred after turn4 while assembling the optional turn5 observation; corrected harness resumed the same session for turn5, without replaying any model decision.

Run2: same configuration and original four messages from a new session completed publication and full shared prose in24.353s; raw inputs/output retained in second/. No prompt or reasoning changes or output selection hidden.

Final-source run (1d268f4 application source under /tmp/auth-final-code in the isolated same-dependency runtime): new session, all four original messages, real unmocked selector and shared GLM. Correct city苏州/start2026-11-14/duration2/party2/budget200000fen/trip_total and preferences/coverage inherited. Turn4 published4 stops at v1/ready/unsaved in23.468s, shared full prose delivered exactly as model response_text. A separately authorized fifth request removed第一天拙政园 with explicit no-formal-save, using exact displayed candidate binding;3 stops/v2/unsaved in27.147s. Second-day stops/windows/routes were unchanged. Full original four-turn input, raw selection/answer, binding inputs, outcomes and raw/delivered equality are in final/ and final-checks.json. No model freeze, fake candidate or formal adoption endpoint was used. The optional isolated SQL trip-count diagnostic had a shell quoting error; no count0 claim is made from it. Server saved=false, no adoption requests and formal table fingerprints are the retained evidence.

This is bounded real execution evidence, not a guarantee that all future model prose is complete or factually perfect. General venue/effort statements are not certified by these checks. First incomplete prose remains visible in the evidence.

## Release and rollback
VERIFIED official main business1d268f4 built from Git archive, deployed with unchanged official start-roamsync.ps1. API/Worker match committed source; readiness/Web health200. Web source-ref verification retains its existing failure because Chengdu overlay is outside Git; exact Web image is unchanged b1fd325e9330ff849ae1dbf571831cfea25b4e0f60fd9b9b98835c3989e1b726. Do not call this an all-components clean source-ref pass.

Five formal travel table fingerprints and migrations unchanged,182 trips. Startup script and Chengdu overlay hashes unchanged. Temporary rehearsal removed. No3002/GitHub/Obsidian operation. Evidence root artifacts/authorization-repair-20261031. Backup/dump/previous-images.json at E:/Study/RoamSync-deployment-backups/authorization-20261031. From the official root, rollback to6503240 with current data preserved:
`python scripts/rollback-release.py --backup E:/Study/RoamSync-deployment-backups/authorization-20261031`
Image manifest identity was recorded and tags retained; rollback itself was not executed.
