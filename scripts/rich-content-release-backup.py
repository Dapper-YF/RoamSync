"""Read-only formal DB/runtime fingerprints; no business mutation or restore."""
import json,subprocess,sys
from pathlib import Path
OUT=Path('E:/Study/RoamSync-backups/rich-content-release-20261031');OUT.mkdir(exist_ok=True)
mode=sys.argv[1] if len(sys.argv)>1 else 'before'
if mode=='before':
    rows=[]
    for c in ['roamsync-api','roamsync-web']:
        r=json.loads(subprocess.check_output(['docker','inspect',c]))[0]
        rows.append({'container':c,'image':r['Image'],'tag':c+':02e0d8bb73c1','source_ref':'02e0d8bb73c120ca24b1978f5c0a7e1cc3a2a1d6'})
        subprocess.run(['docker','image','tag',r['Image'],rows[-1]['tag']],check=True)
    (OUT/'previous-images.json').write_text(json.dumps(rows,indent=2))
container='roamsync-rich-test' if mode=='restore' else 'roamsync-postgres'
r=json.loads(subprocess.check_output(['docker','inspect',container]))[0]
e=dict(v.split('=',1) for v in r['Config']['Env'])
if mode=='restore':e.update(POSTGRES_USER='test',POSTGRES_DB='roamsync_release_restore_test')
if mode=='before':
    with (OUT/'formal.dump').open('wb') as f:
        subprocess.run(['docker','exec','roamsync-postgres','pg_dump','-U',e['POSTGRES_USER'],'-d',e['POSTGRES_DB'],'-Fc'],stdout=f,check=True)
sql="""SELECT format('SELECT json_build_object(''table'', %L, ''count'', count(*), ''sha'', md5(coalesce(string_agg(row_to_json(t)::text,E''\\n'' order by row_to_json(t)::text),''''))) FROM public.%I t', tablename, tablename) FROM pg_tables WHERE schemaname='public' ORDER BY tablename
\\gexec
"""
raw=subprocess.check_output(['docker','exec','-i',container,'psql','-U',e['POSTGRES_USER'],'-d',e['POSTGRES_DB'],'-At'],input=sql.encode())
tables={x['table']:{k:v for k,v in x.items() if k!='table'} for x in map(json.loads,raw.decode().splitlines())}
(OUT/f'tables-{mode}.json').write_text(json.dumps(tables,indent=2))
if mode in {'after','restore'}:
    before=json.loads((OUT/'tables-before.json').read_text())
    changed=[k for k in before if before[k]!=tables.get(k)]
    print('Changed tables:',changed)
    # Live chat may update read caches; the already-running Worker also records
    # proactive check state. Keep these differences visible, protect all travel
    # content/candidates/preferences and reject any other unexpected mutation.
    operational={'assistant_sessions','v2_content_places','proactive_checks','proactive_trip_states'} if mode=='after' else set()
    (OUT/f'changes-{mode}.json').write_text(json.dumps({'changed_tables':changed,'unexpected':[k for k in changed if k not in operational]},indent=2))
    if any(k not in operational for k in changed):raise SystemExit(1)
print('Saved runtime/DB backup evidence:',mode)
