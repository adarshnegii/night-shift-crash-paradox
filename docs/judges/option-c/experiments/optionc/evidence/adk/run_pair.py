"""Run three comparison lanes against two separate preinstalled pinned SDK venvs."""
from pathlib import Path
import argparse
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('output',type=Path,help='new output directory')
p.add_argument('--existing',nargs=2,required=True,type=Path,metavar=('ADK_212_PYTHON','ADK_214_PYTHON'))
a=p.parse_args()
if sys.version_info[:2]!=(3,12): p.error('Use CPython 3.12 on Linux')
out=a.output.absolute()
out.mkdir(mode=0o700)
with tempfile.TemporaryDirectory(prefix='adk-validation-') as tmp:
    for ver,py in zip(('2.12.0','2.14.0'),a.existing,strict=True):
        with (out/f'adk-{ver}.json').open('x') as f:
            subprocess.run([str(py.absolute()),'-IB',str(HERE/'crossover.py')],cwd=tmp,
                env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','OTEL_SDK_DISABLED':'true',
                     'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}, stdout=f,timeout=90,check=True)
with (out/'verification.json').open('x') as summary:
    subprocess.run([sys.executable,'-IB',str(HERE/'verify.py'),str(out)],stdout=summary,check=True,timeout=10)
