"""Read-only old-runtime compatibility check in the existing marked rehearsal.

No new database, host port, migration or formal environment is used. The current
Worker is paused and restored in finally. The old API really starts; old Worker
modules/configuration/ORM are read only. This does NOT certify its claim loop or
planning execution. Run only after all interactive rehearsal writes have ended.

--images-manifest can select a same-source compatible API/Web pair. Default is
still the original previous-images.json, never an implicit replacement. Keep
the f116 exported runtime archives: its strict DTO cannot read new Stage6 Run
metadata, so it is not a complete rollback after new data has been written.
"""
import argparse
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import uuid
from urllib.parse import urlsplit

from git_source import ROOT

PG = 'roamsync-rehearsal-postgres'
API = 'roamsync-rehearsal-api'
WORKER = 'roamsync-rehearsal-worker'
NETWORK = 'roamsync-repair-rehearsal'
MARKER = 'release-rehearsal'
CHECK_MARKER = 'rollback-rehearsal'

# Executed only inside the recorded previous image. No model/provider calls.
PROBE = r'''
import asyncio, json, os, subprocess, time, urllib.request
from sqlalchemy import func, select, text

async def worker_read():
    from app import agent_worker
    from app.database import PlanningRun, engine, session_factory
    assert callable(agent_worker.main) and callable(agent_worker.claim_next_run)
    settings = agent_worker.get_settings()
    assert settings.agent_poll_seconds > 0 and settings.agent_worker_concurrency > 0
    async with session_factory() as session:
        assert (await session.execute(text('SHOW transaction_read_only'))).scalar_one() == 'on'
        count = await session.scalar(select(func.count()).select_from(PlanningRun))
        active = await session.scalar(select(func.count()).select_from(PlanningRun).where(
            PlanningRun.status.in_(('queued', 'researching', 'planning', 'validating'))))
        assert active == 0
        await session.execute(select(PlanningRun).limit(1))
        from app.schemas import PlanningRunResponse
        from pydantic import ValidationError
        validation=[]
        for run in (await session.scalars(select(PlanningRun))).all():
            try: PlanningRunResponse.model_validate(run)
            except ValidationError as exc:
                validation.extend({'field':'.'.join(map(str,e['loc'])),'type':e['type']} for e in exc.errors(include_input=False,include_context=False,include_url=False))
    await engine.dispose()
    return {'module_config_orm_read': True, 'read_only_confirmed': True,
            'planning_run_count': count, 'claim_loop_executed': False, 'response_validation':validation}

report = {'passed': False, 'scope': 'old API startup and read-only GET; old Worker module/config/ORM only'}
process = None
try:
    report['worker'] = asyncio.run(worker_read())
    process = subprocess.Popen(['uv', 'run', '--no-sync', 'uvicorn', 'app.main:app',
        '--host', '127.0.0.1', '--port', '8000'], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for _ in range(60):
        if process.poll() is not None: raise RuntimeError('old_api_exited')
        try:
            with urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=1) as response:
                if response.status == 200: break
        except Exception: time.sleep(.5)
    else: raise RuntimeError('old_api_not_ready')
    trip_id = os.environ['ROLLBACK_REHEARSAL_TRIP_ID']
    paths = ['/api/v1/trips', '/api/v1/trips/' + trip_id,
             '/api/v1/trips/' + trip_id + '/days', '/api/v1/trips/' + trip_id + '/budget',
             '/api/v1/trips/' + trip_id + '/planning-runs']
    checks = []
    report['checks'] = checks
    for path in paths:
        report['current_endpoint'] = path.rsplit(trip_id, 1)[-1] if trip_id in path else path
        request = urllib.request.Request('http://127.0.0.1:8000' + path,
            headers={'X-RoamSync-Access': os.environ['ROAMSYNC_INTEGRATION_TOKEN']})
        with urllib.request.urlopen(request, timeout=10) as response:
            value = json.load(response)
            check = {'endpoint': path.rsplit(trip_id, 1)[-1] if trip_id in path else path,
                     'status': response.status}
            if path.endswith('/days'):
                check['days'] = len(value)
                check['activities'] = sum(len(day.get('activities', [])) for day in value)
            elif path.endswith(trip_id): check['trip_version'] = value['version']
            checks.append(check)
    report.update(checks=checks, passed=not report['worker']['response_validation'])
except Exception as exc:
    report['error_type'] = type(exc).__name__
    if isinstance(exc, urllib.error.HTTPError): report['http_status'] = exc.code
finally:
    if process is not None:
        process.terminate()
        try: process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill(); process.wait(timeout=5)
        if process.stderr:
            import re
            trace=process.stderr.read().decode(errors='replace')
            report['api_exception_classes']=list(dict.fromkeys(re.findall(r'^([A-Za-z_][\w.]*(?:Error|Exception)):',trace,re.M)))
            report['validation_fields']=re.findall(r"'loc': (\([^\n]{1,150}?\)), 'msg':",trace)
print(json.dumps(report), flush=True)
raise SystemExit(0 if report['passed'] else 1)
'''


