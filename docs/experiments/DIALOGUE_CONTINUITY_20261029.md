# Dialogue continuity repair — investigation and acceptance

## Verified baseline and diagnosis

- Source main b17cc16 (business 50f31ff); pre-existing launcher/Chengdu edits retained.
- Local API/Worker image bfa10905, Web df3b1ff8: previous release, not current edits.
- `assistant_turn.semantic_turn`: condition_ack short-circuits contextual answering;
  candidate publication/adoption returns immediately; candidate ValueError becomes
  failure_bundle without a structured continuation outcome. The outer exception
  path similarly ends the turn. Not every early return is wrong: atomic publication
  and adoption must remain authoritative.
- `planning_continuation.continuation_source`: pending_generation stores the old
  request but only literal_conditions can unlock a follow-up. It does not reason
  about an answer to the actual blocker. Candidate adjustment continuation is even
  narrower (current command or fixed result-request wording).
- `literal_total_budget` rejects `预算一共2000元` but accepts `总预算2000元`.
  `approved_tool_decision` re-parses even a stored budget quote; None is then
  compared with the model's amount in build_candidate. Prior binding fixes only
  apply when that parser already succeeded. This is not an accommodation/transport
  coverage question. Read-only search found no retained screenshot turn in the
  current database; attribution is a code reproduction, not a recovered trace.
- Formal path queues PlanningRun with frozen versions; Graph persists status,
  failure and pending_interrupt. assistant_service projects them only after
  semantic_turn has already chosen to hand off. Draft has no equivalent typed
  outcome. Existing Validator/Accept remains the only formal writer.

## Minimal design, reviewed before implementation

Keep existing session/topic memory and pending_generation. Add bounded blocker
facts to that record and a source-bound follow-up decision to the existing selector.
Expose pending work as context, not unconditional execution: discuss keeps it,
cancel clears it, resume may only prepare a preview of the original target/version.
No save authorization is inherited. User input and server version fences remain.
Memory persistence must not suppress the normal answer. Validate budget evidence
once at the memory boundary; use the verified amount rather than requiring every
downstream layer to understand the same prose. Coverage stays a separate condition.
Execution outcomes retain not-applied facts and actionable questions; the next turn
consumes them through the same selector. No new framework, graph or itinerary store.

Simpler alternatives rejected: changing only error prose cannot restore a task;
adding more follow-up regexes leaves the same control defect; forcing all work into
Graph would expand scope without fixing dialogue ownership.

## Acceptance

Source implementation now removes the condition acknowledgement bypass, adds
outcome-backed continuation to the existing selector and pending record, binds
verified budget amounts, and projects formal Run interruptions before selection.
Formal clarification uses execute_planning_run, never a new Run or direct writer;
the claim locks and checks the original Trip version. Failed model transport does
not erase the unanswered question. Raw provider exception text is not published.

MEASURED targeted suite210 passed; Graph/clarification plus new contracts54 passed;
final time-evidence/authority suite37 passed (overlapping, not additive totals).
Initial Windows invocation had two event-loop failures; Linux retry without
ALLOW_MAP_ESTIMATES failed fixture demo setup. Correct isolated fixture settings
passed. One mistyped test filename collected nothing; corrected run passed.

Real GLM + AMap + browser on tmpfs17400: Suzhou consultation and preference reply
did not create a trip. Exact `预算一共2000元` produced verified amount200000.
Injected fee-coverage interruption asked only coverage. First answer hit real model
transport/timeout; repeating only `包含住宿，往返车票另外算。` generated5 stops.
Injected non-budget timeout during day2 addition retained the exact old card;
`那就继续试试。` generated6 stops, same Draft/version1→2, day1 stops/windows/routes
equal, previous places retained. Save and browser reload succeeded; formal activity
names/times/durations and total budget match preview,4 meal windows retained.
Evidence artifacts/dialogue-continuity-20261029/{blocked,generated,nonbudget-blocked,
modified,saved,saved-context,checks}.json. Synthetic data only; official DB untouched.

Yangzhou held-out initially failed: daily_window_source rejected explicit period
clocks (afternoon5) and retry did not consume the previous answer. Period evidence
normalization plus authorized history continuation fixed this boundary. Venue
hours still cannot become daily limits; cancellation/replacement guards remain.
Yangzhou then produced3 real stops. It is now a debugging case, not held-out proof.

Preserved limitations: Suzhou natural advice made unsupported ease/crowd claims;
the new Shantang Street stop overlaps the existing Qili Shantang scenic area in
experience despite different provider IDs. These are not accepted recommendation
quality. Coverage is retained as a requirement, not verified lodging pricing.
Formal Graph projection/claims have automated evidence, not a new real-browser
saved-Trip clarification chain. No universal dialogue reliability claim.


## Latest bounded repair (2026-10-29; incomplete acceptance)
Quanzhou exposed literal budget value versus numeric-only validator contract
conflict; source-contained single-number normalization now accepts both while
preserving basis and CNY checks. Rejected budget receipts become pending questions.
Shaoxing exposed terse daily-window answers without their question role; existing
pending missing_fields now supplies that role. Shaoxing recovered after a real
model day-sequence failure, without repeating the original request.
Ningbo independent case failed authorization, then place resolution. Binding
trace confirmed resume could bind the original task; model source echo remains
an unnecessary second gate, now replaced by server-bound source for generate only.
User-selected Laowaitan was expanded by the model with the current-city prefix;
recover only the user-backed search term, retaining polarity/provider checks.
Latest targeted continuity/input-authority suite:39 passed. Earlier bounded
regression104 passed, before final source-binding/place changes; not a full final
regression claim. git diff --check passed. Production candidate image built.
Final browser retry blocked by rehearsal PostgreSQL exit255 and API exit1;
17400 refused connection. No successful final Ningbo recovery evidence. Temporary
DB was tmpfs; do not assume its sessions survive. Captured JSON evidence persists.
No formal commit, push or deployment this round: acceptance threshold unmet.
Original launcher/Chengdu changes untouched. Studio3002 untouched.
