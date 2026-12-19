"""Judge reproduction only: two public ADK releases, two local SQLite sinks."""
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
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
FROZEN = 'd4d2b6c76d1d05893df0375686a74ccb2b8f8ba1'
WORKER_FILES = {'candidate.py':'3ef174f80d0e120e6f024f3fb73ce391b8bc706569cdc0e6a1bd9fec4fd616dc',
                'database.py':'1866a33df0291fe42fe716b1c1ea6e9348ddeec066c88e8890e015e45f9b8eb3'}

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

def record_sink(root, sink):
    db = root / 'effects.db'
    if sink == 'append':
        with sqlite3.connect(db) as connection:
            connection.execute('CREATE TABLE IF NOT EXISTS receipts(job_id TEXT,payload TEXT)')
            connection.execute('INSERT INTO receipts VALUES(?,?)', ('job-A','artifact'))
    elif sink == 'guarded':
        # Clean env, temp root per trial. -E prevents PYTHON* injection; -B avoids pycache.
        subprocess.run([sys.executable,'-EB',str(HERE/'worker/candidate.py'),
                        'effects.db','job-A','artifact'], cwd=root, env={'PATH':'/usr/bin:/bin','TMPDIR':str(root)},
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10, check=True)
    else:
        raise ValueError('unknown sink')

async def once(root, sink, retry):
    root.mkdir()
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
    # Reopen the actual application sink read-only, after the runner returns.
    with sqlite3.connect((root/'effects.db').as_uri()+'?mode=ro', uri=True) as connection:
        rows=connection.execute('SELECT job_id,payload FROM receipts ORDER BY rowid').fetchall()
    return {'build_calls':build_calls, 'sink_calls':sink_calls,'adk_stored_outputs':stored_outputs,
            'persisted_receipts':len(rows),'rows_match_logical_operation':bool(rows) and
            all(row == ('job-A','artifact') for row in rows)}

async def run():
    logging.disable(logging.CRITICAL)
    for name, expected in WORKER_FILES.items():
        if sha256((HERE/'worker'/name).read_bytes()).hexdigest()!=expected:
            raise ValueError(f'Frozen file differs: {name}')
    release=version('google-adk')
    if release not in ('2.12.0','2.14.0'):
        raise ValueError('Expected a documented release')
    data = {'schema':1, 'candidate':FROZEN,'worker_sha256':WORKER_FILES,'adk':release,
            'python':platform.python_version(),'started_utc':datetime.now(timezone.utc).isoformat(),
            'trial_order':'alternating sink order by repetition','trials':[]}
    with TemporaryDirectory(prefix='adk-crossover-') as d:
        for index in range(6):
            modes = ('append','guarded') if index%2==0 else ('guarded','append')
            for sink in modes:
                data['trials'].append({'sink':sink,'retry':index>0,'trial':index,
                    **await once(Path(d)/f'{index}-{sink}',sink,index>0)})
    data['finished_utc']=datetime.now(timezone.utc).isoformat()
    return data
if __name__=='__main__':
    print(json.dumps(asyncio.run(run()),indent=2))
