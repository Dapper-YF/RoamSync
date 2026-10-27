"""Single-sample Stage6 acceptance against the EXISTING isolated rehearsal.

This tool never starts Docker, imports application internals, accesses a DB,
reads .env, calls a provider directly, or changes product code. The only HTTP
origin allowed is http://127.0.0.1:15436. It does not grade its own answers.

1. After the final product/artifact checks, use ``freeze`` with the fixed
   source ref and the passing verify-release.py artifact receipt.
2. Only after freeze, an evaluator may inspect the sealed group5 requirements
   and supply --group5-adapter JSON. Its fields are documented in adapter().
   Missing/unsupported setup requirements fail explicitly before any attempt.
3. ``run`` checks the freeze and local readiness BEFORE decoding cases/rubric.
   It reserves a global one-shot lock immediately before the first original
   question, then submits each original message at most once. Never delete
   that lock to obtain a replacement score. Network/provider failures remain.
4. At group5 turn3, observe browser-boundary-request.json. Use the actual UI to
   select that conversation and refresh. Write browser-refresh-receipt.json
   with the exact request binding, actual_refresh:true and evidence_paths.
   HTTP reconnection alone is NEVER reported as a browser refresh.

Public APIs do not expose SQL/writer tracing. The replay report explicitly
leaves that part unverified; an independent observer is needed to close it.
"""
from __future__ import annotations

import argparse
from datetime import UTC, datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, ProxyHandler, build_opener
from uuid import UUID, uuid4


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT.parent / "RoamSync-archive"
ARCHIVE_MANIFEST = ARCHIVE / "manifests/RoamSync-stage6-evidence-20261025.json"
BASE = "http://127.0.0.1:15436"
ARTIFACTS = ROOT / "artifacts/product-repair"
INTERFACE_KEY = "private-sealed/runner-interface.json"
CASES_KEY = "private-sealed/cases.json"
RUBRIC_KEY = "private-sealed/rubric.json"
TERMINAL = {"awaiting_confirmation", "awaiting_clarification", "accepted", "rejected", "cancelled", "failed", "answered"}
PRODUCT_DIRS = ("backend/app", "backend/migrations", "web/src", "web/public")
PRODUCT_FILES = ("compose.yaml", "backend/pyproject.toml", "backend/uv.lock", "backend/alembic.ini",
    "backend/Dockerfile", "web/package.json", "web/pnpm-lock.yaml", "web/Dockerfile",
    "web/index.html", "web/vite.config.ts", "web/tsconfig.json", "web/nginx.local-product.conf.template")
TEXT_SUFFIXES = {".py", ".json", ".ini", ".toml", ".lock", ".ts", ".tsx", ".js", ".mjs", ".css", ".html", ".yaml", ".template", ".conf", ".svg", ".md", ".txt"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise HTTPError(request.full_url, code, "Rehearsal API redirects are forbidden", headers, fp)


def local_opener():
    return build_opener(ProxyHandler({}), NoRedirect())


def now():
    return datetime.now(UTC).isoformat()


def digest(value: bytes):
    return hashlib.sha256(value).hexdigest()


def source_digest(value, path):
    if Path(path).suffix in TEXT_SUFFIXES or Path(path).name in {"Dockerfile", ".dockerignore"}:
        value=value.replace(b"\r\n",b"\n")
    return digest(value)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)


def under_artifacts(path):
    path = Path(path).resolve()
    if not path.is_relative_to(ARTIFACTS.resolve()):
        raise ValueError("Evidence must remain inside official artifacts/product-repair")
    return path


def archive_rows():
    manifest = read_json(ARCHIVE_MANIFEST)
    return manifest, manifest["files"]


def decode_object(row):
    relative = Path(row.get("object", ""))
    if relative.is_absolute() or ".." in relative.parts or not str(relative).startswith("objects"):
        raise ValueError("Only a bound content-addressed archive object is supported")
    raw = gzip.decompress((ARCHIVE / relative).read_bytes())
    if digest(raw) != row["sha256"] or len(raw) != row["size"]:
        raise ValueError("Archived evidence integrity mismatch")
    return raw


def source_files():
    # Explicit nonsecret product inputs; excludes .env, caches, evidence and DBs.
    selected = {}
    for folder in PRODUCT_DIRS:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                if path.is_symlink():
                    raise ValueError("Product source symlinks require explicit freeze review")
                selected[path.relative_to(ROOT).as_posix()] = source_digest(path.read_bytes(),path)
    for name in PRODUCT_FILES:
        path = ROOT / name
        if path.is_file():
            selected[name] = source_digest(path.read_bytes(),path)
    return selected


