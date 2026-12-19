"""Run offline in two provided venvs, or create two scratch venvs from pinned releases."""
from pathlib import Path
import argparse, os, subprocess, sys, tempfile
HERE=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',type=Path,help='new directory for measured JSON')
    p.add_argument('--existing',nargs=2,type=Path,metavar=('ADK_212_PYTHON','ADK_214_PYTHON'),
                   help='Python interpreters with these versions already installed; no downloads')
    a=p.parse_args()
    if sys.version_info[:2]!=(3,12):
        p.error('Use Python 3.12 on Linux')
    out=a.output.resolve();out.mkdir(mode=0o700,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='adk-two-releases-') as d:
        tmp=Path(d)
        for i, ver in enumerate(('2.12.0','2.14.0')):
            if a.existing:
                py=str(a.existing[i].absolute()) # preserve venv symlink
            else:
                venv=tmp/ver
                subprocess.run([sys.executable,'-m','venv',str(venv)],check=True)
                py=str(venv/'bin/python')
                subprocess.run([py,'-m','pip','--isolated','install','--disable-pip-version-check',
                                  '--index-url','https://pypi.org/simple','--only-binary=:all:',
                                  '-r',str(HERE/f'requirements-{ver}.txt')],check=True,timeout=300)
            with (out/f'adk-{ver}.json').open('x') as f:
                subprocess.run([py,'-IB',str(HERE/'crossover.py')],cwd=tmp,
                    env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','OTEL_SDK_DISABLED':'true',
                         'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'},stdout=f,timeout=90,check=True)
    subprocess.run([sys.executable,'-IB',str(HERE/'verify.py'),str(out)],check=True)
if __name__=='__main__':main()
