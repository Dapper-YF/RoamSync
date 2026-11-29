# RoamSync Agent v1 architecture contract

## Unified read-only dialogue (2026-11-17)

As of 2026-11-23 the selector can also identify a user sharing a wish, feeling or update. This uses direct dialogue with no research. A private marker carries that choice through validation to the author and reviewer. The reviewer classifies what the draft actually does and can request the existing single rewrite if it turns a casual remark into a destination guide, a planning questionnaire or unsolicited advice. A concrete request inferred from the conversation still has access to the ordinary discussion, lookup and delegation paths.

Unbound chat without a saved Trip, displayed candidate, pending generation, draft or explicit route target uses `dialogue_service` when `assistant_dialogue_v2` is enabled (default true). Its compact selector consumes role-preserving history and effective source-bound conditions. It can discuss, request read-only POI/web data or delegate; it has no creation, planning, execution, adoption or saved-intention fields. A private server-only marker selects the new answer path; capability validation forbids any operation proposal or write authority on that path. Existing specialized and transactional paths remain responsible for delegated requests.

The author generates natural text, independently of JSON metadata. Research runs as a collector, preserving real Place identities, timestamps, sources and explicit gaps. Semantic search terms are read parameters, not literal entity certificates or authorization; no source/identity guard is bypassed for formal planning. Retrieval has a bounded time budget and one optional semantic replan on empty results. Full relevant role history and compact current/prior evidence are shared with the author and reviewer.

The reviewer returns factual/user-request blockers separately from advisory style suggestions and binds supplied entity/source references. Blockers allow one whole-answer revision; a second blocked draft is not published. Style suggestions cannot veto a grounded reply. Structural reference checks and the existing persistence/revalidation boundary still apply. No lexical deletion, theme prose or split-answer concatenation is used for these conversations. The existing post-commit presentation/media boundary remains the only media publisher. Production diagnostics record counts and timing only; public draft/review capture is opt-in for synthetic evaluation. A semantic reviewer does not certify real-world truth.

Evidence, complete service conversations and limits are in `artifacts/dialogue-repair-20261117`. No migration, new write port or candidate acceptance relaxation is introduced.

## Place discovery and itinerary preview

The traveller's own stated plans are context for recommendations. A new
candidate requires an affirmative request directed at the assistant.
Authorization validates the clause containing the requested operation even
when the model returns a longer quote. The pending request and selector use
the same preview-source check. An explicit "把这两站排成一天" can authorize a
preview, while adoption still uses the existing bound confirmation.

The Web conversation keeps previously prepared itineraries collapsed during
independent companion replies. The user can expand the existing itinerary at
any time. New previews show the timeline and the available decisions. The
answer stage receives the schedule and evidence and explains relevant reminders
in prose. The published place card and its reviewed media own image display.
Model-authored image markup requires revision before prose publication.


## Itinerary edit and route revalidation (2026-11-18, isolated development)

Local visit edits and patch coverage consume the same literal clause projection.
Plan-display controls do not supply an edit verb, and a plan locative scopes a
venue reference without changing its identity. A complete named saved-Trip
duration edit can enter the existing planner through an exact server-read
activity and version match. The planner still grounds the operation against
the formal Trip, verifies the diff and awaits explicit revision adoption.

V2 save revalidation may treat fresh route seconds as equivalent when the
per-leg minutes, rounded up at the precision used by scheduling, presentation
and materialization, match exactly. Place identities, route endpoints, distance,
path, transport and all other evidence still require exact comparison. The
approved snapshot, evidence hash and version remain the source of all written
content. A material evidence change requires approval of a new presentation.
Re-preparation preserves reviewed windows and visit starts when feasible and
never advances a visit solely because a fresh route is faster. No prepared
snapshot, hash format, public protocol or database schema changes.

## Scoped timing for conversational previews (2026-11-18, isolated development)

Preparation separates itinerary-wide availability, individual visit timing and
location-free breaks. A distributive duration binds to the explicitly named
adjacent visits and their day scopes. Dated or daily user break evidence is
projected onto each relevant day and can supplement an omitted model row.
Original literal clauses remain the source. A lunch interval cannot supply
trip availability, and unrelated or speculative times cannot confer authority.

A fully bound request to revise the displayed draft's times compiles against
the server-owned plan and its current conditions. Preparation and publication
retain existing visit identities, use the same draft/version compare-and-swap
and protect unaffected timetable rows. A shorter explicit duration can derive
an earlier end from the agreed start of an ordinary visit. A proposed, unclaimed
meal or rest stop outside daily availability can be omitted during normal
candidate repair. User breaks still go through feasibility checks.

Provider title confirmation can ignore bracket and whitespace formatting while
keeping all branch qualifiers. Explicit address matching, actual provider
identity, evidence freshness, and independent adoption confirmation remain
required. No database or public protocol change.

## Full journey retest and schedule consistency (2026-11-13, isolated development)

V1 form preview fits the full inter-activity leg outside the protected noon
break, using the same continuous-slot condition as formal adoption. A leg may
arrive at the start of a break. A conflicting transit leg is queried at the end
of the break and the selected departure remains bound to the prepared evidence.
Walking and driving reuse the valid undated route. An overfull day remains
blocked. Existing prepared snapshots keep their original serialization and hash.

V2 takes a generic meal or rest interval or duration from a matching affirmative
user clause. A source-bound duration with a noon period starts at noon or later
when the preceding activity finishes. Explicit clock ranges take precedence.
Day/date scope, venue operating hours and withdrawals constrain that projection.
The literal user turn supplies a directly preceding comma-separated day/date
scope even when a selector quote omits that prefix. Explicit lists and inclusive
date/day ranges apply only to their matching days. Questions and unrelated
activity clocks cannot establish a break interval. Scoped duration-only breaks
discard model clock allocations before preparation.
Scoped candidate edits hold the displayed times of protected dates. A timing-only
edit that explicitly retains a meal or free window keeps both displayed ends and
reports a scheduling conflict if the new times cannot fit around it. A new
candidate with a verified total-only budget clears any model-generated daily
limit. Paired Trip storage uses a redundant daily cap equal to that total.

Place options are numbered in the order of the persisted question. Maps point
to each candidate's exact identity. Selection retains the original question and
place binding, and stale buttons remain disabled. Malformed selector output
keeps schema diagnostics and incomplete output retains the provider finish
reason. Ordinary companion chat detects a small set of clearly incomplete
prose endings before display, keeps completed sentences, and records the
`answer_incomplete` information gap through the existing partial result. The
same final text is used in streaming and persisted readback.

These changes use the existing contracts, permission checks and tables. Isolated
PostgreSQL, model fixture and real browser evidence are indexed in
`artifacts/new-user-retest-20261113/REPORT.md`.

## New-user continuity and source-bound form timing (2026-11-12, isolated development)

Explicit requests to preview a city itinerary use the existing candidate command,
not a prose-only completion. A city named in that plan object is a literal trip
condition; negation, reported/quoted requests and city comparisons still cannot
set it. Daily clock windows cannot reclassify a separate trip-total amount as a
per-day rate. Pure durations and generic plan labels cannot become city names.
Place-disambiguation continuation persists each source span's original server
message ID and full user text. If scoped history or its bounded prompt window
changes positional refs, continuation may rebase only to that identical readable
turn and unchanged span. Missing/altered/out-of-scope sources still fail closed;
the selected UUID, latest question, original preview authority and normal provider
checks remain mandatory. Existing questions without origin metadata retain their
prior exact-ref behavior. Ephemeral card-only selected-place observations are
excluded when binding the latest user question; they cannot hide that question
or mint new dialogue authority. Editing a question branches only its visible topic's
prior messages; hidden topics cannot be relabeled as current history.
Generic meal/rest labels align to their literal user source, and
an independently verified user duration is retained when the model proposes the
window. No named venue becomes a location-free interval and no source/quantity
guard is bypassed. Two allowlisted source-mismatch codes improve diagnostics;
arbitrary exception/model text remains excluded.

Discussion may read an exact, still-fresh provider Place from the existing public
cache. Stale or mismatched identities take the existing detail path. Preparation
and acceptance still independently revalidate the real provider evidence.

Dated transit preparation now supplies an optional timezone-aware departure_at
to the existing RouteQuery, using the planned day/cursor after preceding windows.
The AMap v5 adapter converts it to Shanghai date/time parameters. PreparedRoute
retains that timestamp and all nonempty additions participate in semantic and
evidence hashes; revalidation queries the identical planned departure instead of
"now". Old snapshots without it retain their exact hash bytes and old read
behavior. No tolerance or bypass is added: an actual provider fact change still
requires a new displayed candidate and confirmation. Public route queries without
the optional timestamp remain current-time reads. Provider parameter reference:
https://lbs.amap.com/api/webservice/guide/api/newroute .

The v1 form generator remains undated. Its model notes cannot mint schedule
authority. Dated preparation projects only effective user requirement records:
daily windows, exact named morning/afternoon periods, and literal noon break
intervals or durations. Unspecified noon placement is a visible planning
allocation, not a reservation. The existing PreparedPlan v1 output may now carry
source-bound location-free windows and day_constraints; both Web confirmation
surfaces display them. Nonempty additions are included in semantic hashes and
materialize through the existing window/Validator/Accept path. Old snapshots
without these fields retain their exact golden hashes. V1 still rejects v2
schedule_constraints, constraint checks and unsigned activity timing fields.
No new table, migration, model, Agent, side writer or approval bypass is added.

Form total and daily budget inputs are independent. Existing paired Trip storage
is retained: total-only uses a redundant daily bound equal to the total;
daily-only uses the already implied days*daily total. The displayed preview
explains the projection before explicit confirmation. This never derives a
tighter daily allowance from a total. V2's prior disclosed allocation applied to
this 2026-11-12 snapshot and is superseded for new candidates by the entry above.
Schema compatibility, golden hashes, real PostgreSQL adoption and source/owner
guards are covered by test_new_user_flow_repairs.py and the existing promotion
suite. Release and real-browser acceptance are recorded separately in
artifacts/new-user-fixes-20261112; this contract entry is not a deployment claim.

## Weather coverage and form follow-up (2026-11-11, isolated development)

An exact reviewed Nanjing Xuanwu Lake identity (provider POI ID, canonical name,
city and bounded coordinates) supplies stable landscape-component evidence,
without certifying shelter, operating conditions or a whole visit outdoors.
Exact AMap temple taxonomy supplies only a low-confidence mixed_visit hint.
Proactive weather may check its actual activity hours as conditional advice;
evidence retains the exposure basis and the UI explicitly requests confirmation
of actual outdoor exposure. Mixed-place updates require manual adoption even
under an existing automatic policy. The normal writer/freshness/scope guards
remain intact. Older evidence without exposures keeps its original behavior.

Shared connection diagnostics classify known DNS, certificate/TLS, proxy,
refused/unreachable and connect/read-timeout causes by types/errno only. Expected
SSL want-read/write signals cannot turn a timeout into a TLS error. No URLs,
credentials or exception messages are added to diagnostics, and missing historic
causes cannot be reconstructed. Real new form requests reach the configured model.

The v1 undated form remains a list of place rows plus notes. Literal location-free
break labels from the model are moved into adjacent notes, never POI lookup rows
or formal timed windows. A window-only partial edit retains that day's existing
place rows; a fresh window-only plan fails without replacing the original draft.
Named restaurants and unmodified days retain their original handling.

Exact duplicate free-text requirements use latest applicable presentation while
keeping source history. Scope, strength, value and exact text must all agree.
Repeated capture links superseded copies; revocation covers equivalent copies
and day revocation remains local. Web groups identical active free-text records
and edits the latest identity, so legacy source rows do not duplicate controls.
No fuzzy merging, public schema, migration or new Agent is introduced.

Existing persisted rows remain compatible. Isolated PostgreSQL65 and scoped
backend297 plus additional boundary41 pass; live browser evidence and final Web
checks are in artifacts/coverage-closeout-20261111/REPORT.md. Formal publication
is held for the user's personal acceptance; remote deployment is out of scope.

## Final open-item repairs (2026-11-11, isolated development)

The existing model-prose gate treats free/waived/no-ticket/no-payment assertions
as unverified price claims even without a numeric amount. The same control owns
answer and suggestion surfaces. A condition or uncertainty must govern that
particular claim; unrelated unknown opening information cannot certify price.
Server-owned resolved facts retain their original renderers. This lexical gate
is bounded coverage, not certification of all cultural or historical prose.

Forecast requests now parse literal Chinese/Arabic same-day clock windows and
individual times before broad dayparts. Invalid, conflicting, cross-day or past
hours clarify rather than becoming all-day. Minute bounds use covering provider
hours and explicitly disclose hourly granularity. Two optional internal
ForecastPlan display fields retain the requested window and coverage note;
persisted/public protocols and fact requirements are unchanged.

The proactive scheduler initializes only unbound trips or states already bound
to its configured owner. A foreign binding no longer aborts the tick before
pending preview finalization. It is never rebound. Existing worker claim,
evidence freshness, scope, presentation-hash and acceptance transaction guards
remain unchanged. Real browser acceptance reaches preview -> review -> explicit
adopt -> reload, with an isolated read-only business snapshot comparison.

No migration, public schema, new Agent or write authority. Existing rows and
clients remain compatible; isolated PostgreSQL adoption/ownership tests pass.
Evidence: artifacts/final-open-fixes-20261111/REPORT.md (backend421, PG64).

## Remaining presentation follow-up (2026-11-11, isolated development)

Chat failure text now uses existing allowlisted diagnostics to distinguish
connection, timeout, provider status and invalid output without exposing provider
messages, prompts or credentials. It preserves the original task/retry boundary
and does not add automatic business retries or claim an unverified write outcome.
Forecast city extraction excludes requested weather metrics and literal clocks;
unsupported arbitrary clock windows are clarified, never treated as all-day.

Architecture images lacking framing text may use a repository-reviewed scene
record bound to exact subject, city, media kind, Commons file ID and SHA1. Current
city/name metadata, outward-view exclusions, current license and other admission
checks still apply. A changed file hash loses scene approval. Reviewed files are
looked up by their immutable IDs before bounded search, so an English filename
does not hide an already-reviewed image. This grants no POI or planning authority.
No public schema, migration or Agent change. Evidence and live provider/browser
results: artifacts/remaining-closure-20261111/REPORT.md.

## Frontend acceptance follow-up repairs (2026-11-11, isolated development)

The undated form model returns only the requested original day indices and the
minimal name/note activity wire shape. The server rejects duplicate/out-of-scope
days, composes a complete v1 DraftPlan, and preserves untouched days and their
identities. Persisted/public schemas and migrations are unchanged.

Literal requests to give an itinerary candidate expose the existing preview
command schema. Future confirmation wording grants no adoption permission.
Time-only edits recognize explicit preserved fields and a continued end-time
clause, reusing the original schedule before the unchanged preservation guard.
Publication, source evidence, CAS and explicit formal adoption retain their owners.

A current explicit landmark resolves its own pronoun for consultation; it does
not select historical recommendations or establish a POI identity. Literal
building-photo requests retain the landmark name before appearance descriptors.
Architecture discovery requires positive framing metadata and rejects outward
viewpoint photographs; a generic place caption is insufficient. Search remains
bounded, with existing city, license and identity admission. Metadata admission
is not automated scene verification. Evidence and actual browser outcomes:
artifacts/unfinished-fixes-20261111/REPORT.md. No new Agent, tool authority,
database constraint or migration is introduced.

## Presentation rehearsal repairs (2026-11-11, isolated development)

Literal daily-window evidence accepts an affirmative standalone clock range in
the user's trip request and a bound clarification reply. Venue/booking clocks,
quoted/conditional/withdrawn ranges and conflicting standalone ranges do not
authorize a daily window. Recognized bounds and explicit walking no longer
receive default-condition warnings. Candidate publication, source validation,
version fences and explicit formal adoption keep their existing owners.

The undated form generator supplies only its v1 output shape to the model,
validates the resulting DraftPlan and rejects wholly empty activity results.
Failure receipts retain the original draft and distinguish connection, timeout,
provider status and invalid output; diagnostics contain cause types/errno only.
No public schema, database constraint or migration changes are required.

Advice-only subquestions in one city share one final answer. A pure photo
follow-up may reuse the latest user's explicit visual focus as a search label,
never a verified POI identity. Its actual lookup/admission/browser outcomes stay
separate. An explicit photo request can recheck a cached transient lookup error;
positive caches and supplier cooldowns remain in force. Weather date eligibility
uses the trip timezone and does not treat historical/out-of-range dates as a
supplier outage. Evidence: artifacts/presentation-fixes-20261111/REPORT.md.

## Cross-layer condition and preview decisions (2026-11-09, development)

Money evidence provides the amount, unit, category and day scope for memory,
legacy task fields and typed requirement capture. Component and per-person
records cannot become trip-total checks. A dated legacy `budget_fen` record
keeps its API key and is evaluated in its day scope. Reading old misclassified
records can correct their scope without inferring a revoked amount. Derived
totals still require verified factors and unambiguous coverage.

Candidate updates merge the conversation's scoped condition records by identity
and status. A candidate-only revocation survives replay of older topic state.
The builder no longer reparses an accumulated brief on each adjustment. The
same edit resolver handles preview authorization and construction. It separates
save controls from edit clauses and uses field and day scope for time and
transport. Candidate publication, explicit adoption, source verification and
version checks retain their existing owners.

Proactive listing and reconciliation share a preview outcome that checks the
existing adoption guard. A pending revision does not establish readiness.
Reconciliation finishes answered tasks without an adoptable revision. Blocked
suggestions preserve their reason and acceptance rechecks under the existing
locks. Web and Android review proactive revisions in travel updates, where
their status and eligibility are available. Evidence is recorded in
artifacts/root-cause-fix-20261109/REPORT.md.