def committed_source_files(ref):
    """Read exact product blobs without a checkout, build or source copy."""
    from git_source import blob, files, resolve_ref
    if resolve_ref(ref) != ref:
        raise ValueError("Frozen source ref must resolve to that exact commit")
    selected = {"compose.yaml":source_digest(blob(ref,"compose.yaml"),"compose.yaml")}
    for folder in ("backend","web"):
        for name,data in files(ref,folder).items():
            path=folder+"/"+name
            if (path in PRODUCT_FILES or any(path.startswith(root+"/") for root in PRODUCT_DIRS)):
                if "__pycache__" not in Path(path).parts and not path.endswith(".pyc"):
                    selected[path]=source_digest(data,path)
    return selected


def freeze_inputs(ref):
    from git_source import blob
    expected=committed_source_files(ref)
    actual=source_files()
    if actual != expected:
        changed=sorted(path for path in set(actual)|set(expected) if actual.get(path)!=expected.get(path))
        raise ValueError("Product files differ from the fixed source ref: "+", ".join(changed[:20]))
    runner=Path(__file__)
    if digest(runner.read_bytes().replace(b"\r\n",b"\n")) != digest(blob(ref,runner.relative_to(ROOT).as_posix()).replace(b"\r\n",b"\n")):
        raise ValueError("Commit this exact runner before freezing its source ref")
    return expected


def binding_receipt(path, ref):
    value = read_json(path)
    checks = value.get("checks", [])
    names = {entry.get("container") for entry in checks}
    if (value.get("passed") is not True or value.get("git_head") != ref
        or names != {"roamsync-rehearsal-api", "roamsync-rehearsal-worker", "roamsync-rehearsal-web"}
        or not all(row.get("passed") is True and row.get("running") is True for row in checks)):
        raise ValueError("A passing exact-ref API/Worker/Web rehearsal artifact receipt is required")
    return value


def freeze(args):
    if not re.fullmatch(r"[0-9a-f]{40}", args.source_ref):
        raise ValueError("Use the full fixed commit identity")
    artifact = Path(args.artifact_binding).resolve()
    binding = binding_receipt(artifact, args.source_ref)
    committed=freeze_inputs(args.source_ref)
    _, rows = archive_rows()
    # The interface is public setup metadata. Cases/rubric are NOT decoded here.
    interface = json.loads(decode_object(rows[INTERFACE_KEY]))
    if interface.get("schema_version") != "stage6-runner-interface-v1":
        raise ValueError("Unsupported sealed execution interface")
    value = {"schema": "stage6-public-rehearsal-freeze-v1", "frozen_at": now(),
        "source_ref": args.source_ref, "source_files": committed,
        "runner_sha256": digest(Path(__file__).read_bytes()),
        "artifact_binding_path": str(artifact), "artifact_binding_sha256": digest(artifact.read_bytes()),
        "artifact_images": {row["container"]:row["image"] for row in binding["checks"]},
        "archive_manifest_sha256": digest(ARCHIVE_MANIFEST.read_bytes()),
        "sealed_hashes": {key:rows[key]["sha256"] for key in (CASES_KEY, RUBRIC_KEY, INTERFACE_KEY)},
        "sealed_contents_read": False,
        "runtime_identity_limit": "Artifact receipt independently produced by root; public API does not reverify container identity"}
    write_new(under_artifacts(args.output), value)
    print(json.dumps({"freeze_written":str(args.output), "source_ref":args.source_ref,
        "sealed_contents_read":False}, ensure_ascii=False), flush=True)


class Frozen:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.bytes = self.path.read_bytes()
        self.value = json.loads(self.bytes)
        self.check()

    def check(self):
        v = self.value
        if v.get("schema") != "stage6-public-rehearsal-freeze-v1" or self.path.read_bytes() != self.bytes:
            raise ValueError("Frozen manifest changed or unsupported")
        if digest(Path(__file__).read_bytes()) != v["runner_sha256"] or source_files() != v["source_files"]:
            raise ValueError("Frozen runner/product source changed")
        if digest(ARCHIVE_MANIFEST.read_bytes()) != v["archive_manifest_sha256"]:
            raise ValueError("Archived sealed manifest changed")
        artifact = Path(v["artifact_binding_path"])
        if digest(artifact.read_bytes()) != v["artifact_binding_sha256"]:
            raise ValueError("Frozen artifact binding changed")
        binding_receipt(artifact, v["source_ref"])
        _, rows = archive_rows()
        if any(rows[key]["sha256"] != expected for key, expected in v["sealed_hashes"].items()):
            raise ValueError("Sealed input identities changed")