def command(*args, **kwargs):
    return subprocess.check_output(['docker', *args], stderr=subprocess.PIPE, **kwargs)


def inspect(kind, name):
    return json.loads(command(kind, 'inspect', name))[0]


def sql(query):
    return command('exec', PG, 'psql', '-X', '-U', 'roamsync_test', '-d', 'roamsync_test',
                   '-At', '-v', 'ON_ERROR_STOP=1', '-c', query).decode().strip()


def snapshot():
    tables = sql("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename").splitlines()
    result = {}
    for table in tables:
        if not re.fullmatch('[a-z_][a-z0-9_]*', table): raise RuntimeError('unexpected table')
        result[table] = sql("SELECT count(*)::text || ':' || md5(coalesce(string_agg(row_to_json(t)::text,"
            "E'\\n' ORDER BY row_to_json(t)::text),'')) FROM public.\"" + table + '" t')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trip-id', required=True, type=uuid.UUID)
    parser.add_argument('--backup', type=Path, default=Path('E:/Study/RoamSync-deployment-backups/product-repair-stage1'))
    parser.add_argument('--images-manifest', type=Path, help='Explicit same-source API/Web image pair')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if ROOT.resolve() != Path('E:/Study/RoamSync').resolve(): raise RuntimeError('official source required')
    if args.output.exists(): raise RuntimeError('evidence must not be overwritten')
    original_manifest=(args.backup/'previous-images.json').resolve()
    manifest=(args.images_manifest or original_manifest).resolve(strict=True)
    manifest_bytes=manifest.read_bytes()
    rows=json.loads(manifest_bytes)
    if (not isinstance(rows,list) or len(rows)!=2 or any(not isinstance(row,dict) for row in rows)
        or {row.get('container') for row in rows}!={'roamsync-api','roamsync-web'}):
        raise RuntimeError('Manifest must contain exactly one API and one Web image')
    for row in rows:
        if not isinstance(row.get('tag'),str) or not re.fullmatch('sha256:[0-9a-f]{64}',row.get('image','')):
            raise RuntimeError('Invalid recorded image identity')
    source_ref=None
    if manifest!=original_manifest:
        refs={row.get('source_ref') for row in rows}
        if len(refs)!=1 or not isinstance(next(iter(refs)),str) or not re.fullmatch('[0-9a-f]{40}',next(iter(refs))):
            raise RuntimeError('Explicit compatible images must share one full source_ref')
        source_ref=next(iter(refs))
        if any(row['tag']!=row['container']+':'+source_ref[:12] for row in rows):
            raise RuntimeError('Compatible image tags must match their recorded source_ref')
    previous = next(row for row in rows if row['container'] == 'roamsync-api')
    record = {'started_at': datetime.now(UTC).isoformat(), 'passed': False,
              'scope': 'same rehearsal DB; old API reads and Worker module/config/ORM only',
              'limitations': ['Worker claim loop and planning execution are not tested'],
              'images_manifest':str(manifest),'manifest_sha256':hashlib.sha256(manifest_bytes).hexdigest(),
              'source_ref':source_ref,'image_pair':{row['container']:row['image'] for row in rows},
              'image': previous['image'], 'container_removed': False, 'worker_restored': False}
    container_id = None
    paused_here = False
    worker_id = None
    before = None
    try:
        info = {name: inspect('container', name) for name in (PG, API, WORKER)}
        for name, item in info.items():
            if item['Config']['Labels'].get('roamsync.temporary') != MARKER or not item['State']['Running']:
                raise RuntimeError('expected active marked rehearsal')
            if NETWORK not in item['NetworkSettings']['Networks']: raise RuntimeError('unexpected network')
        mounts = info[PG].get('Mounts', [])
        tmpfs = info[PG].get('HostConfig', {}).get('Tmpfs', {})
        if any(m['Type'] in ('volume', 'bind') for m in mounts) or not (
                '/var/lib/postgresql/data' in tmpfs or any(
                    m['Type'] == 'tmpfs' and m['Destination'] == '/var/lib/postgresql/data' for m in mounts)):
            raise RuntimeError('rehearsal DB must use tmpfs without persistent mounts')
        if 'postgres' not in (info[PG]['NetworkSettings']['Networks'][NETWORK].get('Aliases') or []):
            raise RuntimeError('unexpected rehearsal database alias')
        if inspect('network', NETWORK).get('Labels', {}).get('roamsync.temporary') != MARKER:
            raise RuntimeError('unexpected network owner')
        for row in rows:
            if inspect('image', row['tag'])['Id'] != row['image']:
                raise RuntimeError('recorded rollback tag changed')
        env = dict(value.split('=', 1) for value in info[API]['Config']['Env'])
        for key in ('DATABASE_URL', 'LANGGRAPH_DATABASE_URL'):
            parsed = urlsplit(env[key])
            if parsed.hostname != 'postgres' or parsed.path != '/roamsync_test':
                raise RuntimeError('unexpected database target')
        if env.get('ROAMSYNC_INTEGRATION_OWNER') != 'repair-acceptance':
            raise RuntimeError('unexpected rehearsal owner')
        worker_id = info[WORKER]['Id']
        if not info[WORKER]['State'].get('Paused'):
            command('pause', worker_id); paused_here = True
        active = int(sql("SELECT count(*) FROM planning_runs WHERE status IN ('queued','researching','planning','validating')"))
        if active: raise RuntimeError('finish active planning runs before compatibility check')
        if sql("SELECT count(*) FROM trips WHERE id='" + str(args.trip_id) + "'") != '1':
            raise RuntimeError('synthetic trip does not exist')
        before = snapshot()
        env.update(PGOPTIONS='-c default_transaction_read_only=on', PYTHONDONTWRITEBYTECODE='1',
                   UV_NO_CACHE='1', ROLLBACK_REHEARSAL_TRIP_ID=str(args.trip_id))
        name = 'roamsync-rollback-rehearsal-' + uuid.uuid4().hex[:12]
        env_args = [argument for key, value in env.items() for argument in ('--env', key + '=' + value)]
        container_id = command('create', '--name', name, '--label', 'roamsync.temporary=' + CHECK_MARKER,
            '--network', NETWORK, '--entrypoint', 'python', *env_args,
            previous['image'], '-u', '-c', PROBE).decode().strip()
        result = subprocess.run(['docker', 'start', '-a', container_id], capture_output=True, timeout=150)
        try: record['probe'] = json.loads(result.stdout.decode().splitlines()[-1])
        except (ValueError, IndexError): record['probe'] = {'passed': False, 'error_type': 'invalid_probe_output'}
        record['probe_exit'] = result.returncode
    except Exception as exc:
        # Never persist subprocess arguments, stderr, credentials or API bodies.
        record['error_type'] = type(exc).__name__
    finally:
        if container_id:
            try:
                item = inspect('container', container_id)
                if item['Config']['Labels'].get('roamsync.temporary') != CHECK_MARKER:
                    raise RuntimeError('unexpected cleanup target')
                command('rm', '-f', container_id)
                record['container_removed'] = subprocess.run(['docker', 'container', 'inspect', container_id],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0
            except Exception as exc: record['cleanup_error_type'] = type(exc).__name__
        else: record['container_removed'] = True
        if before is not None:
            try:
                after = snapshot()
                record['changed_tables'] = sorted(table for table in set(before) | set(after) if before.get(table) != after.get(table))
                record['before_table_hashes'] = before
                record['tables_unchanged'] = not record['changed_tables']
            except Exception as exc: record['snapshot_error_type'] = type(exc).__name__
        if worker_id:
            try:
                if paused_here: command('unpause', worker_id)
                state = inspect('container', worker_id)['State']
                record['worker_restored'] = state['Running'] and state.get('Paused', False) == (not paused_here)
            except Exception as exc: record['worker_restore_error_type'] = type(exc).__name__
        record['passed'] = (not record.get('error_type') and record.get('probe', {}).get('passed', False)
            and record.get('probe_exit') == 0 and record.get('tables_unchanged', False)
            and record['container_removed'] and record['worker_restored'])
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(record, indent=2))
    print(json.dumps({key: record[key] for key in ('passed', 'container_removed', 'worker_restored')}))
    return 0 if record['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
