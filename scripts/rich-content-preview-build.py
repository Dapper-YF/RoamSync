"""Build standalone acceptance UI using official map build settings, without Docker."""
import os,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
env=os.environ.copy();values={}
for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines():
    if '=' in line and not line.lstrip().startswith('#'):
        k,v=line.split('=',1);values[k.strip()]=v.strip().strip('"').strip("'")
env.update(VITE_DISCOVERY_PRODUCT='true',VITE_TRAVEL_CONTENT_CONTRACT='place-content-v1',VITE_ASSISTANT_CONTEXT_CONTRACT='assistant-context-v1',
    VITE_AMAP_WEB_KEY=values.get('AMAP_WEB_KEY',''),VITE_AMAP_SECURITY_CODE=values.get('AMAP_SECURITY_CODE',''))
raise SystemExit(subprocess.run(['pnpm.cmd','build'],cwd=ROOT/'web',env=env).returncode)