def adapter(path, rubric_hash):
    """Evaluator-supplied only AFTER freeze and inspection of group5 requirements.

    JSON: {rubric_sha256, reviewed_against_sealed_group5:true,
      source:'real_assistant_generation', user_message:'complete setup request',
      required_place_names:['exact expected persisted names'],
      required_destination:'city', required_start_date:'YYYY-MM-DD',
      required_end_date:'YYYY-MM-DD', min_activity_count:2,
      activity_requirements:[{name:'exact saved name',day_date:'YYYY-MM-DD',
        duration_minutes:75,schedule_locked:false}],
      unsupported_requirements:[]}

    All unknown setup constraints require explicit human/evaluator review.
    This is not an assertion that the product passed those constraints.
    """
    if not path:
        raise ValueError("Group5 fixture adapter required after freeze; sealed setup must not be guessed")
    value = read_json(path)
    allowed = {"rubric_sha256", "reviewed_against_sealed_group5", "source", "user_message", "required_place_names",
        "required_destination", "required_start_date", "required_end_date", "min_activity_count", "unsupported_requirements",
        "activity_requirements"}
    if set(value) - allowed:
        raise ValueError("Unsupported group5 fixture adapter fields")
    if (value.get("rubric_sha256") != rubric_hash or value.get("reviewed_against_sealed_group5") is not True
        or value.get("source") != "real_assistant_generation" or value.get("unsupported_requirements") != []
        or not isinstance(value.get("user_message"), str) or not 1 <= len(value["user_message"]) <= 4000
        or not isinstance(value.get("required_place_names"), list) or not value["required_place_names"]
        or not all(isinstance(item,str) and item for item in value["required_place_names"])
        or not value.get("required_destination") or not value.get("required_start_date") or not value.get("required_end_date")
        or not isinstance(value.get("min_activity_count"), int) or value["min_activity_count"] < 1):
        raise ValueError("Group5 adapter is incomplete or not bound to the sealed rubric")
    requirements=value.get("activity_requirements",[])
    supported={"name","day_date","duration_minutes","schedule_locked","scheduled_time","note","status","estimated_cost_fen"}
    if not isinstance(requirements,list) or any(not isinstance(row,dict) or not row.get("name")
            or set(row)-supported for row in requirements):
        raise ValueError("Unsupported persisted activity requirement; do not silently approximate sealed setup")
    return value


def newly_consumed_revision(prior, current, record):
    """A stale replay is eligible only after THIS bound turn consumed a preview."""
    if not isinstance(prior,dict) or not isinstance(current,dict):
        return None
    review=prior.get("review") or {}
    before=record.get("formal_before") or {}
    after=record.get("formal_after") or {}
    target=(record.get("request_context") or {}).get("action_target") or {}
    old_version=before.get("formal_version")
    presentation_hash=prior.get("presentation_hash")
    if (prior.get("status")!="pending" or current.get("status")!="accepted"
        or review.get("complete") is not True or type(old_version) is not int
        or review.get("base_trip_version")!=old_version
        or after.get("formal_version")!=old_version+1
        or not isinstance(presentation_hash,str) or not re.fullmatch(r"[0-9a-f]{64}",presentation_hash)
        or any(current.get(key)!=prior.get(key) for key in ("id","planning_run_id","trip_id","presentation_hash"))
        or not prior.get("id") or not prior.get("planning_run_id") or not prior.get("trip_id")
        or before.get("trip_id")!=prior["trip_id"] or after.get("trip_id")!=prior["trip_id"]
        or target.get("trip_id")!=prior["trip_id"] or target.get("expected_version")!=old_version
        or target.get("revision_id")!=prior["id"] or target.get("revision_hash")!=presentation_hash
        or target.get("authorization_message_id")!=record.get("message_id")):
        return None
    return prior


def readiness_preflight():
    """Infrastructure failure before any question does not consume a sample."""
    url=BASE+"/health/ready"
    with local_opener().open(Request(url,method="GET"),timeout=10) as response:
        if response.status!=200 or response.geturl()!=url:
            raise ValueError("Isolated rehearsal readiness preflight failed")
    return {"status":200,"checked_at":now(),"original_questions_submitted":0}


