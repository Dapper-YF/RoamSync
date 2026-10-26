"""Fresh Compose/tmpfs test databases per invocation, with source-bound evidence.

Run from any checkout: python scripts/run-isolated-tests.py
Only the dedicated compose.test.yaml is used. Never loads the official .env.
"""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
import re
from pathlib import Path
import subprocess
import time
import uuid
from git_source import resolve_ref, files as git_files, blob, build as git_build

ROOT = Path(__file__).resolve().parents[1]
LEASE=ROOT/'artifacts/product-repair/isolated-test-lease.json'


def recover_expired():
    """Recover only our exact recorded expired project; never global prune."""
    if not LEASE.exists():return
    previous=json.loads(LEASE.read_text())
    if previous.get('resources_removed'):return
    if datetime.fromisoformat(previous['expires_at'])>datetime.now(timezone.utc):
        raise RuntimeError('An isolated test lease is still active')
    project=previous['project']
    if not re.fullmatch(r'roamsync-test-[0-9a-f]{12}',project):raise RuntimeError('Invalid test lease project')
    ids=subprocess.check_output(['docker','ps','-aq','--filter','label=com.docker.compose.project='+project],text=True).split()
    for identity in ids:
        info=json.loads(subprocess.check_output(['docker','inspect',identity]))[0]
        if info['Config']['Labels'].get('roamsync.temporary')!='isolated-test' or any(m['Type']=='volume' for m in info.get('Mounts',[])):
            raise RuntimeError('Expired test resources have unexpected ownership or persistent data')
    for identity in ids:subprocess.run(['docker','rm','-f',identity],check=True,stdout=subprocess.DEVNULL)
    networks=subprocess.check_output(['docker','network','ls','-q','--filter','label=com.docker.compose.project='+project],text=True).split()
    for identity in networks:subprocess.run(['docker','network','rm',identity],check=True,stdout=subprocess.DEVNULL)
    image_probe=subprocess.run(['docker','image','inspect','--format','{{.Id}}',project+'-api-test'],
        capture_output=True,text=True)
    image=previous.get('test_image')
    if image_probe.returncode==0:
        tagged=image_probe.stdout.strip()
        if image and image!=tagged:raise RuntimeError('Expired test image identity changed')
        image=tagged
    if image:
        if not re.fullmatch(r'sha256:[0-9a-f]{64}',image):raise RuntimeError('Invalid test image identity')
        present=subprocess.run(['docker','image','inspect',image],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
        if present:
            if subprocess.check_output(['docker','ps','-aq','--filter','ancestor='+image],text=True).strip():
                raise RuntimeError('Expired test image still has container references')
            subprocess.run(['docker','image','rm',image],check=True,stdout=subprocess.DEVNULL)
        if subprocess.run(['docker','image','inspect',image],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:
            raise RuntimeError('Expired test image was not removed')
    remaining_containers=subprocess.check_output(['docker','ps','-aq','--filter','label=com.docker.compose.project='+project],text=True).strip()
    remaining_networks=subprocess.check_output(['docker','network','ls','-q','--filter','label=com.docker.compose.project='+project],text=True).strip()
    if remaining_containers or remaining_networks:raise RuntimeError('Expired test resources remain')
    previous['test_image']=image
    previous['resources_removed']=True
    previous['recovered_at']=datetime.now(timezone.utc).isoformat()
    LEASE.write_text(json.dumps(previous,indent=2))


def source_hash(ref=None):
    files = {}
    if ref:
        for name,data in git_files(ref,'backend').items():
            if name.split('/')[0] in {'app','tests','migrations','evals'} or name in {'Dockerfile','pyproject.toml','uv.lock','alembic.ini','.dockerignore'}:
                files['backend/'+name]=hashlib.sha256(data).hexdigest()
        for name in ('compose.test.yaml','scripts/run-isolated-tests.py','scripts/git_source.py'):
            files[name]=hashlib.sha256(blob(ref,name)).hexdigest()
        return dict(sorted(files.items()))
    for folder in ("app", "tests", "migrations", "evals"):
        for path in (ROOT / "backend" / folder).rglob("*"):
            if path.is_file() and not {"__pycache__", "results", ".pytest_cache"}.intersection(path.parts) and path.suffix != ".pyc":
                files[path.relative_to(ROOT).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    for name in ("backend/Dockerfile", "backend/pyproject.toml", "backend/uv.lock", "backend/alembic.ini", "backend/.dockerignore", "compose.test.yaml", "scripts/run-isolated-tests.py"):
        files[name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    return dict(sorted(files.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="new evidence directory (must not exist)")
    parser.add_argument("--source-ref", help="test this immutable commit; ignore in-progress working files")
    args = parser.parse_args()
    recover_expired()
    if subprocess.check_output(['docker','ps','-aq','--filter','label=roamsync.temporary'],text=True).strip():
        raise RuntimeError('Finish and clean the active temporary environment before starting tests')
    ref=resolve_ref(args.source_ref) if args.source_ref else None
    project = "roamsync-test-" + uuid.uuid4().hex[:12]
    out = (args.output or ROOT / "artifacts" / project).resolve()
    out.mkdir(parents=True, exist_ok=False)
    empty_env = out / "empty.env"
    empty_env.write_text("# Deliberately empty; no official environment is loaded.\n")
    compose_file=ROOT/'compose.test.yaml'
    if ref:
        compose_file=out/'compose.test.yaml'
        compose_file.write_bytes(blob(ref,'compose.test.yaml'))
    compose = ["docker", "compose", "--project-directory", str(ROOT), "--env-file", str(empty_env), "-p", project, "-f", str(compose_file)]
    evidence = {"project": project, "started_at": datetime.now(timezone.utc).isoformat(), "source_mode":"git_ref" if ref else "working_tree", "git_head": ref or subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(), "source_files": source_hash(ref), "stages": []}

    def run(stage, command, *, required=True):
        started = time.monotonic()
        with (out / (stage + ".log")).open("wb") as log:
            result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
        evidence["stages"].append({"stage": stage, "exit_code": result.returncode, "seconds": round(time.monotonic() - started, 3)})
        (out / "run.json").write_text(json.dumps(evidence, indent=2))
        print(f"{stage}: exit={result.returncode}, {evidence['stages'][-1]['seconds']}s", flush=True)
        if required and result.returncode:
            raise RuntimeError(f"{stage} failed; see {out / (stage + '.log')}")
        return result.returncode

    # Validate the actual Compose configuration before creating any resource.
    config = json.loads(subprocess.check_output(compose + ["config", "--format", "json"], cwd=ROOT, text=True))
    if set(config["services"]) != {"postgres-test", "api-test"} or config.get("volumes"):
        raise RuntimeError("test configuration must contain only isolated test services and no persistent volumes")
    postgres = config["services"]["postgres-test"]
    if postgres.get("ports") or postgres.get("volumes") or not postgres.get("tmpfs"):
        raise RuntimeError("test Postgres must have tmpfs data and no host port or volume mounts")
    if any(service.get("container_name") for service in config["services"].values()):
        raise RuntimeError("test services must use unique project-scoped container names")
    if any(service.get("ports") or service.get("volumes") for service in config["services"].values()):
        raise RuntimeError("test services cannot mount host data or publish ports")
    if any(network.get("external") for network in config.get("networks", {}).values()):
        raise RuntimeError("test services cannot join external networks")
    expected_env = {"APP_ENV": "test", "DATABASE_URL": "postgresql+psycopg://roamsync_test:roamsync_test_password@postgres-test:5432/roamsync_test", "LANGGRAPH_DATABASE_URL": "postgresql://roamsync_test:roamsync_test_password@postgres-test:5432/roamsync_test"}
    if any(config["services"]["api-test"]["environment"].get(key) != value for key, value in expected_env.items()):
        raise RuntimeError("test API and migrations must use the project-local test Postgres")
    if subprocess.check_output(compose + ["ps", "--all", "--quiet"], text=True).strip():
        raise RuntimeError("refusing to reuse existing test resources")
    failed = False
    lease={'project':project,'expires_at':(datetime.now(timezone.utc)+timedelta(hours=2)).isoformat(),'resources_removed':False}
    LEASE.parent.mkdir(parents=True,exist_ok=True)
    LEASE.write_text(json.dumps(lease,indent=2))
    try:
        if ref:
            started=time.monotonic()
            with (out/'build.log').open('wb') as log:
                result=git_build(ref,'backend',project+'-api-test',target='test',log=log)
            evidence['stages'].append({'stage':'build','exit_code':result.returncode,'seconds':round(time.monotonic()-started,3)})
            if result.returncode:raise RuntimeError('Git-ref test build failed')
        else:run("build", compose + ["build", "api-test"])
        evidence["test_image"] = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", project + "-api-test"], text=True).strip()
        lease['test_image']=evidence['test_image']
        LEASE.write_text(json.dumps(lease,indent=2))
        run("postgres", compose + ["up", "-d", "--wait", "postgres-test"])
        for database in ("roamsync_test_write_protection", "promotion_test"):
            run("create-" + database, compose + ["exec", "-T", "postgres-test", "psql", "-U", "roamsync_test", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", f"CREATE DATABASE {database}"])
        base = compose + ["run", "--rm", "-T", "--volume", out.as_posix() + ":/evidence"]
        target = "postgres-test:5432/roamsync_test_write_protection"
        preflight = "uv run --no-sync python tests/_database_safety.py && uv run --no-sync alembic upgrade head && "
        main_exit = run("backend-main", base + ["-e", "ROAMSYNC_AGENT_B_POSTGRES=1", "-e", "DATABASE_URL=postgresql+psycopg://roamsync_test:roamsync_test_password@" + target, "-e", "LANGGRAPH_DATABASE_URL=postgresql://roamsync_test:roamsync_test_password@" + target, "api-test", "sh", "-c", preflight + "uv run --no-sync pytest --ignore=tests/test_draft_promotion.py --ignore=tests/test_place_content_postgres.py --junitxml=/evidence/backend-main.xml --durations=10"], required=False)
        dedicated_exit = run("backend-dedicated", base + ["-e", "PROMOTION_TEST_DATABASE_URL=postgresql+psycopg://roamsync_test:roamsync_test_password@postgres-test:5432/promotion_test", "api-test", "sh", "-c", preflight + "uv run --no-sync pytest tests/test_draft_promotion.py tests/test_place_content_postgres.py --junitxml=/evidence/backend-dedicated.xml --durations=10"], required=False)
        failed = bool(main_exit or dedicated_exit)
    finally:
        run("cleanup", compose + ["down", "--remove-orphans", "--rmi", "local"], required=False)
        remaining = subprocess.check_output(compose + ["ps", "--all", "--quiet"], text=True).strip()
        image=evidence.get('test_image')
        def exists(kind,identity):
            return subprocess.run(['docker',kind,'inspect',identity],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
        if image and exists('image',image):
            run('cleanup-image',['docker','image','rm',image],required=False)
        evidence['test_image_removed']=not image or not exists('image',image)
        evidence['test_network_removed']=not exists('network',project+'_default')
        evidence["resources_removed"] = not remaining and evidence['test_image_removed'] and evidence['test_network_removed']
        lease['resources_removed']=evidence['resources_removed']
        lease['test_image']=evidence.get('test_image')
        LEASE.write_text(json.dumps(lease,indent=2))
        after = source_hash(ref)
        evidence["source_unchanged_during_run"] = after == evidence["source_files"]
        evidence["passed"] = not failed and evidence['resources_removed'] and after == evidence["source_files"] and all(s["exit_code"] == 0 for s in evidence["stages"])
        (out / "run.json").write_text(json.dumps(evidence, indent=2))
    print(f"Evidence: {out}")
    return 0 if evidence["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
