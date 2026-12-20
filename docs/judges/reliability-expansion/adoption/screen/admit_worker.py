"""Data-only, review-pinned onboarding for receipt-cli-v1. Never runs a model."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
import re
import runpy
import stat
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parent
APPROVED_BUNDLE = ROOT.parent / 'bundle'
SHARED = ROOT.parents[1] / 'dispatch-replay' / 'bench' / 'verify_shared.py'
SHA=re.compile('[0-9a-f]{64}')
HELPER='1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3'
def dig(b):return hashlib.sha256(b).hexdigest()
class Unsupported(Exception):pass

def require(x,why):
    if not x:raise Unsupported(why)


@contextmanager
def approved_bundle(requested):
    # The argument selects the exhibit's staging slot. Neither it nor the
    # reviewed digest can designate another tree, even one with identical bytes.
    require(Path(requested).absolute() == APPROVED_BUNDLE, 'unapproved bundle directory')
    uid = os.geteuid()
    for path in (*reversed(APPROVED_BUNDLE.parents), APPROVED_BUNDLE):
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid in (0, uid), 'untrusted bundle path')
        if info.st_mode & 0o022:
            require(path != APPROVED_BUNDLE and info.st_mode & stat.S_ISVTX, 'writable bundle path')
    require(info.st_uid == uid, 'bundle directory not owned by this user')
    directory = os.open(APPROVED_BUNDLE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        require(os.path.samestat(info, os.fstat(directory)), 'bundle directory changed')
        yield directory
    finally:
        os.close(directory)


def bounded(directory, name, maximum):
    require(name in {'manifest.json', 'candidate.py', 'database.py'}, 'unsupported file')
    info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    require(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= maximum,
            'file is not a bounded regular file')
    require(info.st_uid == os.geteuid() and not info.st_mode & 0o022 and info.st_nlink == 1,
            'untrusted bundle file')
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, 'rb') as stream:
        require(os.path.samestat(info, os.fstat(fd)), 'bundle file changed')
        data = stream.read(maximum + 1)
        require(len(data) == info.st_size, 'file changed while reading')
        return data


def strict_json(data):
    def unique(items):
        d={}
        for k,v in items:
            require(k not in d,'duplicate JSON key');d[k]=v
        return d
    return json.loads(data,object_pairs_hook=unique)


def load(bundle, reviewed_digest):
    require(isinstance(reviewed_digest,str) and SHA.fullmatch(reviewed_digest),'reviewed manifest SHA-256 required')
    with approved_bundle(bundle) as directory:
        m=bounded(directory,'manifest.json',4096)
        require(dig(m)==reviewed_digest,'manifest differs from separately reviewed digest')
        doc=strict_json(m)
        require(isinstance(doc,dict) and set(doc)=={'version','protocol','label','workerSha256','helperSha256'},'unsupported manifest fields')
        require(type(doc['version']) is int and doc['version']==1 and doc['protocol']=='sqlite-receipt-cli-v1','unsupported protocol')
        label=doc['label']
        require(isinstance(label,str) and re.fullmatch('[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}',label),'invalid label')
        worker=bounded(directory,'candidate.py',65536);helper=bounded(directory,'database.py',65536)
    require(dig(worker)==doc['workerSha256'],'worker bytes differ from the approved manifest')
    require(dig(helper)==doc['helperSha256']==HELPER,'unsupported helper identity')
    return label,worker,helper


def run(bundle, digest, *, probe=None):
    result={'transport':'none','providerRequests':0,'mergeAuthority':False,'sonar':'not run'}
    try:label,worker,helper=load(bundle,digest)
    except (OSError,ValueError,TypeError,RecursionError,Unsupported) as e:
        return {**result,'decision':'UNSUPPORTED','reason':str(e) if isinstance(e,Unsupported) else 'invalid bundle or unreadable input'}
    result.update(label=label,manifestSha256=digest,workerSha256=dig(worker),helperSha256=dig(helper))
    # Dependency injection exists only for the no-spawn unit test. CLI uses the fixed verifier.
    try:
        check=probe or runpy.run_path(str(ROOT/'bench/isolation-probe.py'))['probe']
        isolation=check()
        if not isinstance(isolation,dict):raise ValueError('invalid probe result')
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError):
        isolation={'ok':False,'reason':'isolation probe could not complete'}
    if isolation.get('ok') is not True or isolation.get('network_namespace_distinct') is not True:
        return {**result,'decision':'HOLD','reason':isolation.get('reason') or 'sandbox not independently verified','workerExecuted':False}
    try:
        support=runpy.run_path(str(SHARED))
        with support['scratch']('cp-approved-copy-') as t:
            f=support['stage'](t,'candidate.py',worker)
            # Existing verifier mounts only the pinned helper and this captured worker inside Bubblewrap.
            c=subprocess.run(['/usr/bin/python3','-IB',str(ROOT/'bench/verify.py'),str(f),'--sandbox'],
                cwd=ROOT,timeout=130,capture_output=True,text=True,env={'PATH':'/usr/bin:/bin','HOME':str(t),'TMPDIR':str(t),'LC_ALL':'C.UTF-8'})
        if c.returncode!=0:raise RuntimeError('sandboxed verifier did not complete')
        v=json.loads(c.stdout)
        if not isinstance(v,dict) or type(v.get('ok')) is not bool:raise RuntimeError('malformed verifier result')
    except (OSError,ValueError,KeyError,RuntimeError,subprocess.SubprocessError):
        return {**result,'decision':'HOLD','reason':'independent verifier inconclusive','workerExecution':'uncertain'}
    ok=v['ok'] is True and type(v.get('completed')) is list and len(v['completed'])==36
    return {**result,'decision':'COMPATIBLE_UNDER_TEST' if ok else 'HOLD',
      'workerExecuted':True,'isolation':'independently verified network namespace',
      'result':v,'privateReviewOnly':True}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('bundle',type=Path);p.add_argument('--reviewed-sha256',required=True)
    a=p.parse_args(); print(json.dumps(run(a.bundle,a.reviewed_sha256),indent=2))
if __name__=='__main__':main()