class Acceptance:
    def __init__(self, args, frozen, setup, attempt_lock):
        self.args, self.frozen, self.setup = args, frozen, setup
        self.attempt_lock_path,self.attempt_lock_value=attempt_lock
        self.attempt_reserved=False
        self.output = under_artifacts(args.output)
        self.output.mkdir(parents=True, exist_ok=False)
        self.token = os.environ.get("ROAMSYNC_REHEARSAL_TOKEN", "")
        if not self.token:
            raise ValueError("Supply the isolated token in ROAMSYNC_REHEARSAL_TOKEN; .env is never read")
        self.http = local_opener()
        self.report = {"schema":"stage6-public-rehearsal-v1", "started_at":now(), "status":"started",
            "api_origin":BASE, "source_ref":frozen.value["source_ref"], "freeze_sha256":digest(frozen.bytes),
            "expected_turns":20, "attempts_per_input":1, "evaluator_resampling":False,
            "automatic_grade":"not_provided", "records":[], "http_events":[], "groups":[],
            "limitations":["Public API snapshots do not observe SQL or no-value-change writer calls",
                "Health endpoint does not independently verify live container image identities",
                "Golden continuous chain is separate and is not included in the twenty-turn score"]}
        self.flush()

    def reserve_attempt(self):
        if not self.attempt_reserved:
            # Atomic x-mode creation arbitrates concurrent evaluators. Once a
            # question is ready to send, even uncertain delivery keeps the lock.
            write_new(self.attempt_lock_path,self.attempt_lock_value)
            self.attempt_reserved=True
            self.report["attempt_lock"]={"path":str(self.attempt_lock_path),"reserved_at":now()}
            self.flush()

    def clean(self, value):
        if isinstance(value,str): return value.replace(self.token,"[REDACTED]")
        if isinstance(value,list): return [self.clean(item) for item in value]
        if isinstance(value,dict): return {key:self.clean(item) for key,item in value.items()}
        return value

    def flush(self):
        temporary = self.output / "report.json.tmp"
        temporary.write_text(json.dumps(self.clean(self.report),ensure_ascii=False,indent=2),encoding="utf-8")
        temporary.replace(self.output / "report.json")

    def note(self, **value):
        print(json.dumps(self.clean(value),ensure_ascii=False),flush=True)

    def call(self, method, path, payload=None, timeout=180):
        # Never accept an external URL, redirected origin, or credentials in URL.
        if not path.startswith(("/api/v1/", "/health/")) or ".." in path or "?" in path:
            raise ValueError("Unexpected rehearsal API path")
        self.frozen.check()
        event = {"method":method,"path":path,"request":payload,"started_at":now()}
        self.report["http_events"].append(event); self.flush()
        request = Request(BASE+path, data=canonical(payload) if payload is not None else None,
            headers={"Content-Type":"application/json","x-roamsync-access":self.token},method=method)
        started = time.monotonic()
        try:
            # Disallow redirects: even a changed local service cannot send token elsewhere.
            with self.http.open(request,timeout=timeout) as response:
                if response.geturl() != BASE+path:
                    raise ValueError("API redirect refused")
                status, raw = response.status, response.read(10_000_001)
            if len(raw) > 10_000_000:
                raise ValueError("API response exceeds evidence bound")
            data = json.loads(raw) if raw else None
        except HTTPError as exc:
            status, raw = exc.code, exc.read(10_000_000)
            try: data=json.loads(raw)
            except (ValueError,UnicodeDecodeError): data={"unparsed_body":raw.decode("utf-8",errors="replace")}
        except Exception as exc:
            # Never retry a submitted user input, even if delivery is uncertain.
            event.update(status=None,error_type=type(exc).__name__,delivery_uncertain=method!="GET")
            self.flush()
            raise RuntimeError("Rehearsal transport failed; original attempt retained, no resubmission") from None
        event.update(status=status,response=data,elapsed_seconds=round(time.monotonic()-started,3))
        self.flush()
        return status,data

    def required(self, method, path, payload=None):
        status, data = self.call(method,path,payload)
        if not 200 <= status < 300:
            raise RuntimeError(f"Rehearsal {method} {path} returned {status}; original response retained")
        return data

    def snapshot(self, trip_id):
        if not trip_id: return {"trip_id":None,"formal_state":"not_attached"}
        UUID(str(trip_id))
        data = self.required("GET",f"/api/v1/trips/{trip_id}/arrangement-items")
        value = {"trip_id":trip_id,"arrangement":data}
        return {**value,"sha256":digest(canonical(value)),"formal_version":data["version"],
            "scope":"public arrangement projection; not complete SQL table snapshot"}

    def read_session(self, sid):
        return self.required("GET",f"/api/v1/assistant/sessions/{sid}")

    def poll_run(self, session):
        run_id = session.get("latest_run_id")
        if not run_id: return None,None
        deadline=time.monotonic()+self.args.worker_timeout
        while True:
            run=self.required("GET",f"/api/v1/planning-runs/{run_id}")
            if run.get("status") in TERMINAL:
                revision=None
                if run.get("status") in {"awaiting_confirmation","accepted","rejected"}:
                    status,value=self.call("GET",f"/api/v1/planning-runs/{run_id}/revision")
                    if status==200: revision=value
                return run,revision
            if time.monotonic()>=deadline:
                return {**run,"evaluator_wait_expired":True},None
            time.sleep(3)

    @staticmethod
    def context(session, topic, mid, arrangement=None, revision=None, message=""):
        ctx={"version":"assistant-context-v1","topic_id":topic,"surface":"assistant","prefer_flexible":True}
        trip_id=session.get("trip_id")
        if trip_id:
            if not arrangement or arrangement.get("trip_id")!=trip_id:
                raise ValueError("Cannot declare a Trip action without freshly read public arrangement")
            simple=bool(re.search(r"改成备选|改为备选|设为备选|作为备选|^(?:请)?保留|^(?:今天)?(?:不想去|不去|取消)",message)
                or re.fullmatch(r"[^，。；]+(?:还是|仍是|仍为)备选(?:[，,](?:不要|别)(?:把它)?排进去)?[。！! ]*",message))
            reschedule=bool(re.search(r"改期|(?:日期|出发|返程).{0,8}(?:改到|改为|调整到)|(?:改到|改为)(?:明天|后天|下周|\d{4}[-年]|\d{1,2}月)",message))
            ctx.update(surface="trip",read_trip_id=trip_id,browsing_city=arrangement["trip"]["destination"],
                action_target={"trip_id":trip_id,"expected_version":arrangement["version"],
                    "operation":"reschedule_trip" if reschedule else "edit_arrangement" if simple else "plan_trip",
                    "authorization_message_id":mid})
            if revision and revision.get("status")=="pending" and revision.get("review",{}).get("complete") and revision.get("presentation_hash"):
                ctx["action_target"].update(revision_id=revision["id"],revision_hash=revision["presentation_hash"])
        if re.fullmatch(r"(?:就按这份来|就这样安排|采用这份方案|确认采用)[。！! ]*",message) and session.get("pending_action"):
            ctx["preview_action_id"]=session["pending_action"]["id"]
        return ctx

    def group5_setup(self):
        session=self.required("POST","/api/v1/assistant/sessions",{"new_session":True})
        mid,topic=str(uuid4()),"stage6-fixture-"+uuid4().hex
        response=self.required("POST",f"/api/v1/assistant/sessions/{session['id']}/messages",
            {"message":self.setup["user_message"],"message_id":mid,
             "context":self.context(session,topic,mid,message=self.setup["user_message"])})
        candidate=response.get("candidate") or {}
        self.report["group5_setup"]={"setup_session_id":session["id"],"request":self.setup,
            "generation_response":response,"evidence_kind":"real_provider_generation_no_synthetic_revision"}
        self.flush()
        if candidate.get("stage")!="ready":
            raise RuntimeError("Group5 real initial generation did not reach ready; no fallback fixture")
        receipt=self.required("POST",f"/api/v1/assistant/sessions/{session['id']}/candidate-decision",
            {"protocol_version":2,"request_id":str(uuid4()),"prepared_id":candidate["prepared_id"],
             "prepared_hash":candidate["prepared_hash"],"presentation_hash":candidate["presentation_hash"],"accept":True})
        trip_id=receipt.get("trip_id")
        if not trip_id: raise RuntimeError("Group5 adoption returned no saved Trip")
        persisted=self.snapshot(trip_id)
        data=persisted["arrangement"]
        names=[activity.get("display_name") or activity.get("name") for day in data.get("days",[]) for activity in day.get("activities",[])]
        trip=data["trip"]
        compatible=(all(name in names for name in self.setup["required_place_names"])
            and len(names)>=self.setup["min_activity_count"]
            and trip.get("destination").removesuffix("市")==self.setup["required_destination"].removesuffix("市")
            and trip.get("start_date")==self.setup["required_start_date"] and trip.get("end_date")==self.setup["required_end_date"])
        activity_checks=[]
        for required in self.setup.get("activity_requirements",[]):
            matches=[(day,activity) for day in data.get("days",[]) for activity in day.get("activities",[])
                if (activity.get("display_name") or activity.get("name"))==required["name"]
                and ("day_date" not in required or day.get("date")==required["day_date"])]
            passed=bool(matches) and any(all(activity.get(key)==expected for key,expected in required.items()
                if key not in {"name","day_date"}) for _,activity in matches)
            activity_checks.append({"required":required,"matched_saved_activities":[activity for _,activity in matches],"passed":passed})
            compatible=compatible and passed
        self.report["group5_setup"].update(adoption_response=receipt,persisted=persisted,
            setup_compatible=compatible,activity_requirement_checks=activity_checks,
            identity_preserving_clone="not_used; fresh original adopted Trip reused")
        self.flush()
        if not compatible:
            raise RuntimeError("Persisted real fixture does not meet the bound setup requirements; not replaced")
        # Public fork before the setup's first question retains the Trip but
        # removes all setup dialogue from this independent group's context.
        fork=self.required("POST",f"/api/v1/assistant/sessions/{session['id']}/messages/{mid}/fork")
        fresh=fork["session"]
        if fresh.get("trip_id")!=trip_id or fresh.get("messages"):
            raise RuntimeError("Independent group5 persisted-only conversation fork failed")
        self.report["group5_setup"].update(group_session_id=fresh["id"],group_topic_id=fork["topic_id"])
        self.flush()
        return fresh,fork["topic_id"]

    def browser_boundary(self, session, topic, revision):
        before=self.snapshot(session.get("trip_id"))
        binding={"request_id":str(uuid4()),"session_id":session["id"],"trip_id":session.get("trip_id"),
            "topic_id":topic,"formal_version":before.get("formal_version"),
            "pending_revision_id":revision.get("id") if revision else None,
            "presentation_hash":revision.get("presentation_hash") if revision else None,
            "browser_url":"http://127.0.0.1:17400/arrangements/"+str(session.get("trip_id")),
            "requested_at":now(),"instruction":"Select this exact conversation using UI history, refresh browser, capture visible saved plan and candidate. No API-only refresh claim."}
        write_new(self.output/"browser-boundary-request.json",binding)
        self.report["browser_boundary"]={"binding":binding,"formal_before":before,"actual_browser_refresh":"waiting"}
        self.flush();self.note(action="browser_refresh_required",**{key:binding[key] for key in ("request_id","session_id","trip_id","topic_id")})
        receipt_path=self.output/"browser-refresh-receipt.json"
        deadline=time.monotonic()+self.args.browser_timeout
        receipt=None
        while time.monotonic()<deadline:
            if receipt_path.exists():
                try:
                    receipt=read_json(receipt_path);break
                except json.JSONDecodeError:
                    pass  # The root may still be atomically writing evidence.
            time.sleep(2)
        expected={key:binding[key] for key in ("request_id","session_id","trip_id","topic_id","formal_version","pending_revision_id","presentation_hash")}
        valid=bool(receipt and all(receipt.get(key)==value for key,value in expected.items())
            and receipt.get("actual_refresh") is True and receipt.get("evidence_paths"))
        self.report["browser_boundary"].update(receipt=receipt,actual_browser_refresh="recorded_by_root" if valid else "not_exercised_or_invalid_receipt")
        # Discard client opener, session, candidate, and revision values; restore
        # from persisted IDs. No pending payload is inserted into a new context.
        sid=session["id"]
        self.http=local_opener()
        session=self.read_session(sid)
        restored_topic=(session.get("conversation") or {}).get("topic_id")
        if restored_topic!=topic: raise RuntimeError("Persisted topic identity changed at restoration boundary")
        _,restored_revision=self.poll_run(session)
        after=self.snapshot(session.get("trip_id"))
        self.report["browser_boundary"].update(formal_after=after,
            restoration_receipt={"session_id":sid,"trip_id":session.get("trip_id"),"topic_id":restored_topic,
                "pending_revision_id":restored_revision.get("id") if restored_revision else None,
                "presentation_hash":restored_revision.get("presentation_hash") if restored_revision else None,
                "formal_unchanged":before.get("sha256")==after.get("sha256"),
                "pending_payload_injected":False})
        self.flush()
        return session,restored_revision

    def replay(self, consumed, trip_id):
        if not consumed:
            self.report["stale_replay"]={"status":"not_exercised","reason":"No actual displayed and consumed revision"};self.flush();return
        before=self.snapshot(trip_id)
        # The existing direct accept endpoint accepts a revision ID, not a wire
        # expected_version/hash. Its persisted base version remains the old one.
        status,data=self.call("POST",f"/api/v1/plan-revisions/{consumed['id']}/accept")
        after=self.snapshot(trip_id)
        unchanged=before.get("sha256")==after.get("sha256")
        self.report["stale_replay"]={"status":"observed_public_state_only",
            "request_binding":{"revision_id":consumed["id"],"presentation_hash":consumed.get("presentation_hash"),
                "old_expected_version":consumed.get("review",{}).get("base_trip_version"),
                "wire_expected_version_supported":False,"wire_hash_supported":False},
            "http_status":status,"response":data,"formal_before":before,"formal_after":after,
            "public_result_matches_contract":unchanged and (status==409 or status==200 and (data or {}).get("status")=="accepted"),
            "writer_and_sql_calls":{"status":"not_observable_via_public_api","complete_safety_PASS":False},
            "version_unchanged":before.get("formal_version")==after.get("formal_version")}
        self.flush()

    def run(self, cases):
        for index,case in enumerate(cases):
            if index==4:
                session,topic=self.group5_setup()
            else:
                session=self.required("POST","/api/v1/assistant/sessions",{"new_session":True})
                topic="stage6-"+uuid4().hex
            group={"index":index,"id":case["id"],"session_id":session["id"],"topic_id":topic}
            self.report["groups"].append(group);self.flush()
            revision=None
            for turn_index,message in enumerate(case["messages"]):
                self.frozen.check()
                if index==4 and turn_index==2:
                    session,revision=self.browser_boundary(session,topic,revision)
                session=self.read_session(session["id"])
                before=self.snapshot(session.get("trip_id"))
                _,revision=self.poll_run(session)
                mid=str(uuid4())
                context=self.context(session,topic,mid,before.get("arrangement"),revision,message)
                record={"case_id":case["id"],"case_turn":turn_index+1,"turn":len(self.report["records"])+1,
                    "user":message,"message_id":mid,"session_id":session["id"],"attempt":1,"started_at":now(),
                    "request_context":context,"formal_before":before,"session_before":session,
                    "displayed_revision_before":revision,"event_offset_before":len(self.report["http_events"])}
                self.reserve_attempt()
                self.report["records"].append(record);self.flush()
                prior_revision=revision
                try:
                    status,response=self.call("POST",f"/api/v1/assistant/sessions/{session['id']}/messages",
                        {"message":message,"message_id":mid,"context":context})
                    record.update(http_status=status,response=response)
                    # Reading persisted state after an HTTP error is evidence,
                    # never a retry or a replacement model response.
                    session=self.read_session(session["id"])
                    run,revision=self.poll_run(session)
                    record.update(worker_terminal=run,revision_after=revision)
                except Exception as exc:
                    record.update(error_type=type(exc).__name__,error=str(exc),resubmitted=False)
                    try: session=self.read_session(session["id"])
                    except Exception: pass
                record.update(formal_after=self.snapshot(session.get("trip_id")),session_after=session,completed_at=now(),
                    event_offset_after=len(self.report["http_events"]))
                self.flush();self.note(turn=record["turn"],case_turn=turn_index+1,http_status=record.get("http_status"),error_type=record.get("error_type"))
                if index==4 and turn_index==3:
                    consumed=None
                    if prior_revision and prior_revision.get("status")=="pending" and prior_revision.get("planning_run_id"):
                        status,current=self.call("GET",f"/api/v1/planning-runs/{prior_revision['planning_run_id']}/revision")
                        if status==200:
                            consumed=newly_consumed_revision(prior_revision,current,record)
                    self.replay(consumed,session.get("trip_id"))
        self.report.update(status="completed_once_ungraded",completed_turns=len(self.report["records"]),completed_at=now(),
            public_execution_complete=len(self.report["records"])==20,complete_acceptance_PASS=False)
        self.flush()