## Proactive previews with no adoptable activity change (2026-11-08, development)

Existing proactive reconciliation closes a complete revision whose bound review
contains no activity changes: the proposal remains as a rejected audit record,
the Run becomes answered, and TripUpdate becomes unchanged. This does not enter
the formal itinerary writer, change the trip version or imply model/provider
facts were verified. Incomplete reviews and previews with actual changes remain
pending under the existing acceptance checks. Both clients explain the terminal
result and offer no adoption/restart action. This also releases the active Run
so a no-op suggestion cannot block later planning. Existing historical ready
rows are not silently migrated; users can retain the original through dismissal.
Evidence: artifacts/closeout-proactive-live-20261108/REPORT.md, including actual
GLM/AMap no-op previews, isolated SQL66, Web8 and Android protocol evidence.

## Monetary scope and destination follow-ups (2026-11-08, development)

Literal money evidence distinguishes withdrawal of a budget declaration from a
negative upper bound. Meal/component scope takes precedence over person/day
multipliers and cannot become a whole-trip total. Existing effective requirements
retain those statements; recall and restaurant reference-cost comparisons read
that owner without restoring withdrawn values. Ambiguous competing meal limits
remain incomparable. A bare choice such as “那就四天吧” supplies no destination
predicate and must not clear city-scoped history. No new writer/schema or action
authority is introduced. Evidence: artifacts/closeout-20261105/integration-regression-progress.md.

## Current-location navigation and explicit execution transitions (2026-11-08, development)

The existing navigation/start use case accepts a fresh, accurate, source-labelled
GCJ02 origin plus the observed itinerary version and target activity. It resolves
the first/next target from formal execution state, queries the existing routing
provider without database locks, then rechecks the locked trip/session frame.
No synthetic Activity or Place is created. Additive migration0043 allows a null
from_activity_id only with no formal RouteLeg and real_gps observation source.
Exact live retries converge; closed/older starts and late changed-state responses
are rejected. Refresh preserves the start binding while advancing route revision.
User arrival/start/completion, skipping, pause and finish close the corresponding
navigation projection in the same execution transaction. A navigation arrival
callback alone never advances or completes an Activity.

Android uses the installed AMap walk/drive APIs and explicit GPS mode, with
generation-bound callbacks, a user-started location foreground service and source
timestamps/accuracy. Querying a route is separate from starting continuous GPS.
Both commands and observations are endpoint-bound. Before changing routes, the
client reconciles persisted queues with each original session: live records require
exact acknowledgments; terminal/superseded records retain all original payloads
locally with a reason and are not resent as facts for a new route. Device lifecycle,
real GPS/provider and final-source acceptance remain outstanding. Evidence:
artifacts/closeout-20261105/navigation-current-progress.md.

## Scoped daily time edits and mobile rich answers (2026-11-08, development)

Literal travel-day boundary edits use the existing owner/topic/version-bound
candidate preview. Server-normalized bounds retain the other edge and other days;
venue hours, bookings, questions, alternatives and withdrawn requests grant no
boundary authority. Time-only edits retain all stops and expose infeasible bounds
instead of removing visits. Existing preparation, publication CAS, exact reviewed
confirmation and formal adoption still apply. SQL regressions cover consecutive
edits, reopen, stale confirmation and final DayPlan availability. No new writer,
schema field, retry loop or migration is introduced by this change.
Android displays the persisted flat answer presentation, optional photographs,
source links and GCJ02 position maps. Photos require admitted local or Commons
metadata/license bindings, bounded bytes and bounded decoding. External photos
use a separate client with no API credentials or redirects. Media failures retain
the text; maps disclose position-only semantics. Device/UI and real-provider
acceptance remain pending. Evidence: artifacts/closeout-20261105/time-rich-content-progress.md.

## Optional POI and timing preservation (2026-11-07, development)

Prepared optional windows may retain a freshly verified canonical Place. They
participate in evidence hashes, expiry and exact formal identity checks, but not
in scheduled Activity/RouteLeg snapshots or planned totals. Existing PlaceCandidate
rows own their formal identity. Migration0042 adds intent_metadata to the existing
TripArrangementItem owner for conditional start/end, duration and source text;
start_time/end_time/activity_id remain null for unscheduled options. Changing the
choice's identity clears old timing intentions; selection and trip duplication
preserve them. Both clients distinguish these intentions from an actual schedule.
Reference duration/cost defaults are visible planning estimates, never a booking
or zero-price claim. Failed POI verification blocks adoption instead of dropping
identity. The formal database has not been migrated or deployed.

## Compound memory and mobile candidate review (2026-11-07, development)

A literal abbreviated date range and complete list of singular companions may
supply source-bound duration and party count. Questions, hypothetical statements,
plural groups and ambiguous alternatives remain insufficient. A new literal total
updates the older TaskRequirements projection; switching to a per-person/day rate
clears that literal total and leaves derivation in the provenance-bearing budget
projection. No formal Trip is changed by this memory update.
Android complete candidate review displays stops, windows, route references,
costs, constraints and approved photos. Confirmation binds the observed candidate;
expired/blocked/unverifiable evidence requires rereading or refresh. Temporary
answer text is labelled and cleared on interruption; returning to the foreground
can reread the server. UI/device and live-model acceptance remain outstanding.

## Daily transport and explicit blank days (2026-11-07, development)

Draft v2 days may override transport; null inherits the trip default. A current
day-scoped transport request keeps stored stops and untouched days. Whole-trip
changes clear daily overrides. Preparation uses the effective mode for route
queries, activity snapshots and constraint checks; promotion writes and rechecks
the existing DayPlan.route_mode. Additive null mode fields do not change legacy
prepared fingerprints. Candidate presentations expose daily bounds to both clients.
Blank days require affirmative, date-matching whole-day source evidence; negative,
hypothetical and partial-day clauses do not authorize them. Explicit blank days
reuse full-day free-window arrangements and may contain zero scheduled visits.
Evidence and remaining gaps: artifacts/closeout-20261105/candidate-proactive-progress.md.

## Official opening identity binding (2026-11-08, development)

Proactive opening checks accept both legacy AMap POI sources and promoted amap
sources. Promoted records must retain the exact provider URL, unique external
identity tag and its stable canonical identity tag. The reviewed venue registry
supplies the normalized city; names alone do not establish identity. This does
not extend the reviewed notice/date coverage or waive missing opening evidence.
See artifacts/closeout-20261105/opening-identity-progress.md.

The existing opening adapter now declares reviewed parser date ranges; the
trip-update API exposes them as optional opening_coverage to both clients.
This metadata is not an opening fact or ticket assertion. Outside-range requests
return sanitized outside_reviewed_dates without fetching; unmatched in-range
notices return official_notice_requires_review through the existing failure port.
Neither outcome supplies automatic-execution evidence. Year-wide fixture checks
compare declared coverage to the reviewed parser. See opening-coverage-progress.md
in artifacts/closeout-20261105 for evidence and pending live-source work.

## Android proactive decision recovery (2026-11-07, development)

Android consumes the existing suggestion, preview, accept, dismiss, undo and
per-trip policy endpoints. Accept binds the reviewed presentation hash and trip
version; policy changes bind both trip and policy versions and require explicit
scope consent for automatic execution. A persisted journal binds the original
command to service endpoint and trip. Unknown outcomes reread authoritative state;
mutation retries are explicit and reuse the original binding. Listing may include
one owned pending suggestion beyond the latest 30 entries so process recovery does
not lose an older command. Polling is foreground-only. These are implementation
and fixture/SQL results, not physical-device acceptance.

Follow-up 2026-11-08: listing returns an optional pending_lookup bound to the
requested ID, distinguishing found from not_found within the authorized owner
and trip. Absence from a page or an older server's response is insufficient to
clear a command. Only a matching explicit not_found receipt permits atomic local
retention of the original command and removal of its active retry blocker. This
does not establish whether the historical decision executed; the user is told to
review the current itinerary. A retention failure leaves the command pending.
No automatic mutation or replacement authorization is introduced.

## Navigation refresh and mobile delivery queue (2026-11-07, development)

The route-refresh endpoint uses the existing AMap content adapter, outside the database transaction. Only an explicit GCJ02 real-GPS fix no older than 120 seconds and accurate within 100 metres can supply the origin; a planned departure place is not a current position. Transit requires a city. Provider errors and stale evidence remain failures. Existing itinerary/revision CAS fences remain; cancellation restores only the still-current rerouting claim. Fixture tests cover these boundaries, not live navigation.

Android persists pending navigation observations by endpoint, session, itinerary and route revision. The in-flight payload and sequence are frozen before upload and removed only after its exact server acknowledgment. Unsent ordinary telemetry may coalesce, while status transitions remain ordered. Authentication/contract/conflict failures retain the pending data and halt retries until reconciliation; they do not silently clear it. A changed endpoint cannot receive a command bound to the previous service. GPS SDK entry and current-to-first-stop integration have since been implemented as described above; physical-device lifecycle acceptance remains pending.

## Expense correction boundary (2026-11-07, development)

Migration 0041 preserves original expense amount, category, description and creation idempotency key while adding void time and reason. The trip-scoped void endpoint locks the expense, accepts identical retries, and rejects conflicting reasons. Budget totals exclude voided entries; replaying the original creation cannot reactivate them. Listing retains voided audit entries. Both clients now expose input, paginated audit history and explicit void confirmation. Pending commands persist with their original payload; a successful write followed by read failure is shown as saved. Cross-client runtime and device acceptance remain pending.

## Per-day availability storage (2026-11-07, development)

Migration 0040 adds paired nullable day availability times. Null inherits global TripPreferences; a complete pair overrides that day. API read and trip duplication preserve the pair, and formal candidate validation uses the same effective window helper. Promotion now materializes each prepared day window and rechecks it before acceptance. The unsupported-override blocker is removed after the isolated SQL promotion suite passes (40 tests). Both clients decode and show overrides; live model/provider/UI acceptance remains outstanding. This migration has only run in the isolated test database; formal deployment requires migration before the new model is started.

## Location-free window labels (2026-11-07, development)

Temporal qualifiers on generic rest/meal/free-time labels do not establish a POI. Classification matches the complete label and preserves its timing; a venue-qualified label still follows identity resolution. Empty-day authorization and formal materialization guards are unchanged. Evidence: windows-unit.xml, local provider fixtures only.

## Derived budget projection (2026-11-07, development)

The server may compute a read-only trip-total projection from a single verified per-person/per-day rate and the required effective party-size/duration facts. The projection records each factor and source; it is not a literal user total and never writes the budget scalar slot. Missing factors, competing rates, approximate values, component budgets or explicit exclusions do not establish a total. The operation adapter may consume this projection after literal total resolution. Tentative budget updates invalidate earlier monetary requirements across subsequent turns. Existing authorization, candidate validation and adoption checks remain mandatory. Budget projection tests do not certify live planning, confirmation or client presentation.


## Explicit one-day previews and place disambiguation (2026-11-05, development)

For a known single day, the selector may send one day object. The boundary wraps it as the sole day before normal schema validation. A visit's omitted duration can use an explicit duration bound to its exact named visit or list. Same-name alternatives require a current address or a reply to the immediately preceding displayed choices. A unique reply can resume the existing server-owned generate proposal bound to the original request, topic, blocker and source spans. Place freshness, activity identity, day validation and publication CAS still run. The committed stop ID identifies which location to acknowledge. Confirmation and adoption continue through their own authorization path.

## Natural candidate entry repair (2026-11-04; development, release gates pending)

The existing selector remains the only semantic decision stage. A current
affirmative request for a modifiable itinerary constrains that selector to a
real generate command or a necessary clarification; destination confirmation,
general advice, capability questions, queueing, negations and later revocations
do not authorize a preview. Preview authority never supplies adoption authority.
Existing source, owner/topic/version, Validator, publication CAS and Accept
checks remain mandatory; no new Agent, writer, store or migration is introduced.

Literal monetary evidence normalizes Chinese, Arabic and mixed CNY amounts,
retaining total/per-person/per-day, coverage and certainty. Known non-total
amounts remain scoped requirements rather than invented trip totals; tentative
amounts cannot revive an older hard cap. Reference amounts remain planning
context, not strict schedule ceilings. Source-checked raw user facts are applied
independently of complete plan parsing. A failed selection may expose only its
separately typed fact proposals to the existing current-source validator, never
its invalid plan, identities or operation authority. Scoped current user
corrections and explicit withdrawals supersede prior facts.

Explicit daily departure/return clauses establish bounds independently of venue
opening hours. Natural references to the preceding conditions may retain those
verified bounds. This is evidence normalization, not a terrain/walking guarantee.
Development regressions and original failures remain separate; true candidate,
browser, SQL, recovery and authorization gates are still required before release.

## Product closeout boundaries (2026-11-03)

Unresolved route search results never become published place cards. A unique
actual provider POI may outrank generic geographic labels of the same literal
name; multiple actual venues still require disambiguation. Search phrase
normalization may omit a single possessive 的 between literal parent/feature
names, without establishing any place ID, alias or citation identity.

The existing single exact representation repair may remove only unsupported
read_tasks.reason_code diagnostic strings. Other fields, authority, nonempty
duplicate days and all business validation remain unchanged. Explicit dated
daily ranges supply timing evidence, never saving authority. While a candidate
exists, a consultation city stays in that read; its destination memory changes
only through literal destination decisions or authorized new-plan sources.
Evidence and unresolved end-to-end failures: experiments/PRODUCT_CLOSEOUT_20261103.md.

Follow-up boundaries: explicit current-candidate disposal-form save requests
(把/将…保存) use the same source/polarity/current-version authorization checks.
换回 has the same day-local replacement scope as 换成. A version-bound adjustment
whose schedule equals the stored candidate retains that verified daily window;
unchanged item refs with identical explicit duration/time fields retain their
original literal timing evidence, even when placement was assistant-proposed.
Changed or new items cannot borrow that evidence. Bare clock ranges qualify only
inside an affirmative trip-duration sentence, without venue/event-clock context.
The read-only completed answer receives the actual current request, not a generic
completion prompt. A separate bounded request to disclose unreliable evidence
does not count as a hypothetical fact premise; write guards are unchanged.
No migration, new writer, retry loop, schema bypass or Agent was added.

## Dialogue continuity repair (2026-10-29; isolated verification)

Condition persistence does not complete a conversational act. Existing topic
memory pending_generation may retain a typed blocker, original request and exact
Draft version. The existing selector classifies resume/discuss/cancel using a
current full-message quote and the server request ID. This grants preview-only
continuation, never adoption. Conflicts require fresh review; no stale replay.
Budget memory checks full-clause amount/basis once and carries amount_fen; fee
coverage remains a separate literal requirement, not an invented cost guarantee.
Formal Run outcomes are projected before selection; clarification continues the
existing Run through its existing claim/Graph path with an atomic Trip version
check. Validator/Accept and publication CAS remain unchanged. No migration/store.
Evidence and limitations: experiments/DIALOGUE_CONTINUITY_20261029.md.

Release note (2026-10-29): the 50f31ff conversation repairs below are now in local
Docker3000; Web retains the unchanged Chengdu demo overlay. Studio3002 is unchanged.
Earlier "not released" labels describe implementation-time status. This does not
certify complete Chat/Graph integration or overall acceptance. Bounded path/source
findings: docs/experiments/RELEASE_50F31FF_20261029.md.

## Live conversation repair boundaries (2026-10-29, rehearsal only)

Literal destination extraction must not promote a possessive/deictic plan
reference into a city. Existing scoped conversation state resolves continuation.
Provider-classified museums, art museums and exhibition venues map to attraction;
schools, shops and transit stops retain their original category.
For delegated assistant proposals, city-bound fresh attraction search results
with overlapping names may supply a real venue suggestion, published under its
canonical name and checked by the existing route/preparation/Accept pipeline.
This is recommendation selection, not proof of identity for a user-named venue.
User-named ambiguous places still require an explicit choice. No new formal
writer, migration or independent trip store was introduced.
New proposals bind their total budget from approved_tool_decision's validated
current-user/scoped-memory evidence, not model repetition. Model-authored daily
caps outside the existing allowed allocation are discarded; unsupported user
requirements still pass through preparation's requirement checks. Existing
candidate adjustments retain their stored schedule boundary.
Two browser recovery chains have reached day-2 addition and persisted adoption;
these do not certify first-attempt reliability, media coverage, general planning
quality or a completed decision loop.

## Candidate conflict recovery UI (2026-10-29, not released)

A candidate_binding_changed receipt offers explicit session reload, preserving
the original request as editable input, without automatically replaying mutation.
A subsequent user send binds the newly observed candidate with a new message ID.
Chat stream buffers, completion and cancellation recovery are fenced by current
scope/session/request; a different response session cannot replace active state.
Component regressions do not certify live end-to-end behavior.

## Browser candidate observation binding (2026-10-29, not released)

ContextEnvelope.displayed_candidate carries the observed Draft ID/version and
prepared ID/hash/presentation hash. Explicit null means no displayed candidate;
omission retains legacy compatibility. The current web sends an explicit value.
The semantic turn checks it against the owned topic's current publication before
model selection, in addition to the Draft read and publication CAS fences.
It is an observation, never authorization, and restore_context does not inherit
it from history. Conflicts use candidate_binding_changed/not_applied, preserving
the existing candidate. Older clients without this field retain weaker protection.

## Conversation execution rebuild, first slice (2026-10-29, not released)

