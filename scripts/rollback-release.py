"""Restore the recorded previous runtime images, preserving all current SQL data.

Do not run old `alembic upgrade head` against an unknown newer additive revision.
The old API command only starts the compatible application. This never restores
a database dump or changes volumes, credentials, networks or source directories.

--images-manifest explicitly selects a compatible rollback pair. Omission keeps
the original previous-images.json; it never silently substitutes another build.
The archived f116 runtime is NOT a complete rollback after newer Stage6 Run JSON
has been written. Preserve its tar files, but select the rehearsed compatible
manifest for those databases; do not delete or downgrade stored Run fields.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import urllib.request
from git_source import ROOT

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--backup',type=Path,default=Path('E:/Study/RoamSync-deployment-backups/product-repair-stage1'))
parser.add_argument('--images-manifest',type=Path,help='Explicit API/Web image pair; default is the original previous-images.json')
args=parser.parse_args()
if ROOT.resolve()!=Path('E:/Study/RoamSync').resolve():raise RuntimeError('Official source required')
original_manifest=(args.backup/'previous-images.json').resolve()
manifest=(args.images_manifest or original_manifest).resolve(strict=True)
rows=json.loads(manifest.read_text())
if (not isinstance(rows,list) or len(rows)!=2 or any(not isinstance(row,dict) for row in rows)
    or {row.get('container') for row in rows}!={'roamsync-api','roamsync-web'}):
    raise RuntimeError('Manifest must contain exactly one API and one Web image')
images={row['container']:row for row in rows}
for row in rows:
    if not isinstance(row.get('tag'),str) or not re.fullmatch('sha256:[0-9a-f]{64}',row.get('image','')):
        raise RuntimeError('Invalid rollback image record')
if manifest!=original_manifest:
    refs={row.get('source_ref') for row in rows}
    if len(refs)!=1 or not isinstance(next(iter(refs)),str) or not re.fullmatch('[0-9a-f]{40}',next(iter(refs))):
        raise RuntimeError('Explicit compatible images must share one full source_ref')
    source_ref=next(iter(refs))
    if any(row['tag']!=row['container']+':'+source_ref[:12] for row in rows):
        raise RuntimeError('Compatible image tags must match their recorded source_ref')
for row in rows:
    actual=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',row['tag']],text=True).strip()
    if actual!=row['image']:raise RuntimeError('Rollback image identity differs from backup record')
api,web=images['roamsync-api']['image'],images['roamsync-web']['image']
override={'services':{
    'api':{'image':api,'pull_policy':'never','command':['uv','run','--no-sync','uvicorn','app.main:app','--host','0.0.0.0','--port','8000']},
    'agent-worker':{'image':api,'pull_policy':'never'},
    'agent-checkpoint-init':{'image':api,'pull_policy':'never'},
    'web':{'image':web,'pull_policy':'never'}}}
path=args.backup/'rollback.compose.json'
path.write_text(json.dumps(override,indent=2))
command=['docker','compose','--project-directory',str(ROOT),'--env-file',str(ROOT/'.env'),'-p','roamsync',
    '-f',str(ROOT/'compose.yaml'),'-f',str(path)]
# Match the forward launcher: inherited test/terminal values must not override
# the official .env during rollback. Read only key names; never log values.
compose_env=os.environ.copy()
for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines():
    match=re.match(r'^\s*([A-Za-z_][A-Za-z0-9_]*)=',line)
    if match:compose_env.pop(match.group(1),None)
subprocess.run(command+['config','--quiet'],check=True,env=compose_env)
subprocess.run(command+['up','-d','--no-build','--wait','--wait-timeout','180'],check=True,env=compose_env)
for url in ('http://127.0.0.1:8000/health/ready','http://127.0.0.1:3000/healthz'):
    with urllib.request.urlopen(url,timeout=10) as response:
        if response.status!=200:raise RuntimeError('Rollback readiness failed')
for name in ('roamsync-api','roamsync-agent-worker-1','roamsync-web'):
    actual=subprocess.check_output(['docker','inspect','--format','{{.Image}}',name],text=True).strip()
    expected=images['roamsync-web' if name=='roamsync-web' else 'roamsync-api']['image']
    if actual!=expected:raise RuntimeError('Rollback runtime identity mismatch')
print('Explicitly recorded runtime images restored; current database retained.')
