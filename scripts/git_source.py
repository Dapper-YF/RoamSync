"""Immutable Git inputs without another checkout or source directory copy."""
import io
from pathlib import Path
import subprocess
import tarfile

ROOT=Path(__file__).resolve().parents[1]


def resolve_ref(ref):
    return subprocess.check_output(['git','rev-parse','--verify',ref+'^{commit}'],cwd=ROOT,text=True).strip()


def blob(ref,path):
    return subprocess.check_output(['git','show',ref+':'+path],cwd=ROOT)


def archive(ref,folder):
    return subprocess.check_output(['git','archive',ref+':'+folder],cwd=ROOT)


def files(ref,folder):
    with tarfile.open(fileobj=io.BytesIO(archive(ref,folder))) as source:
        return {entry.name:source.extractfile(entry).read() for entry in source.getmembers() if entry.isfile()}


def build(ref,folder,tag,*,target=None,log=None,build_args=None):
    command=['docker','build',*(['--target',target] if target else []),
        *[argument for key,value in (build_args or {}).items() for argument in ['--build-arg',key+'='+str(value)]],'-t',tag,'-']
    return subprocess.run(command,cwd=ROOT,input=archive(ref,folder),stdout=log,stderr=subprocess.STDOUT)