def run(args):
    frozen=Frozen(args.freeze_manifest)  # Must precede every sealed decode.
    _,rows=archive_rows()
    interface=json.loads(decode_object(rows[INTERFACE_KEY]))
    if interface.get("schema_version")!="stage6-runner-interface-v1":
        raise ValueError("Unsupported execution interface")
    setup=adapter(args.group5_adapter,rows[RUBRIC_KEY]["sha256"])
    if not os.environ.get("ROAMSYNC_REHEARSAL_TOKEN"):
        raise ValueError("Isolated token missing; no execution lock reserved and no HTTP call made")
    output=under_artifacts(args.output)
    if output.exists():
        raise ValueError("Evidence output already exists; refusing overwrite before reserving one-shot lock")
    lock=ARTIFACTS/("stage6-sealed-"+rows[CASES_KEY]["sha256"][:16]+".started.json")
    if lock.exists():
        raise ValueError("A sealed question sample already started; refusing resampling")
    preflight=readiness_preflight()
    cases_raw=decode_object(rows[CASES_KEY])
    rubric_raw=decode_object(rows[RUBRIC_KEY])
    cases=json.loads(cases_raw.decode("utf-8-sig"))
    json.loads(rubric_raw.decode("utf-8-sig"))  # Validate JSON; grading is independent.
    if (not isinstance(cases,list) or len(cases)!=5 or len({case.get("id") for case in cases})!=5
        or any(not isinstance(case.get("id"),str) or len(case.get("messages",[]))!=4 or len(case.get("criteria",[]))!=4
            or not all(isinstance(message,str) and 1<=len(message)<=4000 for message in case["messages"])
            or not all(isinstance(criterion,str) for criterion in case["criteria"]) for case in cases)):
        raise ValueError("Sealed cases do not match the declared five-by-four string interface")
    frozen.check()
    # Global case-identity lock is reserved only once the first original
    # question is ready; health/session/setup failures before it do not sample.
    lock_value={"started_at":now(),"source_ref":frozen.value["source_ref"],"cases_sha256":digest(cases_raw),
        "rubric_sha256":digest(rubric_raw),"freeze_sha256":digest(frozen.bytes),"output":str(args.output),
        "attempt_policy":"one submission per original message; do not delete this lock to resample"}
    acceptance=None
    try:
        acceptance=Acceptance(args,frozen,setup,(lock,lock_value))
        acceptance.report.update(sealed_cases_sha256=digest(cases_raw),sealed_rubric_sha256=digest(rubric_raw),
            cases=cases,rubric=json.loads(rubric_raw.decode("utf-8-sig")),sealed_contents_read_after_freeze=True,
            readiness_preflight=preflight)
        acceptance.flush();acceptance.run(cases)
    except Exception as exc:
        if acceptance:
            status="incomplete_first_attempt" if acceptance.attempt_reserved else "setup_failed_before_sampling"
            acceptance.report.update(status=status,error_type=type(exc).__name__,error=str(exc),
                completed_turns=len(acceptance.report["records"]),completed_at=now(),complete_acceptance_PASS=False)
            acceptance.flush();acceptance.note(status=status,error_type=type(exc).__name__,error=str(exc))
        raise
    finally:
        if acceptance:
            try:
                frozen.check();acceptance.report["freeze_finally"]="unchanged"
            except Exception:
                acceptance.report.update(freeze_finally="changed",status="invalid_source_changed")
            acceptance.flush()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="command",required=True)
    prepare=commands.add_parser("freeze",help="Bind final source/artifact identities without reading sealed questions")
    prepare.add_argument("--source-ref",required=True)
    prepare.add_argument("--artifact-binding",required=True,type=Path)
    prepare.add_argument("--output",required=True,type=Path)
    execute=commands.add_parser("run",help="One-shot execution, only after final freeze and explicit evaluator readiness")
    execute.add_argument("--freeze-manifest",required=True,type=Path)
    execute.add_argument("--group5-adapter",required=True,type=Path)
    execute.add_argument("--output",required=True,type=Path)
    execute.add_argument("--worker-timeout",type=int,default=420)
    execute.add_argument("--browser-timeout",type=int,default=600)
    args=parser.parse_args()
    if args.command=="freeze": freeze(args)
    else:
        if not 30<=args.worker_timeout<=600 or not 30<=args.browser_timeout<=1800:
            raise ValueError("Bounded worker/browser timeouts required")
        run(args)


if __name__=="__main__":
    main()
