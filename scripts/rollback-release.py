"""Restore the recorded previous runtime images, preserving all current SQL data.

Do not run old `alembic upgrade head` against an unknown newer additive revision.
The old API command only starts the compatible application. This never restores
a database dump or changes volumes, credentials, networks or source directories.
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
args=parser.parse_args()
if ROOT.resolve()!=Path('E:/Study/RoamSync').resolve():raise RuntimeError('Official source required')
rows=json.loads((args.backup/'previous-images.json').read_text())
images={row['container']:row for row in rows}
for row in rows:
    actual=subprocess.check_output(['docker','image','inspect','--format','{{.Id}}',row['tag']],text=True).strip()
    if actual!=row['image']:raise RuntimeError('Rollback image identity differs from backup record')
api,web=images['roamsync-api']['tag'],images['roamsync-web']['tag']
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
print('Previous runtime images restored; current database retained.')