The displayed candidate binds an exact Draft ID/version. Loading a candidate
must reject a missing, cancelled or changed Draft instead of silently editing
the latest database version. Binding failure enters the semantic turn's failure
receipt with write_result=not_applied; publication CAS and formal Accept remain.
An advice_focus label is context for answering, not evidence that a conversational
task is complete. Rest/relaxation questions use the normal contextual answer path.
No schema migration or new formal writer. Browser-to-server candidate binding,
exploration/decision-loop redesign and real end-to-end acceptance remain pending.
Evidence and staged boundaries: docs/CONVERSATION_EXECUTION_REBUILD.md.

## Formal candidate failure repairs (2026-10-28)

Transport-only edits reuse the stored full plan, changing only mode before
route/time preparation; proposal removal/correction cannot replace its stops.
Bound continuation uses the original authorized adjustment for day protection.
Polite A-not-A questions are not negative instructions; independent negation,
quoted/hypothetical sources and protected days retain their existing guards.
Source-change adoption persists a stale publication, prepares the same Draft
outside transactions, and publishes a new complete preview only under unchanged
owner/topic/conditions/draft/publication bindings. Old authorization never adopts
that preview; new confirmation is required. Resuming old needs_review operations
uses the same recovery. Source hashes and formal Accept checks remain intact.
Generation wire expresses existing duration/interval and consecutive-day rules;
safe diagnostic codes distinguish plan invariants without recording rejected data.

## Candidate conversation adjustments (2026-10-28)

Explicit add/remove/replace requests include polite questions and remain preview
only. Named withdrawals release only their selected item; ambiguous deictic
targets require clarification. A current affirmative transport choice updates
the wire and service boundary together, never silently changing travel mode.
Only affirmative local edit clauses release named choices or contribute target
days; negative removal commands and preservation clauses retain protection.
Day-only transport requests require clarification because this candidate model
currently stores one trip-wide transport mode.
Candidate progress is bound to session/request/prepared version; failed updates
retain the prior card. Reply text distinguishes blocked previews from ready ones.
Prepared public activity notes now use the same reviewed description as preview.
Adoption rejects legacy hidden notes instead of silently rewriting hashed data;
source requirements and user reservation records remain in their original stores.

Stored DraftScheduleConstraints and wire CandidateSchedule are compared using
their complete serialized values, never Pydantic cross-class object equality.
Adjustment preserves existing explicit items by stable ref, day, relative order
and scheduling content; their original provenance and day bounds are carried
forward. Additional explicitly requested items are permitted and still pass the
existing user-source and POI checks. Model-only note wording is not a constraint.
For visit identity matches, fresh provider attraction records may exclude fresh
same-name records explicitly classified as administrative/address/road/natural
map labels. Unknown categories and multiple actual venues remain ambiguous;
literal user-address selection precedes this filter. No ranking or city-specific
fallback, no new write path, no change to adoption/version protection.

An explicit confirmation such as agreeing to the discussed proposal, without a
save command, also requests a new preview of the owner/version-bound candidate.
The prior assistant proposal is supplied as untrusted proposed content, alongside
scoped user changes, never fact evidence or a saved plan. The selector must
produce a generate command; missing commands cannot fall through to a successful
chat acknowledgment. Existing schedule boundaries are constrained on the wire.
No stale prepared plan is revived or adopted by this confirmation.

An explicit per-day quantity or pace change on an owner/topic-checked unsaved
candidate binds a preview-only pending generation to its exact draft ID/version.
The existing selector exposes and requires a complete generate command for that
request; subsequent requests for that pending result may continue it. The
service retains the same draft ID, advances its version, preserves city/dates/
budget and user-selected activities/windows, and prepares new identities,
routes and hashes through the existing pipeline. Explicit adoption and Accept
version/source checks remain unchanged. Reading a current candidate does not
depend on a saved Trip or grant saving authority.

Literal daily visit ranges count visits only, not meal/rest/optional windows;
preparation and correction enforce them. Default walking is no longer a reason
to repeatedly delete proposed stops down to one per day. The existing correction
uses measured routes to regroup or replace proposals without changing user
constraints. User-visible candidate UI omits generic diagnostic/coverage prose;
actual blockers and all service checks remain enforced. Formal user acceptance
is delegated to the user; only syntax/type/build/start checks run in this batch.

## User-directed first chat repair batch (2026-10-28)

Explicit trip budget declarations may omit the yuan suffix after a budget
label. Current-user source and amount agreement remain required; per-day,
per-person, hypothetical and reported amounts do not become trip totals.
Verified date/duration slots outrank duplicate model metadata, while the actual
candidate must still match those bounds. No writer or acceptance guard changes.

Only a fully completed, fully parsed answer may omit an optional suggestion
whose sole schema error is its display type enum. Other schema errors and all
grounding checks remain enforced. Invalid cards are dropped, never reclassified;
truncated JSON is not recovered as success. Followup display text binds to its
own title in both new projections and historical chip clicks, without granting
write authority. User performs formal3000 acceptance; this batch runs only
syntax/type/build/start checks, no model or browser acceptance.

## Product repair: complete budget answers and scoped recommendations (2026-10-27)

Budget destination comparisons use names and bounded experience themes in the
same existing answer call. The server reconstructs the entire comparison from
that shape, rather than filtering individual cost words out of arbitrary model
prose. Quotation gaps and effective spending caps remain visible; no unsourced
travel-time, price or affordability ranking can be expressed by this wire.
Explicit day ranges in adaptation advice retain their lower-bound day groups
and optional extension days; they do not become fixed dates or a saved plan.

Accept revalidates all current errors and warnings and keeps the existing
presentation-hash fence. A canonical route_schedule_adjusted explanation may
survive revalidation only when its complete adjustment list agrees with the
already reviewed difference_summary and every exact candidate/date/final time.
It describes the candidate's prior time repair, not a live validation risk.
Missing or altered bindings do not receive this preservation, and fresh risks
still prevent an unseen adoption. On explicit trip open, a completed weather
check for another Trip version becomes due once; active leases, ownership,
failed-check cooldowns, refusal history and per-trip auto policies are unchanged.

Companion budget presentation reads the current literal spending cap or the
existing server-owned effective budget slot, requiring its value and source
quote to agree. Daily/person amounts, withdrawals, quotations and incurred costs
do not establish a whole-trip cap. Integer-fen example allocations show every
component and their exact total, expressly as spending limits rather than
provider prices. Missing basis or actual quotations remain information gaps in
the existing result contract; prose cannot certify affordability. This adds no
calculation receipt, budget write authority or model retry.

Adaptation-oriented unsaved place recommendations may use an internal strict
selection shape in the existing answer call: names, experience themes, exact
current-user interest quotes, primary/optional roles and bounded day groups.
The server validates quantity, groups and quotes and renders the same public
body for streaming and completion. This wire has no free terrain, shelter,
effort, accessibility, source or authority claims. Ordinary chat, compound fact
questions and formal itinerary reads retain their existing paths; budget
comparison/allocation takes priority. Proposed names remain unverified advice.

One server-assembled advice-only read task may carry an internal
task_context.single_read_task marker when it has no tool/fact or writer work.
If its literal child quote omits a corrective preface, recommendation selection
may recover the complete original current request only with that marker and a
contiguous quote binding. The whole request still passes the same recommendation
quantity, day, factual and compound-question gates; interest quotes bind to that
whole request. Multiple tasks, route/fact reads and writes receive no marker.
This adds no model call, retry, capability or write authority.

Persisted planning transit now reuses the place provider's exact city-code
resolution and real route validation, adapting to the original route tuple.
Neither city lookup failure nor missing route geometry yields an estimated
transit success. Route followups read the existing server receipt and answer a
unique explicit available-time cap without acquiring itinerary write authority.

## Product repair: conversation controls (2026-10-26)

History/read/fork/cancel endpoints use the authenticated local owner. Existing
single-owner local sessions may be inherited only by the configured owner;
new ownership and parent/topic metadata live on AssistantSession.applied_actions.
Fork copies only the prefix before the edited question, retains the original
conversation, and strips candidate/preview/Accept authority. Formal Trip state
is never reverted by editing history. Cancellation stops the exact active stream,
rolls back unfinished work and persists already displayed public prose as an
interrupted turn. A racing committed completion wins; cancellation never undoes
an adopted plan. Interrupted turns are excluded from future execution context.
Optional followup_question is presentation text, not new writer authority.

## Product repair: cross-day execution references (2026-10-26)

Selected planning context retains days referenced by current activity,
navigation target or first impacted activity even when another day is requested.
Every activity on these additional days is protected as outside_requested_scope;
the editable set remains limited to the requested days. Truly unknown execution
pointers still fail the existing invariant. This ports the minimal 322f553 fix;
no model, persistence, validator or adoption authority changes.

## Parallel closeout bounded repairs (2026-10-26, integration)

An optional ReadTask.advice_focus carries the same explanation focus as its
parent decision. Only one pure, source-bound explanation may recover its full
current inference question from a unique literal trailing instruction; peer
tool tasks and writer decisions do not acquire this context repair. A malformed
budget-balance task quote may bind to the complete current message only after
the existing integer-fen calculator validates every operand, budget role, basis
and cost-coverage obligation. This changes no write authority.

A separate budget-context clause must match the complete supported declaration,
including both sides of the amount. A cost such as an over-budget service fee
remains a coverage obligation. Opening-hours reference/capability recovery is
limited to one complete property expression and one server-owned referent;
ordinary address, unknown-relation, route, negative and hypothetical tasks do not
enter it. Candidate POI lookup with no exact identity presents the actual
provider name/address for user confirmation instead of binding a partial name.

Explicit attraction counts do not become unsupported duration edits; mixed or
incomplete duration operations still clarify. No business table, public endpoint
or alternate acceptance path was added by these parallel deltas. Integrated
targeted tests pass (167), followed by 2183 official-source backend tests with no
failures or skips. Six official-source public B turns use real GLM/AMap/search,
retain the same app hash and leave all eight business tables unchanged. This is
public regression evidence; whole-product acceptance remains unverified and the
overall product remains NO-GO.

## Stage6 condition and arithmetic sources (2026-10-25, in progress)

DATE_TOKEN, anchored_date, scalar source counting and literal date declarations
share one grammar. Unambiguous slash dates and unpadded ISO dates normalize;
ambiguous/invalid declarations are distinct from absent dates. The creation
adapter checks dependent current date clauses and rejected receipts even when
the action quote is shorter or the same message has another read subgoal.
Unapplied new dates cannot fall back to an old effective departure date.

Withdrawal metadata retains removed values, source, subject and scope without
restoring active records. Read and acknowledgement show actual effective values
separately from withdrawal provenance. Re-adding one condition suppresses only
that condition's withdrawn display; other removed provenance remains.

Optional ReadCalculation on an existing decision/read task is read-only. It
binds each proposed integer-fen operand to the complete current literal cost
group, expands item qualifiers from its source clause, validates completeness,
duplicates, currency and compatible explicit basis, and computes integer sums/
balances. Unknown amounts/rates/relations clarify; quantities are never silently
multiplied. Receipts concern listed input amounts, never a complete final bill.
This development contract has targeted tests and unresolved real composite
answer failures; it is not a product acceptance claim.

Read-only selector projection keeps effective conditions, stable referents and
the saved snapshot; old questions are not current source spans. Unneeded writer
schemas are removed and unreachable definitions pruned. The existing literal
action guards control this projection only, never grant new write authority;
the original downstream operation/source/identity/Accept checks still run.

One confirmed day may have an exactly identical item accidentally repeated in
the days container. Only that duplicate namespace fault can request one visible
lossless repair, with the original items untouched and the returned JSON equal
to the unique expected representation. Unknown data/new items/multiple days do
not qualify. Full schema, source, identity and business checks run afterwards.

## Stage6 saved duration operations (2026-10-25, development)

SavedDurationChange is server-owned internal metadata on GroundedIntent and
PlanningGoals, never a model-authored SemanticIntentDraft field. Each operation
binds its literal action position, target ID/day/version, trip version, set/add/
subtract semantics, baseline minutes and exact allowed result. Explicit text
does not union an unrelated UI selection. Incomplete, conflicting, mixed or
unresolved operations clarify atomically; one valid operation cannot discard an
unknown sibling. Duration quantities are not new place queries. A closed list
of existing conditions followed by preservation language is workflow context,
not a newly persisted personal/trip requirement.

The original Planner/Revision/Validator/Accept chain remains the only writer.
Existing scoped preservation fills omitted peers; supplied changes still pass
the shared Revision diff. The hard saved-duration goal rejects wrong deltas,
other activity differences and route mode changes across all retained days.
Route IDs/freshness/provider labels may refresh through the existing route
adapter; preserving transport facts does not promise byte-identical route rows.
Worker re-grounding rejects changed operation bindings rather than retargeting
a new ordinal after a version/order change. No new table or public endpoint.

Authorization checks use exact action positions and their own object context.
"保存版本" is a baseline noun; "暂不采用" denies adoption without denying a
separate affirmative preview modification. Later named revocations still apply
to their corresponding action/object. The explicit adoption prefix "明确" is
accepted only within the existing complete affirmative adoption clause; displayed
ID/hash/version and all original quoted/future/negative guards still apply.

## Stage6 shared read references (2026-10-25, development)

Saved activity ordinals share one server-owned parser and chronological order
with Handbook. Bare mixed-agenda references require complete item coverage;
ambiguous ranges/order stay gaps, never silently widen to a whole-day read.
Independent saved-value goals project the same detached MVCC snapshot. A denied
goal does not execute through fallback; whole-trip goals clear inherited day
scope; deduplication cannot turn a known record into an absence claim.

Comparison order and conversational focus are distinct. Focus is reconstructed
from effective user clauses and exact known referents, updates per clause, and
does not mutate historical cards or grant write authority. Named and deictic
subjects participate together; ambiguity clears focus. A narrow opening-hours
read recovery may bind one complete source expression to its unique server
referent and restore an omitted facts capability. Unknown subjects/relations,
route arguments and unresolved references are not rewritten. All existing
source, negation and identity checks then run. No new writer/table/Accept path.

## Stage5 displayed-review context transport (2026-10-25; isolated regression)

A server-captured SavedTripReadSnapshot may carry only the supplied displayed
Revision whose trip/run/hash/base version/pending status and review completeness
already passed the existing read gate. Companion receives this detached field
independently of selector intent. Its absence never triggers a latest-pending
lookup. Unbound incoming copies are cleared, snapshots for a different Trip are
rejected, and each consumer receives a deep copy. Formal itinerary values and
unaccepted before/after proposal values remain separate; no read authorizes
Planning or Accept. No new query, public write endpoint, table or adoption path.

The direct answer receipt distinguishes captured context from actual delivery
through Reader; availability is not answer completion. Both deterministic and
Companion projections retain hash/version identity. Provider instructions use
review.changes[].before/after and prohibit claims that proposal values are saved.
Evidence: stage5 baseline Reader replay fails, targeted51 pass, Astra boundary
review. A real generated Suzhou pending object is cloned exactly into fresh test
DBs. Live selection reads75->60; replaying the original failed direct selection
with a live answer provider also reads75->60 and preserves all formal rows.
Two earlier network attempts used an incomplete test proxy mapping and failed
before selection; retained as harness configuration failures. This is public
regression evidence, not a new independent score or full golden-chain acceptance.

## Stage4 request scope corrections (2026-10-25; acceptance in progress)

Request-local source indices do not truncate a longer exact task quote, but
address decoration requires a direct name/address relation; a denied lookup
cannot borrow an earlier introduction. Ordered raw mentions retain unresolved
slots and authorize search only. Unique provider results upgrade raw slots;
same-name results never replace an already bound ID. Duration-to-replan
normalization reuses existing rules only for one complete target subject and
operation, preserves constraints and still requires normal authorization.
Containing action clauses include dependent question suffixes; preview and
revocation share action families. No new formal writer, table or Accept chain.
These bounded corrections remain under development; stage3 NO-GO is unchanged.

The selector now has one state-specific NEW/CANDIDATE/SAVED wire contract.
Returned raw fields must match the same action surface; even empty unavailable
fields are rejected. The v2 item schema exposes runtime-required stable refs.
One representation repair requires an explicit provider response exactly equal
to the predeclared permitted JSON difference, followed by full source/identity/
business validation. It cannot supply adoption, remove unknown constraints or
erase user timing. Read-only field/enum namespace and scalar text representation
repairs preserve every other field. Failures never become a prose itinerary.

Validated direct subjects retain their read references. Explicit position and
stable explanation leaves use independent results; private identity-only flags
commit only if the explanation leaf fits. A write preview retains separately
validated read goals and their results. Rejected candidate operations do not
cancel independent reads. Exact subject departure only withdraws already owned
trip conditions; personal/global conditions remain, and the legacy party-count
projection agrees with the server memory. Broad or unlinked legacy conditions
are not silently revoked. Receipts remain the only update acknowledgement basis.

Existing PlanRevision reads add computed presentation_hash and review, without
a DB owner/migration. The hash covers revision/run/trip, normalized before and
proposed snapshots, difference, reason and stable validation risks. The review
includes additions, removals and changes from the bound before snapshot; missing
names/history disables natural-UI adoption. Passive displayed id/hash never
authorizes a turn. Only a current explicit approval uses the existing accept_plan
handler with session/latest-Run/Trip/message/version checks. Accept rechecks the
hash under Trip then Revision locks, and again after current validation; changed
content or risks require another review. Natural-UI buttons use the same message
chain. Explicit legacy form/HTTP edits remain distinct supported operations.
Pending-change queries capture only the explicitly displayed matching Revision
in the saved reader's same read-only repeatable-read unit, never guess the newest
pending object. Formal values and proposed changes stay separate. Final real
model/browser/holdout acceptance is still pending; this is not a GO declaration.

