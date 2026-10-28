"""Build a committed release directly from Git archives, never the dirty tree."""
import argparse
import json
import subprocess
from pathlib import Path
from git_source import ROOT,resolve_ref,build

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-ref',required=True)
parser.add_argument('--component',choices=['backend','web','all'],default='all')
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--skip-tests',action='store_true',help='User-directed release: compile/typecheck only; no automated acceptance claim')
args=parser.parse_args()
ref=resolve_ref(args.source_ref)
args.output.mkdir(parents=True,exist_ok=False)
record={'git_head':ref,'source_mode':'git_ref','tests_requested':not args.skip_tests,'builds':[]}
config=json.loads(subprocess.check_output(['docker','compose','--project-directory',str(ROOT),'--env-file',str(ROOT/'.env'),'-f',str(ROOT/'compose.yaml'),'config','--format','json'],cwd=ROOT))
for folder in (['backend','web'] if args.component=='all' else [args.component]):
    tag='roamsync-'+('api' if folder=='backend' else 'web')+':'+ref[:12]
    with (args.output/(folder+'.log')).open('wb') as log:
        web_args={**config['services']['web']['build'].get('args',{}),
            **({'RUN_TESTS':'false'} if args.skip_tests else {})} if folder=='web' else None
        result=build(ref,folder,tag,target='production',log=log,build_args=web_args)
    record['builds'].append({'component':folder,'tag':tag,'exit_code':result.returncode})
    (args.output/'build.json').write_text(json.dumps(record,indent=2))
    print(folder+': '+str(result.returncode),flush=True)
    if result.returncode:raise SystemExit(result.returncode)
