"""Private validation: two real historical ADK releases and three local SQLite sinks."""
import asyncio
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import version
import json
import logging
from pathlib import Path
import platform
import sqlite3
import resource
from time import monotonic
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
CANDIDATES = {
    'frozen':'d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1',
    'terra':'93eec8959b138e0bf636b2d41e2de6e770d1052a'
}
DATABASE_SHA='1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3'
WORKER_FILES = {
    'frozen':{'candidate.py':'3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc','database.py':DATABASE_SHA},
    'terra':{'candidate.py':'75f2a578f624c4b4b052eec7aa261e2a44ef9e76198d8791f2194d32e332eccd','database.py':DATABASE_SHA}
}
SINKS=('append','frozen','terra')

def local_only(event, args):
    if event == 'socket.connect':
        raise RuntimeError('Network disabled for this fixture')
sys.addaudithook(local_only)
from google.adk.runners import Runner
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.adk.workflow import START, FunctionNode, JoinNode, RetryConfig, Workflow
from google.genai import types

class RetryFixture(Exception):
    pass

def apply_worker(root, sink, job, payload, *options):
    # Absolute interpreter/candidate, credential-free env, disposable DB/CWD, bounded subprocess.
    child=subprocess.run([sys.executable,'-EB',str(HERE/'workers'/sink/'candidate.py'),
                          'effects.db',job,payload,*options],cwd=root,
                          env={'PATH':'/usr/bin:/bin','TMPDIR':str(root)},
                          capture_output=True,text=True,timeout=5)
    return {'exit_code':child.returncode,'stdout':child.stdout,'stderr_empty':not child.stderr}

def query(root):
    with sqlite3.connect((root/'effects.db').as_uri()+'?mode=ro',uri=True) as connection:
        return [list(row) for row in connection.execute('SELECT job_id,payload FROM receipts ORDER BY rowid')]

def record_sink(root, sink):
    if sink == 'append':
        with sqlite3.connect(root/'effects.db') as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS receipts(job_id TEXT,payload TEXT)')
            connection.execute('INSERT INTO receipts VALUES(?,?)',('job-A','artifact'))
    else:
        outcome=apply_worker(root,sink,'job-A','artifact')
        if outcome != {'exit_code':0,'stdout':'ACK\n','stderr_empty':True}:
            raise ValueError('Worker did not acknowledge normally: '+repr(outcome))

def fault_controls(root,sink):
    out=[]
    cases=[('fresh-precommit','job-A','artifact',('--before',)),
           ('commit-ack-lost','job-A','artifact',('--after',)),
           ('identical-retry','job-A','artifact',()),
           ('identical-retry-before-flag','job-A','artifact',('--before',)),
           ('conflicting-retry','job-A','different',('--after',)),
           ('distinct-job','job-B','artifact',())]
    root.mkdir()
    for case, job, payload, flags in cases:
        out.append({'case':case,'job':job,'payload':payload,'flags':list(flags),
                    **apply_worker(root,sink,job,payload,*flags),'rows_after_reopen':query(root)})
    return {'sink':sink,'classification':'separate worker process-exit controls; not executed in ADK callback','cases':out}

async def once(root, sink, retry):
    root.mkdir()
    began=monotonic()
    build_calls = 0
    sink_calls = 0
    def build(node_input):
        nonlocal build_calls
        build_calls += 1
        if retry and build_calls == 1:
            raise RetryFixture('controlled failure before sibling event persisted')
        return 'built'
    def persist(node_input):
        nonlocal sink_calls
        sink_calls += 1
        record_sink(root, sink)
        return 'registered'
    left = FunctionNode(name='build',func=build)
    right = FunctionNode(name='record',func=persist)
    join = JoinNode(name='join')
    workflow = Workflow(name='work',edges=[(START,(left,right)),(left,join),(right,join)],
                        retry_config=RetryConfig(max_attempts=2, initial_delay=0,
                                                 jitter=0, exceptions=[RetryFixture]))
    store=SqliteSessionService(str(root/'session.sqlite'))
    runner=Runner(app_name='catalog', node=workflow, session_service=store)
    session=await store.create_session(app_name='catalog',user_id='fixture')
    async for _ in runner.run_async(user_id='fixture',session_id=session.id,
            new_message=types.Content(role='user',parts=[types.Part(text='start')])):
        pass
    stored=await store.get_session(app_name='catalog',user_id='fixture',session_id=session.id)
    stored_outputs=sum(1 for e in stored.events if e.output is not None and e.node_info
                       and e.node_info.path and 'record' in e.node_info.path)
    rows=query(root)
    return {'build_calls':build_calls,'sink_calls':sink_calls,'adk_stored_outputs':stored_outputs,
            'persisted_receipts':len(rows),'rows_after_reopen':rows,
            'elapsed_seconds':round(monotonic()-began,6)}

async def run():
    began=monotonic()
    logging.disable(logging.CRITICAL)
    for sink, files in WORKER_FILES.items():
        for name, expected in files.items():
            if sha256((HERE/'workers'/sink/name).read_bytes()).hexdigest()!=expected:
                raise ValueError(f'Pinned file differs: {sink}/{name}')
    release=version('google-adk')
    if release not in ('2.12.0','2.14.0'):
        raise ValueError('Expected a documented release')
    data={'schema':2,'candidates':CANDIDATES,'worker_sha256':WORKER_FILES,'adk':release,
          'python':platform.python_version(),'started_utc':datetime.now(timezone.utc).isoformat(),
          'trial_order':'three-way cyclic sink rotation by repetition, 0 is no-fault',
          'trials':[],'worker_fault_controls':[]}
    with TemporaryDirectory(prefix='adk-three-way-') as d:
        for index in range(6):
            offset=index%len(SINKS)
            for sink in SINKS[offset:]+SINKS[:offset]:
                data['trials'].append({'sink':sink,'retry':index>0,'trial':index,
                    **await once(Path(d)/f'{index}-{sink}',sink,index>0)})
        for sink in ('frozen','terra'):
            data['worker_fault_controls'].append(fault_controls(Path(d)/f'fault-{sink}',sink))
    data['finished_utc']=datetime.now(timezone.utc).isoformat()
    data['measurement']={'scope':'one release process; peak RSS includes ADK import; all trials and controls',
                         'main_process_peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                         'measurement_phase_elapsed_seconds':round(monotonic()-began,6)}
    return data

if __name__=='__main__':
    print(json.dumps(asyncio.run(run()),indent=2))