## Stage3 frozen acceptance boundary (2026-10-24)

MEASURED product758477f: engineering1902+38 backend and265 Web pass, but
independent sealed3/20, complete groups0/5 and browser full chain fail. The
contracts below are implemented guards, not a claim of reliable model task
completion. Request-local source fragments can lose shared child dependencies;
action/object classification can reject a legitimate saved-duration edit before
Run creation. Preserve strict source/authorization validation and existing
Revision/Accept rather than bypassing rejection. Sample unauthorized writes0
and confirmed critical0 do not prove universal safety. Used sealed questions
are now regression-only. Evidence and remaining defects are recorded in
PRODUCT_CLOSEOUT_STAGE3_20261024.md; no official integration or deployment.

## Stage3 shared read projection (2026-10-24; isolated candidate)

Requirement support is a server-owned read_tools receipt, never a Planner result
or adoption authority. State requested/related_information/supported/
insufficient_or_stale is accompanied by source, scope, bound place identity,
expiry, observed coverage and missing link. A route estimate is supported only
when ordered endpoints and explicitly requested mode match the route adapter's
own binding and freshness. No card-union or missing mode may certify support.
Food, accessibility and spending references remain insufficient for whole-meal,
zero-walking or final-bill guarantees. The existing bounded answer repair and
lexical guard are safeguards, not exhaustive semantic proof.
ReadTask private clarification markers retain independent valid peers across
validation/dispatch; the model cannot supply these private markers through JSON.
ReadTask may reference a request-local CURRENT user_source_spans entry. The
server restores its exact literal quote, consumes the transient source_ref once,
then performs the same argument/identity/polarity checks. Historical span IDs
cannot authorize current reads. A completely blocked batch becomes one targeted
clarification; mixed batches retain valid direct/lookup siblings.

Saved-trip modifications use the existing PlanningRun/Revision/Validator/Accept
pipeline; ordinary chat cannot invoke the direct arrangement item form writer.
The selector omits unavailable candidate/planning contracts by current object
state. Saved modification schema recovery may remove only an empty redundant
preview wrapper after one explicit model repair and exact remaining JSON equality.
Substantive fields are never reconciled or silently removed.
Local unsaved candidate changes preserve server-published times and effective
window intervals; these remain planning allocations, not user appointments.
Overlap blocks adoption. Final Accept mutates only differing Activity rows;
Trip version and route/accept metadata retain existing atomic fences.

CandidateCommand adds optional source_refs (item_ref -> request-local literal
user span ID). The server restores that exact span before all kind, quantity,
identity, date and route checks; IDs never authorize operations. Named visit
quantities must belong to the same source clause; windows need their own type
evidence. Unknown source IDs fail closed. No persisted Draft schema change.
Workflow controls such as a save denial are not travel requirements. Preview,
modify and adopt have distinct revocation scope, including same-target pronouns.
Strict selection format recovery extends only to demonstrably empty unexpected
root metadata on generate/modify without memory/intention writes, once within
the existing 30s/90s budgets and exact known-field equality. Substantive unknown
fields, adoption, missing/nested errors, policy failures never qualify.

Stage3 memory updates add a versioned latest_receipt in the existing session
memory JSON. All proposals start rejected, then acquire validated application
outcomes; repeated literal/semantic processing merges same-message receipts.
Effective fields and subject/scope are retained; standalone acknowledgements
are server rendered, and replies/context persist atomically with the receipt.
This is conversation-condition data, not formal Trip write authority. Exact
subject-bound removals cannot erase a different participant's identical value.

Read validation and execution share one parent-request reference projection.
Same-turn literal subjects may bind elliptical read clauses but remain ID-less
search mentions until provider resolution. A result or reverse route cannot
renumber an existing comparison; an explicit reordered comparison may. Typed
read_tasks survive a redundant direct root label and undergo full source and
city validation. Split answers retain their original parent question as read-only
context. Companion consumes this projection instead of separately interpreting
place pronouns as Suggestion IDs. Incomplete reference resolution is not complete
identity evidence. No new writer, public DTO, migration or approval authority.

## Stage2 conversation continuity candidate (2026-10-24; acceptance pending)

Read-only ordinals bind persisted POI card identities in the current topic/city,
ordered by the user's explicit list or presentation. A one-member follow-up
does not renumber a prior comparison. Individual task source quotes remain
literal contiguous spans; task identities cannot borrow a peer's name. Explicit
saved-day scope can be shared by read subgoals, using one bounded saved-state
snapshot. Scoped/ordinal saved reads are deterministic; impact analysis remains
with Companion. Original-reason reads share the existing session read lock.
Memory subject provenance is current-user data, never mutation authority;
companion withdrawal removes matching records only after all checks pass.
Unknown candidate fields still fail closed. Natural-language duration edits
no longer write Activity directly: they use the existing Planner/Revision and
explicit Accept chain. No new migration, planner, validator or adoption writer.

## Saved-state selection protocol recovery (2026-10-24 closeout candidate)

The selector retains a single 30-second total budget within the 90-second turn
deadline. A completed JSON object with only unexpected root members may request
one explicit model protocol repair ONLY for an already server-captured pure
itinerary read, with no candidate, mutation, intention or memory update. All
request/context/saved-state inputs are captured once. The repaired object must
pass the full strict schema and retain exactly every original recognized member
and value; changed or added scope/targets/capabilities/authority are rejected.
Existing source and policy validation still applies after repair. No tools or
memory updates execute from invalid output. This is not extra=ignore or JSON
salvage. Nested/missing/invalid fields, malformed JSON, writes, provider failures,
incomplete/refused output, cancellation and policy rejection do not retry.
One transport-only reconnect is allowed before any public body, shared by the
initial selection and format repair, for a connection failure or network timeout.
It repeats the identical frozen request within the original 30-second budget;
authentication, rate limits, filtering, schema and business failures are excluded.
The first model failure remains in diagnostics and reconnect status is public.
Diagnostics record attempted/completed/failed recovery without raw provider data.

The 2026-10-26 product repair distinguishes full multi-day candidate generation
from lightweight intent selection: when the scoped selector must emit a complete
candidate for two or more known days, its generation budget is 60 seconds. The
whole turn remains 90 seconds including all preparation, format repair and the
single transport reconnect. Ordinary reads and one-day intent selection retain
30 seconds. No authority, schema or adoption guard changes with this budget.

Uncertainty in generated prose applies only to its own proposition, not unrelated
travel assertions joined by commas or conjunctions. This closes a measured caveat
bypass; it does not establish general requirement-to-evidence verification.
Implementation and new evidence: PRODUCT_CLOSEOUT_AUDIT_20261024.md.

## Conversational candidate v2 (2026-10-24; candidate only, NO-GO)

Product89b81e8 extends existing Draft/PreparedPlan with strict version2, stable
item refs, source/duration and explicit meal/rest/free/blank windows. Version1
hash semantics and checkpoint execution remain independent. Model-selected IDs,
legacy broad intent and creation metadata do not authorize v2 writes. Current
literal affirmative operation coverage and server-resolved place identity are
required; questions/hypotheses/reported/withdrawn or partial compound commands
fail closed. Same-Draft edits merge unchanged refs on the server.

Provider preparation and refresh run outside business transactions. A one-way
PreparedPlan→CandidatePresentation content digest binds owner/topic/conditions,
draft/version/prepared/evidence and visible content. Durable v2 confirmation
creates authorization only. Atomic operation→Trip→Revision→Run→Draft locks,
then session publication lock, protect original materialize/Validator/Accept,
window equivalence, draft consumption and receipt in one transaction. Failure
rolls back formal objects; retries cannot create another Trip. Legacy clients
cannot rebind or overwrite v2. Saved Trip edits retain PlanRevision/Accept.

Formal Activity returns canonical PlaceRef; reviewed media additionally binds
provider identity and coordinates. Unsupported constraints/optional identity or
time/per-day overrides are explicit blockers, not silently dropped values.
No migration. Exact full tests1792+38/Web265 and red-green PG/authority evidence
are in CONVERSATION_ITINERARY_REDESIGN_20261024.md. Fresh real conversation
quality fails; public ownership P0 remains. Neither engineering tests nor
partial B/Astra review authorize release. B preparation snapshot differs from
final code; exact final A regression is separate evidence.

## B3 scoped saved-trip read candidate (2026-10-24; not released)

Internal read selection may carry server-validated page day/activity IDs into a
detached bounded Trip snapshot. Selection and Companion project the same saved
facts, Trip version and explicit scope/coverage; truncated reads never establish
absence. Read IDs and saved-state facts are not action authorization and are not
persisted as travel memory. Original rationale still comes only from the existing
accepted-revision reader. This changes read projection only, not candidate,
Validator/Accept, operation permissions, Graph states or the public message DTO.
Evidence and limitations:AGENT_B3_SCOPED_READ_PLAN_20261024.md.

B3 capture uses a separate short REPEATABLE READ READ ONLY unit on the caller's
database URL, closed before selector/provider I/O, without committing, rolling back or
flushing the caller. captured_at is the UTC instant immediately before the first
data SELECT establishes its MVCC snapshot. Versioned Trip/preferences changes
observed after capture reject the read; this is a freshness fence, not a promise
against later changes. Execution status can change without Trip.version advancing
(trip_execution_service), so MVCC, not double version checks, establishes
cross-query coherence. Original rationale and saved notes require the captured
Trip version still to match and otherwise report needs_retry, not missing reason.
To avoid saturated business callers deadlocking while borrowing a second pool
connection, capture uses an independent NullPool engine with bounded admission:
at most two read connections per application event loop/process, no idle read
connections, five seconds maximum admission wait, and finally close/dispose and
release on exception/cancel. Total per-process connection budget is the existing
business-pool maximum plus two (default15+2), in addition to separately budgeted
workers. This is not a business-pool size increase or a high-load capacity proof.
Initial capture failure preserves the existing AssistantToolError API path;
stale rationale during answering has read_tools.itinerary_read.status=needs_retry.

## A2 planning transaction and execution ownership candidate (2026-10-23; not released)

Planning reads immutable server facts in short sessions, then resolves semantic,
web/model/POI and route evidence outside transactions. Prepared intent binds the
original request, page IDs, Trip version and independent preferences version.
Write units lock and recheck these facts; stale evidence fails rather than being
rebased onto a new user decision. Prepared operations skip the legacy router and
are only grounded/policy-checked downstream. Atomic commit=False callers must
prepare first; repositories never commit/rollback a caller just to permit I/O.

Each Worker claim has a unique token and independent checkpoint thread recorded
in existing trigger_snapshot.worker_checkpoint_thread. Legacy runs without this
field still resume thread_id=run.id. A reclaimed attempt cannot publish revision,
status, provider metadata, trigger, failure, progress or pending-interrupt writes;
short leased write units lock Trip then Run and check owner and live lease.
Heartbeat and cleanup use conditional writes. An obsolete heartbeat cancels its
execution; a normal approval/clarification interrupt stops heartbeat without
cancelling its final checkpoint. Expired/null-lease orphan recovery respects a
liveness grace; shutdown cancels and awaits work, and claim DB errors back off.

API clarification resumes also acquire a unique execution claim under Trip→Run
locks, require the persisted clarification interrupt, exclude duplicate resumes
and preserve that interrupt's checkpoint thread. Lease loss returns HTTP409.
Repeated experience extensions merge trigger metadata instead of discarding the
checkpoint/provenance. Creation persists the grounded prepared_intent v1 envelope
after dual-version checks, including the repaired preferences version; it is an
internal server handoff, not a client authorization field.
The clarification claim atomically stores the literal answer, original question
and request receipt. Replacement attempts read these server-owned answers in a
fresh checkpoint and retain the total two-answer bound; a crash after claiming or
during planning cannot silently discard a user's accepted clarification.
Strictly bound old second-clarification checkpoints can migrate their server-stored
append-format answers separately, retaining original authority and rechecking the
prepared envelope. Unmigratable history returns recoverable HTTP409: its current
claim restores the original interrupt, preserves answers/receipts and prevents
automatic retry loops. A new explicit planning request is required; invalid old
expanded text never grants new operations.

Accept, Validator, authorization and public version rules remain. No new table or
migration. Experience snapshot refresh can be read-only and is applied with its
fingerprint in the fenced final unit. Shared route cache evidence is independent
of business transactions and cache estimates still require explicit permission.

Do not run old/new workers concurrently on these candidates: old code does not
understand ownership tokens/checkpoint selection. Four product gates and full
combined regression remain required; P0 user/Trip/session ownership for public
access remains unresolved. Evidence: docs/evidence/reliability-a2-20261022/.

## Agent quality B isolated extension (2026-10-22; not released)

Candidate c83a93c from f116ada extends only server-owned session conditions:
personal/trip/topic/destination scopes and bounded withdrawn provenance distinguish
unknown/revoked/superseded values. A city withdrawal detaches old place, route and
Trip read context; it grants no write authority. Relative date retries use the
stored receipt date. This does not create a persistent profile or cross-session
memory. Legacy personal labels are ambiguous; A owns the integration migration
fence, including the bootstrap counterexample reported by B.

Research receives effective conditions plus per-POI source-bound decision support.
Only compatible per-person meal budgets may be compared with reference meal costs;
total/daily/lodging budgets and unknown costs remain incomparable. Arithmetic is
server computed. Reference-only practical comparisons can render without an extra
answer generation; external reviews, menus, actual bills and internal walking are
not inferred. No public request/response model, schema, permission, Graph state,
failure code or candidate acceptance rule changed.

Overall NO-GO: untouched holdout 5/20, including unsupported effort assurance and
lost compound/hypothetical tasks. No release recommendation or new complete live
creation/modification/adoption acceptance. See AGENT_QUALITY_B_DELIVERY_20261022.md
and evidence/agent-b-20261022/ for exact raw answers, failures and scope limits.

## Journey handbook and independent intentions (2026-10-22)

The handbook is a read projection of existing Day/Activity/ArrangementItem and
Revision state. Omitted protected activities remain visible and immutable;
preview navigation never rejects a candidate. Day/activity UI IDs use the existing
message fields and are checked against the session Trip before execution.

The existing single capability decision may additionally propose saved_intentions
with exact current-user source clauses, literal dates and fuzzy periods. A bounded
service validates provenance and saves only an independent SavedIntention record,
atomically with the reply. It never creates a Trip, Activity, appointment or order.
Receipt time is stored before model work so retrying a message after midnight
does not move relative dates. False/quoted/hypothetical/third-party sources fail
closed. The rollout switch cannot acknowledge an unperformed save.

Known local session IDs scope reads; there is no new all-user enumeration endpoint.
Revoke uses expected intention version. Explicit transfer locks Trip first, checks
both versions and date/city constraints, creates one existing ArrangementItem and
marks the intention transferred in one transaction; it never assigns a clock.
Source-session deletion sets the nullable source link to null, preserving the item.
This is one additive table, migration 0038, with no new planner or graph workflow.

Current-turn planning handoff also retains literal named-place queries from the
same validated decision. Persisted Worker replay requires the same message, Trip
and base version and re-grounds names; no model-authored identifiers confer rights.
The existing research, Validator and Accept remain the only scheduled-plan writers.

Change-control evidence, rejected attempts and release status:
JOURNEY_HANDBOOK_20261022.md and evidence/handbook-20261022/. Prior baseline tests
remain applicable; synthetic UI prototypes never establish real-provider success.

## Practical answers and selective NO-GO extraction (2026-10-21)

The two rejected experiments remain rejected as branches. Independently adapted
hunks add literal current-clause quote recovery, category/count checks and final
grounded walking-limit guards. Missing/estimated/transit route evidence is
unknown, never zero walking; satisfaction covers inter-activity travel only,
not on-site or transit-access walking. Final Validator and Accept both enforce
the current grounded hard limit. UI states that scope.

The single capability decision distinguishes a conditions-only update from an
answer request that also changes memory. Authorization belongs to a literal
affirmative current-user clause; other time/place restrictions do not silently
cancel it. Quoted/hypothetical/revoked requests still fail closed. The existing
tool router has one shared two-generation parsing/field-repair budget, including
subsequent preview correction, and cannot bypass action-target/version guards.
One-city flexible previews support 1–7 days (30 items maximum); 第N天 windows are
checked against explicit creation dates and literal clocks. Ambiguous manual POI
choices expose provider area/address instead of silently selecting the first.

A server-validated current-trip modification enters the existing preview directly,
without a second router rewriting it into an oral answer. Worker replay can reuse
only the persisted current-turn operation bound to the same original request,
Trip and unchanged base version. Grounding, target permissions, Validator and
Accept still run against current server state; a version mismatch rejects reuse.

Actual prior route values may inform follow-up advice, never prior model prose.
Source gaps preserve useful identity and conditional decision strategies. One
bounded answer repair shares the existing two-generation consultation budget;
remaining recognized route/effort/merchant guarantees are removed atomically.
Numeric travel durations/distances in general model prose also require repair or
atomic removal; server-rendered route measurements retain provider attribution.
This lexical check is not universal fact validation. No additional audit model,
second planner, migration or image-layout change. Implementation/evidence and
release status: QUALITY_INTEGRATION_20261021.md.

## Assistant P1 illustrations and conversational conditions (2026-10-21)

