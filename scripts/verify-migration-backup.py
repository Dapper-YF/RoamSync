"""Verify additive migration on the formal backup inside the existing rehearsal.

Only hashes/counts leave SQL. Never accesses or restores the running formal DB.
The temporary database is dropped on success or failure, in the same tmpfs server.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
from git_source import ROOT,resolve_ref

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-ref',required=True)
parser.add_argument('--backup',type=Path,default=Path('E:/Study/RoamSync-deployment-backups/product-repair-stage1/database-before.dump'))
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
ref=resolve_ref(args.source_ref)
if args.output.exists():raise RuntimeError('Evidence must not be overwritten')
pg='roamsync-rehearsal-postgres';db='migration_test'
info=json.loads(subprocess.check_output(['docker','inspect',pg]))[0]
if info['Config']['Labels'].get('roamsync.temporary')!='release-rehearsal' or any(m['Type']=='volume' for m in info.get('Mounts',[])):
    raise RuntimeError('Expected the disposable rehearsal tmpfs database')
def sql(query,database=db):
    return subprocess.check_output(['docker','exec',pg,'psql','-U','roamsync_test','-d',database,'-v','ON_ERROR_STOP=1','-At','-c',query],stderr=subprocess.PIPE,text=True).strip()
def snapshot(tables):
    values={}
    for name in tables:
        if not re.fullmatch('[a-z_][a-z0-9_]*',name):raise RuntimeError('Unexpected table identifier')
        values[name]=sql(f'SELECT count(*)::text || \':\' || md5(coalesce(string_agg(row_to_json(t)::text,\'\' ORDER BY row_to_json(t)::text),\'\')) FROM public."{name}" t')
    return values
record={'source_ref':ref,'backup_bytes':args.backup.stat().st_size,'passed':False,'database_removed':False}
created=False
try:
    sql('CREATE DATABASE migration_test',database='postgres');created=True
    with args.backup.open('rb') as dump:
        subprocess.run(['docker','exec','-i',pg,'pg_restore','-U','roamsync_test','-d',db,'--no-owner','--no-acl','--exit-on-error'],stdin=dump,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    tables=sql("SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version' ORDER BY tablename").splitlines()
    before=snapshot(tables)
    record['before_revision']=sql('SELECT version_num FROM alembic_version')
    command=['docker','run','--rm','--label','roamsync.temporary=release-rehearsal','--network','roamsync-repair-rehearsal',
        '-e','APP_ENV=test','-e','ROAMSYNC_LOCAL_PRODUCT=0','-e','DATABASE_URL=postgresql+psycopg://roamsync_test:roamsync_test_password@postgres:5432/'+db,
        'roamsync-api:'+ref[:12],'uv','run','--no-sync','alembic','upgrade','head']
    result=subprocess.run(command,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.with_suffix('.migration.log').write_bytes(result.stdout)
    if result.returncode:raise RuntimeError('Backup migration failed')
    after=snapshot(tables)
    record.update(after_revision=sql('SELECT version_num FROM alembic_version'),business_table_hashes=before,
        changed_business_tables=[name for name in tables if before[name]!=after[name]])
    record['new_proactive_rows']={name:int(sql('SELECT count(*) FROM '+name)) for name in ('proactive_trip_states','proactive_checks','trip_updates')}
    record['passed']=not record['changed_business_tables'] and not any(record['new_proactive_rows'].values())
finally:
    if created:sql('DROP DATABASE migration_test WITH (FORCE)',database='postgres');record['database_removed']=True
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(record,indent=2))
print('Backup migration PASS' if record['passed'] else 'Backup migration FAIL')
raise SystemExit(0 if record['passed'] and record['database_removed'] else 1)
