"""Data-only, review-pinned onboarding for receipt-cli-v1. Never runs a model."""
import argparse
import hashlib
import json
import os
import re
import runpy
import stat
import subprocess
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SHA=re.compile('[0-9a-f]{64}')
HELPER='1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3'
def dig(b):return hashlib.sha256(b).hexdigest()
class Unsupported(Exception):pass

def require(x,why):
    if not x:raise Unsupported(why)
def bounded(root,name,maximum):
    # Only known filenames; an open fd and no final symlink prevent retargeting after inspection.
    if name not in {'manifest.json','candidate.py','database.py'}:raise Unsupported('unsupported file')
    d=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=d)
        with os.fdopen(fd,'rb') as f:
            st=os.fstat(f.fileno())
            require(stat.S_ISREG(st.st_mode) and 0<st.st_size<=maximum,'file is not a bounded regular file')
            v=f.read(maximum+1)
            require(len(v)==st.st_size,'file changed while reading')
            return v
    finally:os.close(d)
def strict_json(data):
    def unique(items):
        d={}
        for k,v in items:
            require(k not in d,'duplicate JSON key');d[k]=v
        return d
    return json.loads(data,object_pairs_hook=unique)
def load(bundle, reviewed_digest):
    require(isinstance(reviewed_digest,str) and SHA.fullmatch(reviewed_digest),'reviewed manifest SHA-256 required')
    m=bounded(bundle,'manifest.json',4096)
    require(dig(m)==reviewed_digest,'manifest differs from separately reviewed digest')
    doc=strict_json(m)
    require(isinstance(doc,dict) and set(doc)=={'version','protocol','label','workerSha256','helperSha256'},'unsupported manifest fields')
    require(type(doc['version']) is int and doc['version']==1 and doc['protocol']=='sqlite-receipt-cli-v1','unsupported protocol')
    label=doc['label']
    require(isinstance(label,str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}',label),'invalid label')
    worker=bounded(bundle,'candidate.py',65536);helper=bounded(bundle,'database.py',65536)
    require(dig(worker)==doc['workerSha256'],'worker bytes differ from the approved manifest')
    require(dig(helper)==doc['helperSha256']==HELPER,'unsupported helper identity')
    return label,worker,helper
def run(bundle, digest, *, probe=None):
    result={'transport':'none','providerRequests':0,'mergeAuthority':False,'sonar':'not run'}
    try:label,worker,helper=load(bundle,digest)
    except (OSError,ValueError,TypeError,Unsupported) as e:
        return {**result,'decision':'UNSUPPORTED','reason':str(e) if isinstance(e,Unsupported) else 'invalid bundle or unreadable input'}
    result.update(label=label,manifestSha256=digest,workerSha256=dig(worker),helperSha256=dig(helper))
    # Dependency injection exists only for the no-spawn unit test. CLI uses the fixed verifier.
    check=probe or runpy.run_path(str(ROOT/'bench/isolation-probe.py'))['probe']
    try:isolation=check()
    except (OSError,ValueError,subprocess.SubprocessError):isolation={'ok':False,'reason':'isolation probe could not complete'}
    if isolation.get('ok') is not True or isolation.get('network_namespace_distinct') is not True:
        return {**result,'decision':'HOLD','reason':isolation.get('reason') or 'sandbox not independently verified','workerExecuted':False}
    try:
        with tempfile.TemporaryDirectory(prefix='cp-approved-copy-') as tmp:
            t=Path(tmp);f=t/'candidate.py';f.write_bytes(worker)
            # Existing verifier mounts only the pinned helper and this captured worker inside Bubblewrap.
            c=subprocess.run(['/usr/bin/python3','-IB',str(ROOT/'bench/verify.py'),str(f),'--sandbox'],
                cwd=ROOT,timeout=130,capture_output=True,text=True,env={'PATH':'/usr/bin:/bin','HOME':tmp,'TMPDIR':tmp,'LC_ALL':'C.UTF-8'})
        if c.returncode!=0:raise RuntimeError('sandboxed verifier did not complete')
        v=json.loads(c.stdout)
        if not isinstance(v,dict) or type(v.get('ok')) is not bool:raise RuntimeError('malformed verifier result')
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
        return {**result,'decision':'HOLD','reason':'independent verifier inconclusive','workerExecution':'uncertain'}
    ok=v['ok'] is True and type(v.get('completed')) is list and len(v['completed'])==36
    return {**result,'decision':'COMPATIBLE_UNDER_TEST' if ok else 'HOLD',
      'workerExecuted':True,'isolation':'independently verified network namespace',
      'result':v,'privateReviewOnly':True}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('bundle',type=Path);p.add_argument('--reviewed-sha256',required=True)
    a=p.parse_args(); print(json.dumps(run(a.bundle,a.reviewed_sha256),indent=2))
if __name__=='__main__':main()