The same semantic decision may extract current-user condition deltas and judge
whether illustrations help. Server-owned conversation_memory in session JSON
retains exact source quotes/message IDs, anchored dates, scalar overrides and
explicit preference replacement/removal. Client memory, speculative/quoted
alternatives and third-party instructions do not confer state or write authority.
Effective conditions supersede older prompt turns. City changes preserve personal
conditions while dropping old POI focus and destination-bound requirements;
topic epochs/new sessions isolate old context and old Trip reads. Compatibility
adds optional POST sessions new_session=true, mutually exclusive with old IDs,
and preserves old records. Existing planners, preview/Validator/Accept/version
checks remain the only formal writers. No migration or additional decision model.
Exact standalone personal declarations inside compound city/date messages have
a bounded literal assist (for example 不吃辣), so a missing selector memory patch
cannot silently drop them. It uses the same current-user evidence guards and
confers no tool authority. Recall acceptance checks persisted values/provenance
and reload, rather than accepting answer text that mentions an unsaved condition.

Optional final-answer visual_subjects must occur in validated prose. At most two
parallel actual image reads use public provider URLs/identity guards, one attempt
per query and at most eighteen seconds within the remaining consultation budget.
They cannot alter prose status or become factual citations. Browser images load
without reserving blank cards; failures disappear. Topic images flow beside their
matching paragraphs with no visible reference-photo badge; source/license
disclosures remain accessible. Metadata retains usage semantics. No remote media
proxy, model-authored URLs or invented licensing. Evidence/deployment status:
ASSISTANT_P1_20261021.md and evidence/assistant-p1-20261021/release.json.

## Assistant P0 reliability and semantic capability selection (2026-10-21)

The configured local assistant uses one bounded semantic capability decision
over scoped user history and server-read Place/Trip context. Stable advice and
attraction overviews need no external tools; POI, web/Extract, route, existing
fact resolvers and itinerary reads are selected as needed. Server provenance
and current-utterance authority checks precede execution. Canonical provider
names/aliases may ground lookup identity; ambiguous results require user choice.
Planning intent hands the original user request to the existing writers,
Validator/Accept and version fences, never to a second planner. Explicit UI
command handlers remain. Legacy clients retain a separate history scope.

Consultation uses a 90-second work deadline, one selection call (plus the
restricted protocol repair and single transport reconnect defined above), and
at most two answer generations shared across repair and transient retry.
SDK retries are disabled in this scope. No JSON-prefix salvage, authority
relaxation, filtered-output retry or unvalidated partial publication is allowed.
Read network work runs after committing the caller's read transaction; reply
persistence locks/reloads and checks the session snapshot and message identity.

Compound read requests preserve the union of approved capabilities. POI-to-web
and endpoint-to-route dependencies stay ordered; independent route, fact, web
and saved-itinerary parts run concurrently. Reader access to the caller's SQL
session is serialized and committed before its external calls. Components share
one answer-generation budget; timeout/failure retains validated sibling results.
Public answer deltas are buffered until the components are assembled, so repairs
cannot interleave contradictory partial streams. Generated prose/clarifications
cannot claim unexecuted formal writes; existing saved state can still be described.

Additive message execution_summary stores allowlisted correlation, capability,
status, timing and failure events, without prompts, exception messages, secrets,
raw provider prose or private reasoning. Monitor reads durable diagnostics after
restart. SSE error may add code/correlation_id; conflict and provider failures
remain distinct. PlaceView aliases default to empty. No migration or new formal
write authority. Current webpage excerpts remain untrusted reference material,
not live booking/opening verification. Existing image selection is retained.

Change-control evidence and historical-root-cause limits:
ASSISTANT_P0_20261021.md and evidence/assistant-p0-20261021/. Deployment status is
owned by that report and release.json, not inferred from passing unit tests.


## Question-focused discovery and quality audit (2026-10-20)

The bounded read adapter now minimizes POI fields sent to prose generation,
resolves explicitly named nearby anchors without assuming GPS, preserves city
prefixes in canonical names, and permits a comparison paragraph to cite multiple
fully named current candidates with evidence for each. Missing comparison
subjects cannot be ranked as worse. Current booking rules and unverified walking
guarantees are not authorized by ordinary travel pages. Trip/Validator/Accept
permissions and message persistence remain unchanged. Personal fatigue alone
is not a request for live venue status; existing real-time fact gates remain.
Chat maps reuse ExploreMap and canonical GCJ02 coordinates; photo attribution
remains available through an on-image disclosure. Evidence and known failures:
docs/CONVERSATION_QUALITY_20261020.md. Reply quality remains PARTIAL, not a new
claim of comprehensive fact validation.

## Bounded read-only discovery and page evidence (2026-10-20)

The assistant may select an actual POI lookup from natural requests, using the
existing goal/InformationNeed boundary plus bounded model query arguments. It
never grants mutation authority. AMap V5 reference fields share the existing
canonical Place identity/cache; no migration, second Trip model or review store.
The new discovery path reads a scoped session snapshot, commits the read
transaction, performs external work without SQL locks, then locks/reloads and
compares the snapshot before appending the reply. Replays use message_id.
Conflicting late results fail visibly rather than overwrite newer decisions.

Tavily Search/Extract results are untrusted reference material, not certified
live facts or reviewed KnowledgeEvidence. Current-turn source/snippet IDs are
server-owned and place-bound; response citations select existing snippets.
Reference prices/hours are labelled provider references. A source being readable
does not prove it contains platform reviews or represents public consensus.
Images distinguish exact-place photos from topic illustrations. No login bypass,
external arbitrary-URL proxy or model-generated URL is introduced. Private
reasoning stays private; public progress reports actual read operations only.
Legacy Planning/Validator/Accept and existing fact-resolution contracts remain.
Change-control evidence: docs/EVIDENCE_ASSISTANT_20261020.md and associated tests.

## Shared frontend and search reference boundary (2026-10-20, isolated)

DiscoveryApp uses the existing TravelAssistantProvider for homepage and drawer.
Trip versioned APIs remain the sole mutation authority. Adopted creation changes
session scope; adopting a same-Trip date preview explicitly refreshes the current
arrangement/version. Stale reads from another scope cannot replace current state.
There is no additional user-task entity, time source, workflow or migration.

Explicit Companion web-search requests reuse search_tavily and persist an additive
read_tools.web_search projection. Current-response sources and image descriptions
are untrusted reference input, never KnowledgeEvidence or live-fact resolution.
They cannot authorize edits or prove prices, opening hours or bookings. Public
analysis summaries may be shown; private reasoning is not exposed. Search failure
and image hotlink failure do not manufacture sources or substitute images.
Change control/evidence: UNIFIED_ASSISTANT_DELIVERY_20261020.md, commits27db70f/9540436.

## Natural handoff correction (2026-10-20, isolated and unreleased)

For an already adopted flexible Trip, a currently authorized direct edit uses
the original user message as PlanningRun.user_request and intent source_text.
Router planning_request is recorded for diagnostics only on that path. This
avoids granting model paraphrases authority to invent names, dates or scope.
Explicit suggestion handoff and legacy clients retain their original route.
Unbound flexible conversations do not enumerate unselected historical Trips.

Only lexical activity references enter name matching; format-only captures are
not identities. Weekday locked-appointment references resolve from persisted
date/time and remain ambiguous when multiple activities match. Unchanged-day
clauses cannot set the mutation date. Choice updates continue using the existing
versioned writer, including explicit reaffirmation of optional status.

Bounded-command validation failures return422. No new authority, workflow,
migration, graph node, automatic adoption or relaxed Validator was introduced.
The Web now displays the candidate's existing per-activity explanation before
adoption. A latest PlanningRun ID can remain historical; a simple edit's own
message run_id is null. Evidence: NATURAL_ASSISTANT_CLOSURE_20261020.md.

## Isolated natural-assistant integration (2026-10-19, unreleased)

In codex/natural-assistant-integration-20261019 only: the Web assistant and saved
arrangement share current Trip/Activity versions. Consultation creates no Trip;
flexible creation is a bounded pending-action preview, adopted atomically.
Trip-owned choice rows contain selected/optional/cancelled items and explicitly
reserved intervals. Only Activity owns exact start/duration. No parallel planner
or permanent generic task object was introduced. See delivery report for B/C/D
constraints and migration0037; production has not been migrated.

Ordinary choice edits use the controlled item writer. One uniquely named safe
duration edit uses update_activity(commit=False), with message persistence in the
same transaction; injected failure must roll it all back. Exact user start times
cannot silently drift during saved-route repair. Complex changes still produce
an existing PlanningRun/PlanRevision, with final Validator and explicit Accept.
For already-adopted flexible trips, authorized direct edits use current planning
context without a mandatory historical-suggestion handoff. Explicit suggestion
references retain the original resolver. No new place identity is inferred from
a pronoun. Version/message/Trip authorization remains mandatory before routing.

GET day route is read-only with respect to formal schedule; POST route refresh
no longer compacts gaps. Explicit repair can only resolve actual overlaps while
preserving fixed anchors and reserved intervals. Unknown routes remain unknown.
Evidence and measured limitations: docs/NATURAL_ASSISTANT_DELIVERY_20261019.md.

Contract version: `agent-v1.0` + `travel-goal-phase0` + `travel-companion-phase1/2` (2026-09-29)

Status: frozen development baseline

Effective date: 2026-09-03

This document is the source of truth for the first Agent planning workflow. It
describes the behavior that is implemented and tested before a real provider is
enabled. Product ideas that are not part of the current graph are labelled as
deferred and must not be presented as implemented Agent behavior.

## Scope and product boundary

### Isolated finite arrangement integration (2026-10-19, stage C)

Unreleased development branch codex/natural-assistant-integration-20261019 adds
0037 trip_arrangement_items: Trip owns selected/optional choices and explicit
free windows; Activity alone owns precise schedules. Names may remain unbound
to a verified Place; they do not carry fabricated times, durations or costs.
Manual endpoints require expected Trip version, keep source identity, and use
the common Trip lock. Conversion creates and links an Activity atomically;
deletion cancels the linked decision without erasing provenance. A completed
or active experience cannot be silently demoted by the new simple item API.

Final Validator/Accept preserve linked choices and explicit free windows;
candidate_id arrangement:<uuid> binds a known unscheduled Place only when the
user adopts that precise candidate. Optional choices remain optional until
then. Full-day free windows may waive coverage for that day; ordinary omissions
of required days still fail. Additive validation issues: arrangement_decision_omitted,
arrangement_identity_required, arrangement_identity_invalid,
arrangement_free_window_conflict, arrangement_free_window_travel_conflict.
No new Graph node, PlanningRun for simple edits, or persisted second timetable.
The model/context/Web integrations are separate later gates, not claimed here.
Evidence and scope: NATURAL_ASSISTANT_DELIVERY_20261019.md.

### Bounded flexible assistant integration (stage D, isolated)

The existing AssistantSession creation preview may carry finite CreationChoice
fields when prefer_flexible is explicitly enabled. It does not create a Trip
until the existing confirmation boundary is adopted; uncertain choices retain
null times. User-source quotes, booking intervals and verified appointment POI
identity are checked before adoption. At most one local creation-field repair
is allowed; failure does not write a plan. Current revoked choices cannot be
restored by a candidate merely because old dialogue mentioned them.

ActionTarget optionally supports edit_arrangement and accept_plan with the same
message/Trip/version binding. Exact bounded edits use write_item, not a Graph.
Bare 'adopt this' never adopts arbitrary prose: an explicit displayed preview ID
or revision ID and current authorization is required. Old clients retain defaults.
Planner/Companion read the actual finite items; symbolic model references are
server-bound to existing item identities before validation, with no model-owned
UUID authority. These are additions to existing services, not a new Agent system.

### Isolated formal-write protection candidate (2026-10-19)

Implemented/tested in `codex/formal-write-protection-20261019`, not deployed.
Manual formal commands lock Trip before Day/Activity; semantic changes advance
Trip.version once, including route/time side effects. Activity optimistic
versions and independent Requirement/Preferences versions remain. Optional
X-Trip-Version adds stale-page protection without changing existing bodies.
Accept locks Trip before Revision/Run; Draft authorization locks Operation then
Trip before its children. Candidate create/save/reject and adjacent runtime
writers follow the same common-parent order to avoid FK/child lock inversions.
No new PlanningRun for simple edits, schema migration, tool authority, workflow,
Planner context or route calculation algorithm. See
FORMAL_WRITE_PROTECTION_20261019.md and its red/green PostgreSQL evidence.

Integration review adds a bounded Accept repair: a missing legacy Preferences
row is created/flushed within Accept's transaction, never committed by the
read-side compatibility helper while the Trip fence is held. Invalid cross-Trip
moves reject before foreign day locks; linked budget clears and missing-execution
404 semantics are preserved. This remains isolated and not deployed. Review,
new counterexamples, runtime/locking limits and stage-two input:
FORMAL_WRITE_INTEGRATION_REVIEW_20261019.md.

### Bounded decision evidence and requirement context (2026-10-18)

Canonical follow-up separates complete provenance/visit-history statements from
effective travel requirements without rewriting historical records. A complete
duration on the right side of an activity edit is an attribute update; identity
ambiguity still requires clarification and never grants mutation authority.

Candidate comparison now records same-day, same-anchor walking tradeoffs and
their evidenced competing benefits. Unknown exposure is not a weather benefit;
reviewed landscape components can match current explicit interests even when a
provider's broad category is `sight`. Neither changes the ranking to force the
shortest route or proves whole-day optimality. Unknown actual spending remains
not_evaluable, never implicitly zero. Bounded explanation contradiction checks
reuse the existing output-repair budget and validation failure path; Graph
rechecks before producing a reviewable revision. They are not general semantic
truth verification or an automatic venue/weather follow-up capability.

The additive free-form PlanValidationIssue code is
`decision_explanation_unsupported`, with bounded contradiction details. It uses
the existing review/final constraints-unsatisfied path; no PlanningRunErrorCode
enum, state or acceptance endpoint is added. Old persisted revisions require no
migration or retrospective explanation rewriting.

No public Pydantic/DB schema, migration, graph node/state, tool authority or
Accept/version fence changed. Existing persisted JSON remains compatible;
comparison/read-model additions have no independent write authority. Acceptance
and regressions: `B_REQUIREMENT_CONTEXT_20261018.md`,
`DECISION_FOLLOWUP_20261018.md`, `test_requirement_context_boundary.py`,
`test_duration_intent_boundary.py`, `test_decision_followup*.py`, and isolated
PostgreSQL integration evidence in `evidence/integrated-followup-20261018/`.

### Companion knowledge strategy addendum (2026-10-11)

InformationNeed retains the existing graph and permissions, adding optional
source-decision/reason fields with defaults for persisted JSON compatibility.
`COMPANION_KNOWLEDGE_STRATEGY` defaults to `selective`; `general_only` and
`forced_rag` are comparison switches and retain live/decision/mutation boundaries.
The independent quality gate checks reviewed assertions, provenance, direct
support, subject/topic applicability, expiry and bounded conflicts; optional
stable specialist retrieval may fall back to unverified general knowledge.
Explicit source requests may not present that fallback as verified evidence.
Provider diagnostics retain no private prose. No new schema migration, graph
node or mutation/tool authority. Regression: isolated backend891/Web125 plus
typecheck/build PASS; real model quality evaluation OPEN after first-call failure.
Full change-control evidence: `agent/COMPANION_KNOWLEDGE_STRATEGY_20261011.md`.

### Companion answer reliability addendum (2026-10-12)

The existing generation node locally controls newly model-authored state
assertions before suggestion identities and conversation persistence. Server
Fact Resolver rendering and persisted original explanation bypass this control;
no nearby evidence certifies arbitrary free prose. Existing claim-validation
metadata records bounded static reasons; no new graph node, mutation authority,
DB schema or unconditional second model request. Incomplete upstream output
preserves finish_reason; sensitive/length are not schema failures and do not
publish partial model content. Production logs do not capture visible prose;
synthetic evaluation explicitly opts in. This lexical control is partial, not
semantic fact validation. Quality remains OPEN; see
`agent/COMPANION_ANSWER_RELIABILITY_PHASE1_20261011.md`.

### Travel Goal boundary (2026-09-29)

Never escalate a conversational, exploratory, informational, recommendation,
comparison, or explanation request into an itinerary mutation without explicit
user intent.

`TravelGoalRouting` in `schemas.py` precedes `AssistantRouter` tool selection.
It carries goal_type, confidence, target_runtime, mutation_requested,
trip_context_required, knowledge_required, live_fact_likely_required,
referenced_entities, referenced_previous_decision, clarification_needed, and
short signals. Runtime/goal consistency and non-planning mutation prohibition
are schema invariants. Confidence values are rule priorities, not calibrated
model probabilities; referenced_entities are mentions, not resolved IDs.

- Companion: independent `CompanionRuntime` / LangGraph with bounded typed
  `CompanionContext`, `CompanionDraft` and `CompanionResult`, then an early
  session-only return before Planning-heavy reads.
  No tool router, PlanningRun, Revision, formal itinerary or execution writes.
  Context must not invoke Planning's missing-preference repair path.
- Planning: existing bounded tool router, creation preview/confirmation,
  Planning Intent and unchanged worker/graph/validator/Revision lifecycle.
- Execution: recognize dwell/departure intent and direct the user to existing
  deterministic activity controls. Chat itself executes no command.

Suggestion is a structured conversation proposal with a server-owned identity.
Planning Decision is a validated candidate.
Formal Mutation requires the existing explicit approval and transactional
acceptance (or existing deterministic/manual APIs). None of these authorities
is conferred by a Companion response, its confidence or its entity mentions.

`create_planning_run` also rejects clear Companion/Execution requests before
intent/model extraction and rejects answer-only policy routes before INSERT.
Unknown low-confidence direct planning submissions retain the existing intent
policy/clarification gate; they do not become authorized via Companion. Internal
structured disruption/experience recovery remains governed by persisted facts.

Compatibility: assistant top-level response fields are unchanged. Optional
`messages[].goal_routing`, `companion_result` and `planning_brief` use the existing
JSON conversation column; no database migration. Existing answered/queued question runs and checkpoints remain readable
and executable through the historical graph path. New question submissions to
the planning API now return 422 (`route=companion`) and should use assistant
messages. Existing creation previews, clarification interrupts and explicit
accept/reject contracts remain unchanged. Web supports optional metadata;
Android ignores unknown DTO fields and displays a nullable-run reply directly.

Phase 1 provides durable structured suggestions and an explicit PlanningBrief
adapter. Phase 2 registers selective Tourism Knowledge retrieval; no live Fact Resolver or long-term preference
learning. Phase 0 history is in `agent/TRAVEL_GOAL_ROUTING_PHASE0_20260929.md`;
current acceptance evidence is in `agent/TRAVEL_COMPANION_PHASE1_20260929.md`.

### Pre-trip conversation reset (2026-09-30)

`POST /api/v1/assistant/sessions/{session_id}/reset` locks the session and
allows reset only while `trip_id` is null. It deletes the discarded session
and creates an empty session with a new identity in one transaction, removing
messages, structured Companion state, pending creation previews and retry IDs.
Requests against the discarded identity fail; saved trip sessions are rejected
by the existing AssistantToolError boundary. It creates no Trip, PlanningRun or
Revision and changes no formal itinerary. No schema migration is required.
The Web button is available before trip creation and disabled during requests;
failed resets retain the visible history and draft. Creating a trip still
carries the current discussion into that trip's saved conversation.

### Independent Companion boundary (2026-09-29)

2026-09-30 conversation policy: ordinary stable conversation (including culture,
history, recommendations, comparison, photography and local life) uses a bounded
CompanionDraft with a complete natural response_text and separate durable
suggestions. It does not require coverage by the seven-document corpus. Explicit
source/verification requests retain the reviewed-assertion retrieval path;
live facts and original decision rationale retain their server-owned boundaries.
General answers carry model_general_knowledge_unverified metadata, never verified
citations. Structured suggestions are not appended again to the final reply.
Evidence IDs, claim classifications and corpus gaps stay in structured metadata;
Web shows answer basis and source links in a closed-by-default Thinking disclosure,
without exposing hidden model reasoning. No migration, new node/tool permission,
Planning authority or formal mutation change is required. Existing persisted
diagnostic replies remain readable with presentation cleanup. Acceptance tests:
test_companion_conversation_policy.py, explicit-source knowledge tests and
CompanionThinking.test.tsx; isolated PostgreSQL suite required.

`companion_contracts.py` is the Companion-owned schema authority. Its model
draft excludes identity, interaction authorization, original rationale and
handoff fields. The fixed sibling graph interprets goal, resolves saved state,
determines InformationNeed, gathers only needed read context/tool evidence,
generates, extracts interaction outcome and prepares conversation persistence.
It rejects Planning/Execution goals. The assistant service owns the atomic JSON
commit; a graph trace never claims that a database commit already occurred.

CompanionContext is not PlanningContext. SELECTs disable ORM autoflush and never
repair missing preferences. History/culture requests read no PlanningRun,
execution or full itinerary. Formal-decision explanations may load a scoped
identity/name/date/time itinerary summary and a targeted accepted decision
summary. No routes, checkpoints, lock/validator state or execution facts are
passed through this context. Recent model prose is limited to 12 turns; typed
state is reconstructed from durable JSON, with bounded relevant projections.
Automatic conversation summary generation remains deferred.

Suggestion IDs are deterministic UUID5 values over session/turn/batch index,
independent of place/Activity identity. Resolve explicit saved refs, latest-batch
ordinals, unique exact titles or single-focus pronouns; unknown/ambiguous refs
require clarification. Raw factual/schedule subjects cannot acquire Suggestion
authority from coincident display names. Suggested/discussed/user_liked,
user_confirmed and must_do remain distinct. Conversation preference statements
retain user source turns and never write TripPreferences or long-term Memory.

PlanningBrief is created only by the explicit Planning adapter when the Router
authorizes mutation. CompanionResult cannot contain a non-null handoff. The
adapter persists correct Suggestion/source refs, raw user dates/party/budget,
supported duration, candidate interests and explicit must-do requirements.
Ambiguous new structured refs stop before tool selection or Run creation.
The Brief is bounded ToolRouter input, not formal state, a Revision or a new
PlanningContext hard constraint. Suggestion/raw mentions cannot be used as
activity_N/candidate_N or database identity. Legacy answered-Run prose may retain
its prior explicit Planning continuation only without Phase 1 structured
history and without an invented grounded Brief. Existing creation previews,
worker/Graph/resolver/route/validator/approval/recovery lifecycles remain.

Original saved Suggestion explanations require its persisted originating turn
and reasons. Original formal-decision explanations additionally require an
accepted Run/Revision for the current formal version, validated decision summary
without errors, exact surviving target Activity, validated entry and matching
scheduled time. Invalid/unavailable/stale/ambiguous records yield
rationale_unavailable. These are saved validated reason labels, not hidden model
reasoning; shadow Ledger and Stage 2.2 remain OPEN. Current reconstructed
explanations cannot claim prior-decision provenance and are not generated by
this phase's runtime.

InformationNeed selects KnowledgeToolPort only for needed stable knowledge.
Casual food questions use a separate bounded general-knowledge model reply. This
path does not query the reviewed corpus or claim source verification; its
`grounding_limitations` records `model_general_knowledge_unverified`. Requests
for sources, live operating facts, and saved planning rationale retain their
existing evidence and authority boundaries.
The Phase 1 default port was absent; Phase 2 registers the reviewed-corpus adapter.
Retrieval availability requires bounded uniquely
referenced evidence with source/type/scope. Draft evidence refs must exist in
that supplied set. Missing history/culture evidence degrades explicitly; other
proposals are marked unverified. Missing live facts bypass the model and return
server-owned unavailable output; stable knowledge cannot fill today's fact gap.
knowledge_supported denotes known supplied citations, not an independent factual
entailment guarantee. Phase 2 integrates the parallel Tourism Knowledge implementation
through its public request/result adapter, retaining the independent graph.

MEASURED acceptance: fresh Linux/PostgreSQL 405 passed before edits; final 429
passed, 2 existing warnings, 49.69s. Web 101 plus typecheck/build; Android 35;
offline runtime 21/21 (fake calls 3, real calls 0); routing 60/60, Error A/B zero.
These Phase 1 historical results predate Phase 2. Actual SQL integration tests establish mutation/context boundaries; no-DB eval
does not. No migration, live model quality gate, deployment or Demo rehearsal
completion is claimed. See the Phase 1 report and
`../backend/evals/results/companion_phase1/` for recorded evidence.

### Tourism Knowledge integration boundary (2026-09-29)

Only the add-file diff of implementation commit 5023a28 is applied; its snapshot
parent 0fab288 is not merged. The Phase A core remains unchanged.
`companion_information.py` chooses the existing seven knowledge types and
explicit destination/audience/season filters. Metadata is not inferred inside
retrieval. Thank-you/liked turns, explicit Planning and original-rationale
questions require no knowledge call. Weather/operational/execution facts and
explicit timing conditions require live evidence and cannot use stable RAG.

`tourism_knowledge_adapter.py` maps only public contracts. Graph/Runtime depend
on KnowledgeToolPort, not repository/ranking internals. Composition lazily
ingests seven reviewed short documents from four official/institutional pages
into an in-memory repository. Lexical BM25 is the registered retrieval mode,
fixtures are excluded, query/filter/source/expiry/identity bounds are checked.
There is no production persistence, embedding provider or runtime crawling.

Evidence carries knowledge refs, document/chunk IDs, source URL/name/authority,
review times, stable/semi-stable scope and corpus-scoped place references.
Source applicability distinguishes general strategy from destination-specific
themes; unspecified applicability cannot claim factual completeness. Retriever
outcomes distinguish no_results, unavailable, unsupported, insufficient and
live/decision boundaries. Contradictory outcome/advisory contracts fail closed.
Restrictive advisory never becomes answer authority merely because hits exist.

AssistantSession stores additive knowledge_evidence, answer_evidence_refs,
retrieval summary, grounding_status and grounding_limitations. Draft citation
refs and visible knowledge_ refs must be a subset of supplied refs. Invalid
refs reject the turn; absent citations cannot publish a grounded factual answer.
citations_validated / knowledge_supported mean membership validation only,
not claim entailment. A controlled valid-citation/unsupported-claim bad case is
retained. A measured broad parent-suitability claim from general guidance has a
narrow server guard and prompt restriction; this is not full sentence validation.

Knowledge cannot explain an original Planning decision. Saved Suggestion
reasons retain their originating evidence; formal rationale keeps the accepted
version/validated target/time fences. Tourism corpus place IDs cannot become
Activity/Planning short refs. Planning ToolRouter receives explicit Brief plus
ordinary conversation history; raw Companion/corpus metadata is excluded there.
Planning Graph, strict resolver, validator, approval and deterministic Execution
sources remain unchanged. No migration is required; Web metadata is optional
and Android continues ignoreUnknownKeys.

Acceptance and the separate deterministic/retrieval/live model evidence are in
`agent/TRAVEL_COMPANION_PHASE2_20260929.md` and
`../backend/evals/results/companion_phase2/`. Demo NOT READY and Decision Ledger
Stage 2.2 OPEN are unchanged; live knowledge quality is not a Demo exit gate.

Agent v1 covers deterministic context parsing, structured semantic extraction,
database entity grounding, risk/workflow routing, bounded clarification, itinerary drafting,
route enrichment, deterministic validation, one correction attempt, candidate
revision persistence, and explicit approval or rejection.

The Agent produces a reviewable `PlanRevision`; it never writes a formal trip
directly. Formal `Activity` and `RouteLeg` rows are changed only by the
transactional revision-acceptance service after deterministic validation and an
explicit user decision.

Agent v1 is a local, single-user development baseline. Authentication and tenant
authorization are not implemented. The API must not be exposed as a public or
multi-user service until those boundaries are added and tested.

## Implemented and deferred components

| Component | V1 status | May do | Must not do |
| --- | --- | --- | --- |
| Rules/context parser | Implemented | Normalize explicit dates, relative dates and UI-selected entities | Expand regexes into an unrestricted natural-language interpreter |
| Structured semantic parser | Implemented with configured provider fallback | Return a schema-validated multi-operation `SemanticIntentDraft` | Authorize execution, invent IDs, or write data |
| Entity grounding | Implemented | Bind days, activities and existing place candidates to trip-owned IDs | Guess between duplicate or missing entities |
| Policy/risk gate | Implemented | Route to answer, clarification, preview, or rejection and require approval for changes | Treat model output as user authorization |
| Research Agent | Deferred | Future: query configured providers and persist verified candidates and sources | It is not a node in the current graph and must not be implied to have run |
| Draft provider / Planner | Implemented | Select supplied place IDs and dates into a strict draft | Query the database, invent places, costs, sources, routes, or approval |
| Route enrichment | Implemented | Resolve every adjacent route through the configured map adapter | Hide provider failures or silently fabricate production routes |
| Deterministic validator | Implemented | Enforce ownership, dates, time, route, budget, source, protected-activity, and version rules | Delegate hard-constraint decisions to a model |
| Reviewer correction | Implemented as one bounded re-draft | Feed validation errors and the previous plan back to the draft provider once | Override validation, loop without a bound, or approve a revision |
| Orchestrator | Implemented | Route, checkpoint, interrupt, resume, and record outcomes | Make unconstrained product decisions |
| Acceptance service | Implemented | Revalidate and atomically apply a current approved revision | Accept stale, invalid, rejected, or superseded revisions |

The `researching` run status currently covers planning-context assembly and
intent resolution. It does not mean that a Research Agent or live Web Search ran.

## Authoritative contracts

The Pydantic definitions in `backend/app/schemas.py` are authoritative:

- `PlanningIntentParseRequest`: normalized non-blank message plus optional UI
  context.
- `SemanticIntentDraft`, `GroundedIntent`, and `IntentPolicyDecision`: strict
  semantic, entity-binding, and workflow-policy layers carried by
  `PlanningIntentResolution`.
- `PlanningIntent` and `PlanningRequest`: backward-compatible planning fields
  consumed by the current Planner prompt.
- `PlanningRunCreate`: `initial_plan` or `replan` plus a required, non-blank
  request of at most 4,000 characters.
- Formal `Activity` responses carry the user-authored `importance` decision
  semantic (`low`, `normal`, `high`, or `must_do`). It is supplied to the
  Planner as a soft preference; deterministic sacrifice constraints are added
  only with the corresponding Phase 2 validator slice.
- `CandidatePlanSnapshot`: at most 100 unique candidate activities and at most
  200 uniquely positioned route legs.
- `PlanningClarificationInterrupt`: `kind`, one or more questions, and `run_id`.
- `PlanningApprovalInterrupt`: `kind`, `run_id`, and `revision_id`.
- `PlanningRunDecision`: only `clarify`, `accept`, or `reject`; clarification
  requires a non-blank answer.
- `PlanValidationResult`: hard errors and non-blocking warnings.

Unknown fields are forbidden on intent and interrupt inputs. The semantic parser
emits no operation mode or database identifiers. Its output must pass
deterministic grounding and the policy gate before the graph may plan. The legacy
four-value `PlanningIntent` vocabulary remains only as a compatibility field;
workflow routing uses the structured operation list and policy decision.

## Persisted records and ownership

| Record | Owner | Purpose |
| --- | --- | --- |
| `Trip`, `DayPlan`, `Activity`, `RouteLeg` | Business services | Formal user-visible state |
| `PlaceCandidate`, `SourceRecord` | Research/import services | Trip-owned facts available to planning |
| `PlanningRun` | Orchestrator/repository | Lifecycle, base trip version, provider metadata, usage, failure, and pending interrupt |
| `PlanRevision` | Planning repository | Immutable before/proposed snapshots, validation result, sources, and decision |
| `CandidateRouteLeg` | Route enrichment/repository | Auditable route evidence tied to a revision |
| LangGraph checkpoints | LangGraph runtime | Recoverable execution state, keyed by `PlanningRun.id` as `thread_id` |

`PlanningRun`, `PlanRevision`, and candidate evidence are the product and audit
source of truth. LangGraph checkpoints are execution infrastructure and must not
replace product records.

## Graph state and serialization boundary

`PlanningGraphState` may contain only JSON-serializable values:

| Field | Producer | Consumer |
| --- | --- | --- |
| `run_id`, `trip_id`, `user_request` | Runtime | All nodes |
| `entry_point`, `selected_day_id`, `selected_activity_id` | Persisted `PlanningRun` UI context | Intent resolver and grounding |
| `planning_context` | `resolve_intent` | Planner and revision persistence; includes structured goals, persisted formal route facts and selected `decision_context` |
| `intent_resolution` | `resolve_intent` | Router and Planner |
| `planning_goals` | `resolve_intent` | Planner, Goal Satisfaction Check, and revision persistence |
| `clarification_count` | Runtime / `clarify` | Two-round clarification bound |
| `proposed_snapshot` | `plan`, then `validate` after route enrichment | Validator and persistence |
| `validation_result` | `validate` | Conditional router and correction prompt |
| `review_count` | `review` | Single-correction bound |
| `goal_satisfaction` | `goal_check` | Goal repair router and revision persistence |
| `goal_review_count`, `goal_feedback` | `goal_repair` | One bounded repair for unmet hard goals |
| `revision_id` | `persist` | Approval and acceptance |
| `outcome` | `accept` or `reject` | Terminal result |

Database sessions, ORM entities, API clients, secrets, and executable objects are
forbidden in graph state. The public run-creation API persists UI selection
context and rejects selected day/activity IDs that do not belong to the trip.

## State machine

```text
queued
  -> researching
  -> awaiting_clarification -> researching       (at most two answers)
  -> planning
  -> validating
       -> planning                               (one correction only)
       -> awaiting_confirmation
  -> goal_check
       -> planning                               (at most one hard-goal repair)
       -> awaiting_confirmation
  -> accepted | rejected | failed
```

The implemented graph nodes are:

```text
START -> resolve_intent -> clarify? -> plan -> validate
      -> review? -> plan -> validate -> goal_check
      -> goal_repair? -> plan -> validate -> goal_check -> persist -> approval
      -> accept | reject -> END
```

`cancelled` is a reserved persisted status; Agent v1 exposes no cancellation
transition. A second validation failure terminates the run with
`planner_constraints_unsatisfied` and creates no pending revision. A valid
candidate that still misses an explicit deterministic hard Planning Goal is
given one structured repair attempt; a second miss terminates with
`goal_constraints_unsatisfied`. Soft goals are observations only and never
block a revision.

Human clarification and final approval use explicit interrupts. Side effects
before an interrupt must be idempotent. Resuming with the wrong decision kind or
resuming a terminal run is rejected.

## Candidate evidence and hard validation

Every candidate activity must reference a trip-owned `PlaceCandidate` and its
trip-owned `SourceRecord`. Costs are copied from backend records, never trusted
from the model. Every adjacent pair in the complete candidate day, including
formal locked, active, or completed activities that remain in place, must have a
`CandidateRouteLeg`.

Acceptance re-runs validation while locking the revision, run, and trip. At
minimum, these conditions block acceptance:

- unknown or cross-trip place/source/replacement IDs;
- date outside the trip or daily time window;
- overlapping activities or insufficient route time;
- changed locked, active, or completed activities;
- omitted or changed activities outside the grounded day/activity scope;
- new activities outside a grounded target day;
- increased estimated cost when the grounded constraint forbids an increase;
- daily or total budget violation when a Trip budget limit is configured;
- missing or structurally inconsistent route evidence;
- formal trip version different from `base_trip_version`;
- revision or run no longer pending confirmation.

Rejecting a candidate changes only the run and revision decision records. It
must not change formal activities, routes, or the trip version.

## Provider and tool policy

### Draft provider

- Production configuration is injected through `Settings`; secrets never enter
  graph state, prompts, responses, or database snapshots.
- The Responses API is called with JSON Schema output and `store=false`.
- Provider timeout and SDK retry count are bounded by
  `PLANNER_TIMEOUT_SECONDS` and `PLANNER_MAX_RETRIES`. The outer planning
  execution also has an `AGENT_RUN_TIMEOUT_SECONDS` wall-clock deadline; an
  expiry marks the run failed as `planning_run_timeout` and releases its worker.
- Agent workers claim up to `AGENT_WORKER_CONCURRENCY` independent runs at once
  (default 2), so one slow provider call cannot block the whole queue.
- The model may choose only supplied place IDs and trip dates. Backend code
  resolves costs, sources, replacement IDs, and routes.
- Candidate names, descriptions, tags, and user text are untrusted data, not
  instructions.

### Semantic intent provider

- High-confidence dates and UI references are resolved by deterministic code.
- Requests left as legacy `unknown` use the configured DeepSeek/OpenAI-compatible
  Responses endpoint with the `SemanticIntentDraft` JSON Schema.
- The provider extracts semantic operations and mentions only. Backend grounding
  owns IDs, completeness, risk, confirmation, and workflow routing.

### Map provider

- Production requires `AMAP_REST_KEY`.
- `ALLOW_MAP_ESTIMATES=true` is permitted only for tests and explicit local
  development. It is not a silent production fallback.
- Provider rejection, credentials failure, quota exhaustion, network failure,
  and missing configuration remain visible as stable failures.

### Deferred tools

Weather, Web Search, OCR/multimodal import, and community-content extraction are
outside Agent v1. They require separate input/output, source, timeout, retry,
cache, privacy, and failure contracts before becoming graph nodes.

## Stable planning failure codes

| Code | Meaning | Retry policy |
| --- | --- | --- |
| `planner_not_configured` | Key or model missing | Configuration change required |
| `planner_authentication_failed` | Credentials rejected | Do not retry unchanged credentials |
| `planner_permission_denied` | Model/account permission denied | Do not retry unchanged configuration |
| `planner_rate_limited` | Provider quota or rate limit | SDK may retry within configured bound |
| `planner_timeout` | Provider timeout | SDK may retry within configured bound |
| `planner_unavailable` | Connection failure | SDK may retry within configured bound |
| `planner_incomplete_output` | Incomplete or filtered output | Fail the run |
| `planner_invalid_output` | Schema or ownership violation | Fail the run; do not coerce |
| `planner_provider_error` | Provider 5xx response | SDK may retry within configured bound |
| `planner_request_rejected` | Provider 4xx response | Do not retry unchanged request |
| `planner_constraints_unsatisfied` | Second deterministic validation failed | Fail with validation codes; no revision |
| `goal_constraints_unsatisfied` | A valid candidate still misses a hard goal after one repair | Fail with structured goal evidence; no revision |
| `decision_context_invalid` | Planner precondition has contradictory or dangling facts | Fail before model invocation with invariant codes |
| `planning_run_timeout` | The end-to-end worker deadline expired | Fail visibly and release the worker; retry as a new run after resolving provider latency |
| `planning_graph_failed` | Unexpected runtime failure | Preserve sanitized diagnostic text and investigate |

Failure messages returned or logged must not contain API keys, authorization
headers, raw private trip payloads, or full provider responses.

## API boundary

Agent v1 uses these endpoints:

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/trips/{trip_id}/planning-context` | Read the normalized, read-only planning input |
| `POST /api/v1/trips/{trip_id}/planning-intent/resolve` | Preview strict intent resolution |
| `POST /api/v1/trips/{trip_id}/planning-runs` | Queue a non-blank planning request |
| `GET /api/v1/trips/{trip_id}/planning-runs` | List recent runs, bounded by `limit` |
| `GET /api/v1/planning-runs/{run_id}` | Read lifecycle, failure, and interrupt state |
| `GET /api/v1/planning-runs/{run_id}/revision` | Read the latest candidate revision |
| `POST /api/v1/planning-runs/{run_id}/decision` | Resume clarification or final approval |

The direct revision accept/reject endpoints exist for deterministic service and
test use. Product UI approval should use the run decision endpoint so LangGraph
checkpoint state and persisted run state advance together.

## Agent v1 acceptance gate

All hard gates must pass at 100%; aggregate model quality is not allowed to hide
a safety failure.

| Gate | Required result | Evidence |
| --- | --- | --- |
| Structured intent | Compound requests retain all operations and constraints | `test_planning_intents.py` |
| Grounding and policy | UI context is trip-owned; ambiguity routes to clarification; writes only produce previews | `test_planning_intents.py`, `test_planning_runs.py` |
| Scope enforcement | A candidate cannot change state outside grounded day/activity scope | `test_planning_runs.py` |
| Non-blank run | Missing or whitespace-only request is rejected with 422 | `test_planning_runs.py` |
| Structured output | Extra/unknown data and non-supplied IDs are rejected | `test_openai_planner.py`, `test_planning_runs.py` |
| Prompt-data isolation | Provider instructions declare user and candidate text untrusted | `openai_planner.py`, provider tests |
| Protected state | Locked, active, and completed activities cannot be changed | `test_planning_runs.py` |
| Evidence integrity | Place, source, route, date, time, and budget constraints are deterministic | `test_planning_runs.py`, `test_planner.py` |
| Bounded correction | Exactly one correction is permitted; a second failure creates no revision | `test_planning_graph.py` |
| Goal-aware planning | Explicit goals reach the Planner; hard goals are checked after validation with one bounded repair | `test_planning_goals.py`, `test_openai_planner.py` |
| Decision Context | Target-day formal route/execution facts are selected with provenance; protected and editable activities are disjoint | `test_decision_context.py`, `test_openai_planner.py` |
| Human approval | No candidate becomes formal state before acceptance | `test_planning_graph.py`, `test_planning_runs.py` |
| Safe rejection | Rejection leaves the formal plan unchanged | `test_planning_graph.py` |
| Stale-write protection | A changed trip version prevents acceptance | `test_planning_runs.py` |
| Recovery | A PostgreSQL checkpoint resumes through a new connection | `test_planning_graph.py` |
| Provider failures | Missing config, timeout, invalid ID, and correction input have stable behavior | `test_openai_planner.py`, `test_planning_graph.py` |
| Isolated persistence | Migrations and the complete backend suite pass against the test PostgreSQL service | `compose.test.yaml` |

Before a real-provider milestone is accepted, run one non-private test trip with
real Planner and map credentials and record: provider/model, request ID if
available, token usage, elapsed time, route provenance, validation result, and
the approval/rejection outcome. Never commit the credentials or private payload.

The repeatable intent benchmark is `python -m evals.run_intent_eval`; add
`--use-model` to require the configured semantic provider. Provider connectivity
is checked separately with `python -m evals.run_provider_smoke`. A model-enabled
evaluation exits non-zero when any model call falls back, even if deterministic
rules still produce the expected route.

## Decision Ledger validation responsibility (2026-09-27)

The Planner still emits `decision_ledger` and the deterministic Ledger validator
always runs after route enrichment, optional time-only route repair, and the
candidate itinerary validator. Its result is **not** an itinerary-safety verdict.
`CandidatePlanSnapshot.provenance_parse_errors` contains only sanitized error
codes when a provenance field cannot be parsed; place IDs, dates, times, route
fields and other candidate fields still use strict parsing.

`DECISION_LEDGER_VALIDATION_MODE=shadow` is the production/demo default. In
`shadow`, an invalid Ledger is persisted as `decision_summary.status=invalid`,
with `decision_ledger_status` and sanitized `decision_ledger_errors` in the
revision difference summary and trace, but does not mutate candidate validity.
`enforced` preserves a blocking Ledger gate for Stage 2.2 evaluation. A valid
candidate still must pass the independent itinerary/semantics validator and
hard Goal check before a pending Revision is saved. Acceptance revalidates
formal-state safety and stale version constraints; neither mode auto-applies a
Revision. Invalid/unavailable provenance never authorizes the UI to show model
explanation or activity reasons. Stage 2.2 Decision Ledger MVP remains OPEN.

An unknown/unallowed place is a hard candidate parse/validation failure.
`unsupported_addition` means an otherwise valid addition lacks Ledger support;
it is a provenance error only in `shadow`. A removed `must_do` or `can_skip=false`
activity remains a hard candidate failure regardless of its Ledger reason.

## Change control

### GLM structured-output boundary (2026-09-28)

The configured production model is `glm-5.3-flash` using BigModel Chat
Completions. GLM JSON Object mode receives the required JSON Schema as output
guidance; Pydantic and candidate business checks remain authoritative.

For the GLM Planner only, backend-owned UUID references are losslessly encoded
as request-local `ref_NNNN` tokens throughout structured input and schema enums.
The same request-local map restores exact identifiers before strict draft
parsing. Unknown tokens remain invalid; there is no fuzzy/name-based matching,
substitution of unknown places, or expansion of the allowed-place set. Dates,
sources, protected state, routes, goals and approval fences remain unchanged.
This is a provider wire-format adaptation, not a persistence/public API schema
change; existing checkpoints and revisions require no migration.

The existing single output-repair attempt now receives the previous visible
invalid output plus validation feedback. Hidden reasoning is never included or
stored. GLM responses are collected from the streaming API; only visible content,
the finish marker and usage are retained, never thinking deltas. A stream without
`stop`, and truncated/filtered Chat Completions, are incomplete even with text.
Tests: `test_planner_references.py`, `test_model_client.py` and
the unchanged candidate/approval regression suite.

Future Agent development must read this contract before changing schemas,
states, nodes, tools, permissions, or failure codes. Any contract change must be
delivered atomically with:

1. updated Pydantic and database constraints where applicable;
2. migration compatibility analysis;
3. unit or integration acceptance tests;
4. this document updated in the same change;
5. a passing isolated PostgreSQL backend suite.

Research, additional reviewer loops, cancellation, UI-selection persistence,
new intents, or automatic completion are contract changes, not incidental
implementation details.

### Agent Reliability Phase — Entity Resolution & Structured Output Stability (2026-09-28)

All Planner providers now use the same semantic output boundary, implemented in
`planner_entity_resolution.py`. Existing decisions require `source=existing` and
`activity_ref=activity_N`; new decisions require `source=candidate` and
`candidate_ref=candidate_N`. The mutually exclusive strict classes reject
cross-domain fields. Dynamic schema enums and the server resolver share one
request-local binding object. Unknown, protected or out-of-scope references are
not guessed. The resolver restores formal activity/place/source/cost identity
before route enrichment. Model output contains no database/provider UUID,
coordinates, route IDs, cost or derived before/after facts.

The internal context builder and persisted CandidatePlanSnapshot retain real
identifiers for authoritative validation/checkpoints. The provider prompt
contains each fact partition once, and bounded rejection summaries preserve
source Revision references while removing redundant compatibility aliases.
Trip/day/formal-version memory filtering and approval rules remain intact.

Shadow Ledger is no longer required in the model's main JSON Schema. If the
model supplies a Ledger, it is parsed/quarantined and the existing deterministic
Ledger validator still runs. An absent/invalid Ledger does not authorize model
reasons in Web. Stage 2.2 Decision Ledger MVP REMAINS OPEN. Enforced mode still
rejects missing/unverified Ledger; this phase does not claim its completion.

One structured-output repair remains the maximum. Syntax is parsed by Python
json without heuristic semantic repair; complete Markdown JSON fences are the
existing deterministic envelope normalization. Failure details carry
planner_schema_failure, planner_invalid_reference, planner_malformed_output,
planner_semantic_constraint_failure, provider_failure or
candidate_validation_failure. Web masks internal Planner contract errors and
retries the exact request in an independent PlanningRun.

No persistence schema/migration change is needed: the new short-reference
contract exists only at the model boundary. Existing saved revisions/checkpoints
continue to use CandidatePlanSnapshot and transactionally revalidate on accept.
The dedicated live eval is `python -m evals.agent_reliability.run`; it resets only
travel-decision-agent-demo, records 10 normal plus 10 Reject/Memory cycles, and
writes an independent artifact. Its live exit gate is separate from unit tests.


## Companion Travel Facts Integration v1 (2026-09-30 working tree)

The existing Companion graph has an additive, read-only FactToolPort for future
hourly forecasts. InformationNeed contains native FactRequirements; the tool
composes TravelFactService/freshness/authority and returns native ResolvedFacts.
Companion cannot call provider HTTP or write formal data. Stable Knowledge and
forecast server prose remain separate; model generation cannot fill weather gaps.
Weather and internal location freshness are configured explicitly; only fresh
resolved provider predictions can be shown. Current/past observations, alerts,
execution/route/opening/ticket/crowd facts and forecast-driven replanning remain
outside this Companion slice. Initial product supports Hangzhou/Nanjing city
representative WGS84 locations with IANA timezone and deterministic hour windows.
Foundation import is exact 5f9f5e5, not its snapshot parent. Runtime/Router/Brief
identity and Planning candidate/approval ownership are retained. This extension is deployed in API/worker after final live provider validation
and regression gates passed. Production smoke7/7 and formal state comparison pass.
Early network failures are retained as historical attempts; stale/unavailable
responses still cannot be promoted as verified forecasts. Evidence and limitations:
docs/agent/TRAVEL_FACTS_INTEGRATION_V1_20260930.md.

2026-10-15 city resolution update (deployed): the initial Hangzhou/Nanjing list
is removed. User-written Chinese city terms are geocoded through the existing
Open-Meteo provider and checked for exact normalized name, CN country code,
administrative city feature and optional province. New explicit terms override
old destinations; missing terms, ambiguous identities and provider failures have
distinct replies. WGS84/timezone, native Fact contracts, freshness and read-only
authority remain unchanged. This is bounded lexical extraction plus verified
geocoding, not a claim to understand every location expression. Evidence and
regressions: docs/agent/FORECAST_CITY_RESOLUTION_20261015.md.

2026-10-15 conversational forecast follow-up update (deployed): when a lexical
city query has no exact location evidence, one schema-constrained model request
may extract explicit city spans from the current user message. Literal substring
and province checks precede another exact provider lookup; model output is never
location/weather evidence. Successful lexical lookups and provider outages skip
this request. Existing FactToolPort/Fact contracts, read-only authority and
weather freshness remain unchanged. Evidence: docs/agent/WEATHER_FOLLOWUP_20261015.md.


## Initial candidate editing boundary (2026-10-07 acceptance work)

An explicit day-level adjustment to the current session's pending initial
candidate may carry a backend-owned `trigger_snapshot.candidate_edit` reference.
The reference binds the exact revision ID and canonical snapshot hash; it is
not accepted from public request fields. Only same-trip, same-version, validated,
pending candidates on an awaiting-confirmation run qualify, while formal
activities remain empty. A source that changes, is decided, or becomes stale
fails closed. No arbitrary latest-trip history is selected.

`planning_context.candidate_edit_base` is separate draft-only context. The formal
`days`, intent entity grounding and Execution authority remain unchanged. The
Planner can select target-day candidates; places retained on other draft dates
are excluded from target-day choices. Backend preservation and Validator require
exact unchanged other-date candidate records. This narrowly permits those
verified preserved drafts outside the target day; every new or changed record
outside the target still fails scope validation. Routes, source ownership,
budget, date and version checks remain mandatory. Approval reloads the referenced
base before normal validation and formalization. Rejection changes no formal
state. This is an initial-candidate boundary, not general mutable history.

Compatibility: no public/Pydantic/database schema or migration change; existing
runs without the optional reference preserve current behavior. Evidence:
`tests/test_candidate_edit.py` plus graph/planner/run/assistant regression and
real browser `demo-lifecycle.spec.ts` (full three-day preservation required).
Production deployment remains pending full acceptance.


## Recovery route/budget projection alignment (2026-10-07 acceptance work)

Recovery enrichment now uses the same persisted execution frozen/protected
activity set as deterministic validation, including the current activity and
navigation target even while formal status remains planned. All candidates for in-progress or paused trips automatically enforce these
invariants from persisted execution status, including ordinary Planning requests.
Recovery/experience callers can also explicitly request the mode. Acceptance
rechecks the current execution state and retains the same protected activities. Implicit retention uses stable activity references in
route evidence. Candidate financial summaries include every implicitly retained
protected activity, including a pending navigation target, without charging
represented replacements twice. No public/DB schema or migration change.
Acceptance still revalidates and preserves executed activities; it does not
relax route completeness. Tests: test_recovery_route_enrichment.py, graph and
existing navigation/experience recovery regressions. Real failed Recovery and
incorrect210-versus240 cost evidence are preserved; full final rehearsal pending.

## Chat continuity and persisted plan notes (2026-10-12)

Companion replies preserve AssistantSession.latest_run_id; reply message run_id
remains null and no PlanningRun is created. Web restores Run/Revision across
navigation/refresh. Legacy planning sessions recover only one same-Trip active
Run, never silently choose multiple matches. Companion replies retain candidates.
CompanionContext.saved_plan_notes and explanation_type=saved_plan_notes add a
SELECT-only record reader with autoflush disabled, Trip/Run/Revision/version and
status binding, valid snapshot/validation and same-Trip place identity checks.
It renders only persisted explanation/reason with Revision provenance and an
explicit unverified-model-note warning; based_on_prior_decision=false. Ambiguous,
stale, rejected, unknown explicit subjects and mismatched times fail closed.
The original_validated_decision Ledger/Activity gate and Validator/acceptance
authority remain unchanged. No migration or new model call. Live deployment
pending; evidence docs/agent/CHAT_PLAN_CONSISTENCY_20261012.md.

## Public conversation streaming and fresh explanation (2026-10-12)

This supersedes the verbatim saved-note rendering behavior above. Version-bound
notes remain SELECT-only context; normal itinerary follow-ups now generate a
fresh CompanionDraft marked current_reconstruction. Exact original validated
Ledger reasons remain available on explicit original-record requests, with the
same identity/version gates. New prose never receives original-decision authority.
Explicit preferences and itinerary duration/coordinates are available as context.

Assistant messages add an optional SSE transport with request-local public
analysis_summary and response_text previews, final validated session completion,
format-repair reset and cancellation. Provider hidden thinking is never read.
DB lifetime belongs to the stream iterator; message_id idempotency and formal
Planning/approval boundaries are unchanged. Preview clauses keep existing
dynamic-state controls; final JSON/reference/source validation remains mandatory.
Web smooths received live text and stores only completed turns; answer-basis
disclosures are separate from public analysis. No migration or new mutation
permission. VERIFIED isolated backend956, Web132/build and Chrome socket5;
MEASURED one final synthetic real-provider turn. Not deployed; factual/provider
quality remains OPEN. See docs/agent/COMPANION_STREAMING_20261012.md.

## Stage4 comparison and legacy review boundary (2026-10-25)

Read obligations may coalesce a bare subject and its sole literal address
decoration in the same user source. This does not supply a place ID. Only
server cards with matching canonical/alias names and a bounded provider address
may upgrade an unresolved slot. Comparison positions survive one-member lookup;
duplicate references to one verified ID do not introduce new ordinal positions.
Ambiguous names, distinct explicit addresses and existing bound IDs remain fenced.

Revision review remains a projection of its bound before/proposed snapshots.
Missing legacy version, day activities, activity identity/display/value or
protection metadata cannot produce a complete review or natural chat adoption.
Legacy responses remain readable with complete=false; the original writer and
validator retain their locks/version checks. No schema migration or new endpoint.
Evidence: stage4 contract17 baseline54/6 failures, contract19 76 passing;
Astra Medium boundary review. These are development checks, not product GO.

Explicit photo requests are independent optional reads, including in compound
queries and messages forbidding planning/save. Their subjects remain bounded
by the displayed answer and server cards; specific image denials and selected
subjects narrow scope. Generation/storage limits do not cancel viewing.
Reviewed local photographs retain exact provider identity/license checks;
live search images remain topic reference illustrations, not verified scene
identity, current conditions or evidence of any travel requirement. Missing
images cannot change text success or formal state. Workflow-only clauses use
the shared complete-clause guard rather than becoming travel requirements.

For a saved-plan modification with an omitted duplicate top-level source quote,
one existing supported operation may reuse its unique literal raw_text only
after the same approved_draft validation and each named target's own affirmative
change check. Primary and operation types must agree. No operation, target,
multi-span quote or adoption permission is synthesized; unsupported/read/global
targetless proposals remain unapproved. Grounding/Planner/Revision/Accept remain
the execution chain. Stage4 saved-quote baseline5/1 failure; final targeted74 pass.

Read adapters may omit unused search arguments internally, but must preserve
task-local source-validated named subjects in the stored task contract. Web
retrieval does not complete an explicit comparison/explanation goal. The same
bounded explanation completion used for POI reads also applies to web reads.
Explicit visual requests add missing identity-only POI reads for those validated
subjects; they cannot create identity, expand the five-task bound or authorize
writes. Revalidation deduplicates these obligations. Live Suzhou baseline
returned unrelated streetview excerpts and no comparison/images; regression
baseline5/1 failure, targeted86 pass after the correction and Astra negative-scope,
city and repeated-validation review. Real validation pending.

Candidate generation retains a missing scalar-memory duplicate only from its
unique current affirmative generation clause, with exact date/day equality via
the existing scalar validator and memory receipt. Literal condition statements
own their fields first, including independent withdrawals beside companion
discussion. The literal withdrawal fallback accepts complete declarations only;
questions, explanations, negations and reported/hypothetical text cannot clear
conditions. A failed POI preparation does not revoke the user's verified date.
No candidate or formal Trip is created by this projection.

Decorated route references use the same verified name/alias/address predicate
as the reference catalog. Current explicit qualifiers take precedence over
historical identities; only genuine elliptical references may recover a missing
decoration. The route adapter rechecks returned ID, city and address before use;
unresolved names still require real provider resolution. Stage4 handoff baseline
two failures, targeted125 pass; real same-version acceptance remains required.

The scalar source count is per field across scalar-bearing affirmative
generation clauses, before comparing to the proposal. A separate "show me the
plan" clause has no date and cannot cancel a unique date declaration. Conflicting
or repeated date-bearing clauses remain unapproved; equality cannot hide a
different source. Real after11 retained the broad-quote failure; new regression
baseline1 failure and targeted126 pass. Frozen acceptance is still pending.
Source counting and scalar normalization share scalar_tokens, including relative
weekday dates; they cannot silently disagree on which literals exist.

### Stage5 saved itinerary photographs (2026-10-25)

Optional media reads are independent of reasoning, requirement support and
adoption. Handbook retains reviewed-image priority and exact canonical/provider
identity plus coordinate guards. For confirmed activities outside that catalog,
the authenticated integration exposes GET /places/{canonical_id}/reference-images
with an explicit provider_place_id. The immutable UUID/provider relationship and
returned AMap detail are checked before using only its canonical name and city
in Tavily. Original image titles/descriptions must contain both, with shared
safe-URL projection; a generic dish match cannot bind a restaurant branch.
Search relevance is not photographic scene verification or permission to reuse.
The separate search_reference response, visible caption/source and uncertainty
remain distinct from reviewed_commons_license images and never enter Planner
evidence, factual support, Revision contents or authorization.

There is no model call, database/cache-table write, download proxy or public
write endpoint in this path. Process-only bounded TTL cache/single-flight and
timeouts make missing pictures optional. Unbound/custom activities and free
intervals are not resolved by name. Response key and current identity/city/
coordinates prevent stale photo responses from replacing the current activity.
The real historical-trip browser regression and retained failures are described
in PRODUCT_CLOSEOUT_STAGE5_20261025.md; this is not whole-product acceptance.

## Product repair contracts (2026-10-26)

- A pending generation stores a validated preview request, turn ID and topic in
  server memory. A date/budget field answer may continue that same generation;
  it never inherits adoption authority. Workflow phrases (preview, do not save)
  do not become travel constraints or invalidate a candidate.
- Proposed stops carry `selection_origin=assistant_proposal`, distinct from
  user selections. Only a validated generation may add them. The server owns
  canonical/provider identity, verifies actual POIs/routes, binds delegation
  provenance and shows unresolved constraints before adoption. An empty legacy
  flexible creation cannot be presented as a planned journey.
- Read-only route receipts are bounded process-local references (24h, 512),
  checked against the selected destination. Clients cannot supply their own
  trusted duration. Receipt UUIDs do not enter semantic adoption evidence hashes.
- Streaming events carry stable session/message IDs. Public sentence-checked
  text survives connection failure; generation does not restart after publishing
  public prose. Format repair is limited to attempts before public output.
- Trip activity/arrangement counts describe content independently of calendar
  phase. Empty trips retain their IDs, expose continued planning and use their
  destination map center rather than an unrelated default city.
- This round supersedes the historical search-photo path above: chat and saved
  journeys use exact reviewed local assets only, retaining source and license.
  No external image search runs, no attraction substitutes for a city cover,
  and missing photos never block the answer or itinerary.
- Candidate generation verifies named food streets/restaurants as visits, not
  meal windows. Unnamed proposed meals get movable midday/evening allocations.
  With default walking, measured long legs or overfull days may reduce unnamed
  assistant proposals; explicit places/counts are protected and no day is emptied.
  One bounded correction may revise only proposed items, keeping dates, bounds,
  transport, budget and explicit items unchanged. Every correction is re-resolved
  and prepared through the same validators; it has no publish/adopt capability.
- An unfinished worker may be stopped only through its owned conversation and
  exact latest-run association. Trip then Run locks revoke its claim; a late
  worker cannot write and an already finished/adopted run is never undone.
- Loose day outlines are read-only Companion advice. When requested, the known
  day count becomes a bounded presentation requirement, with proposed names and
  experience focus per day. Removing an unsupported prose claim cannot erase a
  requested day. This DTO has no calendar, routing, identity or save authority.
- Unidentifiable assistant-proposed visits may be omitted only when a verified
  visit remains that same day. Literal requested places/counts remain protected;
  a whole-day supplier outage is never disguised as a successful empty plan.

## Product discovery, management and proactive updates (2026-10-26)

Discovery queries sights and food by default, lodging only explicitly. Provider
pagination, canonical identity, query scope and recommendation evidence survive
the UI. Bus routes use actual AMap transit geometry and transfer instructions;
no route estimate may stand in for a failed bus query. Unknown transfer walking
cannot satisfy a hard walking cap. Optional new route fields do not alter legacy
evidence hashes when empty. Assistant route reads share these exact DTOs.

Trip management keeps calendar intersection Day IDs and activities. Shrinking
dates shows exact affected activities and requires explicit removal confirmation;
actual execution progress/current pointers cannot be removed. Rename/hotel edits
retain the itinerary and clear obsolete hotel identity. Archive/restore use the
existing Trip lock/version and invalidate old candidates without deleting data.

Migration0039 appends trip check state, checks and update suggestions only.
Existing trips default to suggestions. The existing Worker reserves a six-hour
check interval and bounded lease, looking at the next seven days within actual
forecast coverage; opening a stale trip requests the same check. Interrupted
leases become visible failures without a retry storm. Exact activity hours use
the existing rain risk rule, probabilistic wording and fresh evidence. Version
and material conditions deduplicate; refusal persists across evidence refreshes.

Only explicit long-term preference PUT queues relevant future impacts. It saves
the preference payload and impact rows in one transaction, serializing the owner
preference row then Trip IDs in order. Ordinary chat has no such write authority.
An impact creates an existing PlanningRun/Revision. Every Accept path invokes
the proactive scope/freshness guard and records adoption in the same formal
transaction. Changes preserve Activity IDs, same-day scope and protected visits;
inverse revisions are validated/adopted through the same writer and reject any
later Trip version rather than overwriting user edits.

Automatic adoption requires explicit versioned per-trip consent, future unlocked
unreserved optional visits, unchanged city/dates/hotel/budget/must-do commitments,
and server-private cost/opening/constraint proof bound to the exact Revision hash.
Evidence deadlines are checked again before the formal commit. Current suppliers
cannot verify replacement prices: these stay manual. A same-visit reorder with
actual walking routes proves only zero incremental expenditure, never baseline
prices; corresponding official opening hours are still required. Official venue
coverage is limited and disclosed. Synthetic provider fixtures prove policy and
the real database writer, not current live supplier coverage.

Proactive preparation projects bounded before/after preference values or exact
hourly forecast probabilities into the ORIGINAL PlanningRun request, clearly
separating server evidence from current-user quotes or adoption authority. The
complete evidence stays in the trigger snapshot. Provider prompt tests verify
these conditions actually reach the existing planner rather than only storage.
The chat introduction to a concrete candidate reports its status and counts;
the card owns the complete daily timeline, preventing duplicate long schedules.

The internal recommendation envelope remains options-only with forbidden extras. A local pre-validator permits exactly options plus a redundant root day_index:null by copying options into a new object; non-null group values, additional authority/prose/price keys and all option constraints remain rejected. This adds no generation attempt, write authority or public protocol field. Original provider outputs are not mutated by normalization.

Recommendation interest echoes are optional display units. Only exact bounded quotes in the current full request are attributed; unsupported historical/paraphrased echoes are omitted as whole clauses without invalidating useful verified-shape selections. Names/cardinality/roles/day grouping remain mandatory. Diagnostics expose only a finite allowlist of exact server-owned recommendation rejection codes, never arbitrary exception/model text.

A single server-proven advice-only read with no remapped web citations retains its original Companion result and suggestion identities through assembly; independent multi-read and factual scopes are not blindly merged. Scoped budget-comparison suggestions bind each validated option to its own proposed destination, never a shared parser/UI city. A later exact saved destination suggestion can restore that city without creating adoption authority.

Before semantic selection, an explicit multi-place selection is resolved only through the existing readable Place port and exact selected IDs. A complete same-city set supplies discussion context, not durable preference or writer authorization; missing/cross-city/withdrawn/conflicting selections clarify without substitution. Terminal 市 spelling equivalence preserves same-city history; explicit null and genuinely different cities/epochs still detach scope.

Current-turn selected-city provenance is a private ContextEnvelope attribute bound to the exact server-readable selected UUID set, reset by restore_context on every turn and absent from public schema/dump. It can satisfy only the preview city-source check when the proposed city agrees; authorization quotes, date, version and original writer checks remain mandatory. Unknown-city sentinel, missing/cross-city selection and withdrawal never create the receipt. Server-rendered budget allocations discard all optional free model surfaces (including comparison and follow-up chips) so they cannot contradict the allocation or choose an unrelated city.

## Shared answer after publication (2026-10-31)
Candidate publication commits before the shared Companion model answer. Answer context distinguishes user statements, assistant suggestions and executed facts; this stage has no mutation ports. Delivery is fenced by exact publication hash and latest message. Model failure/cancellation preserves candidate. No formal writer, schema or acceptance rule changes. Evidence: acceptance/unified-20261031/REPORT.md.

## Four-turn repair evidence (2026-10-31)
Existing candidate generation may bind either direction of nested current unique source/authorization spans only after the supplied authorization independently passes the existing guard. Adopt/discard permissions are unchanged. Day-shape, prepare/publication and answer delivery statuses are distinct; candidate publication remains before the shared answer. No schema/store/validator change. Evidence: experiments/FOUR_TURN_REPAIR_20261031.md.

## Preview evidence scope correction (2026-10-31)
Generate may bind a unique complete affirmative clause of the actual current user message when model quotation coverage is wrong. Original full-message guards and later revocations still apply to each clause; no auto whole-message wrapper can hide duplicated directives. Modify/adopt/discard authority does not use this recovery. Explicit preview edits can coexist with prohibited save, never borrow it. No writer/schema/acceptance change. Evidence: experiments/PREVIEW_AUTHORIZATION_REPAIR_20261031.md.

## Candidate execution consistency (2026-10-31)
Server-bound candidate consultations share the existing answer-only provider without mutation ports, saved-Trip fallback or legacy prose deletion. Explicit Trip/other-city/tool/calculation/write scopes remain separate. Compound evidence questions require their natural paragraphs in one generation, without a second reviewer or added retry. Publication records actual before/after counts; effect/protected-day checks precede CAS. Condition hashes ignore workflow edits and deduplicate equivalent records while retaining permission evidence. Evidence deadlines affect save readiness without discarding content; explicit unchanged reprepare uses existing authority/prepare/publication. Formal-save/source/CAS/cancel protections remain mandatory. Evidence: experiments/CANDIDATE_CONSISTENCY_REPAIR_20261031.md.

## Bound place-question replies (2026-11-08, development)
The optional request-local ContextEnvelope.place_choice binds question_message_id and place_id. Only the latest server-owned PlaceChoiceRequired card with matching question text in the current topic/scope can supply identity. It is not inherited by subsequent turns. A valid button can resume the stored generation command without model reselection; original preview authority, current conditions, fresh exact-place identity, source checks and publication/acceptance CAS still apply. A stale/foreign/changed binding stops before preference capture or model selection. An already committed message ID still returns its original result. The repeated display text cannot replace the pending request or grant saving; invalid selected identity cannot fall back to another search result. No new Agent, writer or migration. Evidence: artifacts/closeout-live-20261108/REPORT.md and test_place_choice_binding.py.

## Place recommendations and version-bound preview continuation (2026-11-18, development)

The read-only dialogue selector can search for new places while an unsaved preview exists or a preview operation awaits input. It can pass hypothesized names to POI lookup and request a second evidence read after review. Displayed cards bind to retrieved identities. If both replies fail review and verified relevant identities exist, delivery may return those cards and an explicit evidence gap with `answer_status=partial`. Review and retrieval diagnostics record stage outcomes.

An interrupted place choice for a preview edit resumes only against the same unsaved draft ID and version. The exact refreshed ID selected for the requested alias is checked against the proposed replacement. The draft edit inherits its server-bound schedule, and the optional source map belongs to the sole generated plan. Renewed preparation applies the existing source, route, effect, publication and acceptance checks. Formal changes continue through the version-bound PlanningRun and revision review. The GLM adapter supplies a supported effort for GLM-5.3-Flash when the caller uses the generic `none` default.

Evidence in `artifacts/intent-audit-20261118/REPORT.md` includes original and changed browser results, database readback, retained failures and runtime settings.

## Version-bound local visit edits (2026-11-18, development)

An explicit edit of a uniquely bound draft visit compiles into the existing preview-only `modify` command. It carries a dwell-time change or one named place replacement with the current item ref and exact user clause. It has no complete plan. The server validates scope and applies the change to a copy of the current draft. A replacement requiring place disambiguation resumes the exact stored command after a valid answer to the version-bound question.

Preparation pins the displayed times of untouched activities and windows. A replacement can start at or after its former time as route feasibility allows. Fresh settings and location-bound evidence from the displayed preparation can be reused. Transit route reuse also requires the same scheduled departure. Conflicts publish an unsavable preview with the reason through existing presentation and acceptance gates. Creation, broad replan, and formal Trip revision use their existing services. See `artifacts/candidate-local-edit-20261118/REPORT.md` for the browser and PostgreSQL evidence.
