#!/usr/bin/env python3
"""Offline data verifier. Optional exact public Git checkout cross-checks."""
import argparse, datetime, hashlib, json, re, subprocess
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
from pathlib import Path

BASE=Path(__file__).resolve().parent


def need(valid, why):
    if not valid:
        raise SystemExit(f'HOLD: {why}')


def hashed(blob): return hashlib.sha256(blob).hexdigest()
def sha(path): return hashed(path.read_bytes())


def reject_constant(token):
    raise ValueError(f'non-finite JSON number: {token}')


def unique_fields(pairs):
    fields = dict(pairs)
    need(len(fields) == len(pairs), 'duplicate JSON field')
    return fields


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'), parse_float=Decimal,
                          parse_constant=reject_constant, object_pairs_hook=unique_fields)
    except (OSError, ValueError, InvalidOperation) as exc:
        raise SystemExit(f'HOLD: {path.name}: {exc}') from exc


def read(name): return read_json(BASE/name)


def displayed_seconds(ns):
    need(isinstance(ns, str) and re.fullmatch(r'[0-9]+', ns), 'original observedAwakeNs')
    # Only the archived nanosecond measurement is rounded, never a JSON claim.
    return Decimal(ns + 'e-9').quantize(Decimal('0.001'), rounding=ROUND_HALF_EVEN)


def utc(value):
    # Parse the fraction separately: fromisoformat truncates after six places.
    need(isinstance(value, str), 'UTC evidence timestamp')
    stamp = re.fullmatch(r'(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:[.,](\d+))?(Z|[+-]\d{2}:?\d{2})',
                         value, re.ASCII)
    need(stamp is not None, 'UTC evidence timestamp')
    try:
        out = datetime.datetime.fromisoformat(stamp[1] + stamp[3].replace('Z', '+00:00'))
    except ValueError as exc:
        raise SystemExit('HOLD: UTC evidence timestamp') from exc
    need(out.utcoffset()==datetime.timedelta(0),'UTC evidence timestamp')
    whole = (out.replace(tzinfo=None) - datetime.datetime.min) // datetime.timedelta(seconds=1)
    return Decimal(f"{whole}.{stamp[2] or '0'}")


def span_seconds(start, stop):
    # At most 12 whole-second digits since year 1, plus every fractional digit.
    with localcontext() as ctx:
        ctx.prec = 12 - min(start.as_tuple().exponent, stop.as_tuple().exponent)
        return stop - start


# No inherited repository selection, user configuration, replacements or transports.
# Pin .git to the validated cwd so Git cannot discover an enclosing repository.
GIT_ENV = {
    'PATH': '/usr/bin:/bin', 'LC_ALL': 'C', 'GIT_DIR': '.git', 'GIT_WORK_TREE': '.',
    'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
    'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_OPTIONAL_LOCKS': '0',
    'GIT_TERMINAL_PROMPT': '0', 'GIT_NO_LAZY_FETCH': '1', 'GIT_ALLOW_PROTOCOL': '',
}


def checkout_root(repo):
    root = repo.resolve(strict=True)
    marker = root / '.git'
    need(root.is_dir() and not marker.is_symlink() and (marker.is_dir() or marker.is_file()),
         'expected an existing Git checkout root')
    return root


def checkout_file(root, name):
    need(isinstance(name, str) and '\\' not in name and '\x00' not in name, 'invalid checkout filename')
    relative = Path(name)
    need(relative.parts and not relative.anchor and '..' not in relative.parts and '.git' not in relative.parts,
         'unsafe checkout path')
    path = root
    for part in relative.parts:
        path = path / part
        need(not path.is_symlink(), 'symlink in checkout artifact path')
    need(path.is_file(), f'missing checkout artifact: {name}')
    return path


def object_id(output):
    need(re.fullmatch(rb'[0-9a-f]{40}\n', output) is not None, 'expected one full Git SHA')
    return output[:-1].decode('ascii')


def checkout_head(root):
    result = subprocess.run(
        ['/usr/bin/git', 'rev-parse', '--verify', 'HEAD'], cwd=root, env=GIT_ENV,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, shell=False, check=True, timeout=10)
    return object_id(result.stdout)


def checkout_tree(root):
    result = subprocess.run(
        ['/usr/bin/git', 'rev-parse', '--verify', 'HEAD^{tree}'], cwd=root, env=GIT_ENV,
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, shell=False, check=True, timeout=10)
    return object_id(result.stdout)


def github_check(series_row):
    return 'https://github.com/adarshnegii/night-shift-crash-paradox/runs/'+str(series_row['check'])


p=argparse.ArgumentParser()
p.add_argument('--original',type=Path,help='signed-out exact original evidence checkout')
p.add_argument('--pr7',type=Path,help='signed-out exact PR #7 checkout')
a=p.parse_args()
manifest=(BASE/'SHA256SUMS').read_text().splitlines()
entries={}
for line in manifest:
    m=re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9_.-]+)',line)
    need(m is not None and m[2] not in entries and m[2] not in ('.','..','SHA256SUMS'),'noncanonical manifest')
    entries[m[2]]=m[1]
need(set(entries)=={x.name for x in BASE.iterdir() if x.is_file() and x.name!='SHA256SUMS'},'manifest inventory')
for name,digest in entries.items():
    f=BASE/name
    need(f.is_file() and not f.is_symlink() and sha(f)==digest,name)
b,g,q,r,c=(read(x) for x in ('baseline.json','build-and-delegation.json','qualifying-run.json','omega-restart.json','sonar-progression.json'))
end=c['series'][-1]; o=c['final_read_only_observation']; receipt=r['event']
need(q['jobs']==q['receipts']==23458 and q['cases']==4265 and q['guard_samples']==4300 and q['quarter_hours']==24 and
     q['duration_seconds']==Decimal('21600.689') and q['revision']=='d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1' and
     q['evidence_revision']=='7efbe8692ec8aac4361d69670d903eed357f40a0','original ledger summary')
need(g['source_revision']==end['revision']==o['sourceSha']==b['draft']==r['native_observations']['head'],'same exact candidate')
need(g['public_tree']==b['draft_tree']==r['native_observations']['tree'],'same exact tree')
need(o['trustedCheck']['id']==end['check']==156131294166 and o['trustedCheck']['head_sha']==b['draft'] and o['trustedCheck']['app']==b['check_app']==12526 and o['trustedCheck']['conclusion']=='success','exact successful GitHub check')
need(c['series'][0]['duplication_percent']==Decimal('55.4') and end['duplication_percent']==Decimal('1.3') and end['security_rating']=='A' and c['series'][0]['security_rating']=='D','recorded measurements')
condition_values={'new_reliability_rating':'1','new_security_rating':'1','new_maintainability_rating':'1',
                  'new_duplicated_lines_density':'1.3','new_security_hotspots_reviewed':'100.0'}
need(len(o['conditions'])==5 and all(x['status']=='OK' for x in o['conditions']) and not o['ignoredConditions'] and
     {x['metricKey']:x['actualValue'] for x in o['conditions']}==condition_values,'all five gate conditions')
need(len(c['series'])==8 and len({x['revision'] for x in c['series']})==len({x['check'] for x in c['series']})==8 and
     all(x['href']==github_check(x) for x in c['series']),'distinct exact sponsor check series')
for index,row in enumerate(c['series'][1:],1):
    projected=row['archived_check_projection']
    need(projected['id']==row['check'] and projected['head_sha']==row['revision'] and projected['app_id']==b['check_app'] and
         projected['html_url']==row['href'] and projected['status']=='completed' and
         projected['conclusion']==('success' if index==7 else 'failure'),'archived exact sponsor check identity')
need(o['numbers']['vulnerabilities']==0 and o['numbers']['codeSmells']==len(c['open_at_final'])==1,'nonblocking warning retained')
need(receipt['coordinatorExit']==-9 and receipt['adoptedOriginalResult'] and receipt['childActuallyStartedAndHadNoTerminalReceiptAtSignal'] and receipt['actualModelRequests']==0 and receipt['finalDecision']=='HUMAN REVIEW' and r['report']['officialSecondExecution']=='not run, not simulated, and not authorized by this rehearsal','bounded genuine restart')
need(len(receipt['beforeReceiptsPreserved'])==3 and all(receipt['beforeReceiptsPreserved'].get(x['name']+'.receipt.json') == x['receiptSha256'] for x in r['report']['stages'][:3]),'three earlier receipts preserved')
report=r['report']; stages=report['stages']
need([x['name'] for x in stages]==['inventory','pressure','interrupt','native','sonar'] and all(x['verdict']=='PASS' for x in stages) and
     report['episode']=='controlled private preparation rehearsal' and report['decision']==receipt['finalDecision'] and
     report['actualModelRequests']==receipt['actualModelRequests']==0 and report['mergeAuthority'] is False and
     report['coordinatorAdoptedIndependentResult'] is True,'rehearsal stage and authority separation')
elapsed=receipt['elapsedSeconds']
need(isinstance(elapsed,(int,Decimal)) and not isinstance(elapsed,bool) and 0<elapsed<=2700 and
     receipt['actualSignal']=='SIGKILL' and receipt['activeStage']=='native' and
     receipt['independentChildSurvivedOrReturned'] is True,'bounded rehearsal duration and actual native interruption')
tick=[utc(value) for value in (receipt['coordinatorSignalUtc'],receipt['coordinatorReapedUtc'],receipt['resumedUtc'],
       receipt['stageCompletedUtc'],stages[-1]['observedAt'],receipt['verifiedUtc'])]
need(tick==sorted(tick) and span_seconds(tick[0],tick[-1])<=elapsed,'rehearsal timestamp chronology')
need(stages[-2]['mode']=='adopted-existing-independent-receipt' and stages[-2]['head']==receipt['stageOutcome']['head']==b['draft'] and
     stages[-2]['tree']==receipt['stageOutcome']['tree']==b['draft_tree'] and stages[-2]['suites']==receipt['stageOutcome']['suites'],
     'adopted terminal native result identity')
inside=stages[-1]
need(inside['head']==o['sourceSha']==b['draft'] and inside['app']==o['trustedCheck']['app']==12526 and
     inside['check']==o['trustedCheck']['id']==156131294166 and inside['conditions']==condition_values and
     inside['reportedCodeSmells']==o['numbers']['codeSmells']==1 and
     utc(o['trustedCheck']['completed_at'])<=utc(o['checkedAt'])<=tick[-2],
     'fresh inside-rehearsal exact-PR quality observation')

need(g['tirion']['effective_model']=='gpt-6.3-astra' and g['tirion']['mode']=='build' and g['tirion']['completion']=='completed' and g['omega']['dispatch_decision']=='HOLD' and not g['omega']['merge_authority'],'Tirion and Omega scope')
hold=read('rejections.json')['ordinary_startup_regression']
need(not hold['rejected_candidate']['tables'] and hold['public_predecessor']['generation']==1,'startup regression observations')
cov=read('prior-local-coverage.json')
need(cov['frozenGitHead']==b['draft'] and not cov['sonarImported'],'scoped local coverage')
xml=ET.parse(BASE/'coverage.xml')
python_paths=[x.attrib['filename'] for x in xml.findall('.//class')]
need(xml.getroot().tag=='coverage' and len(python_paths)==2 and len(set(python_paths))==2 and
     sorted(python_paths)==sorted(cov['coberturaSourceFiles']) and all(not Path(p).is_absolute() and '..' not in Path(p).parts for p in python_paths),
     'Python coverage sources')
counts={'coveredStatements':'lines-covered','executableStatements':'lines-valid','coveredBranches':'branches-covered','reportableBranches':'branches-valid'}
need(all(cov['pythonInProcessCoverage'][k]==int(xml.getroot().attrib[attr]) for k,attr in counts.items()),
     'Python summary disagrees with Cobertura report')
lcov=(BASE/'sonar-unit.lcov').read_text().splitlines()
sources=[x[3:] for x in lcov if x.startswith('SF:')]
need(sources==cov['lcovSourceFiles']==['sonar-gate.mjs'] and cov['mappedCoverageFiles']==len(python_paths)+len(sources),'Node coverage source')
for k in ('BRF','BRH','LF','LH'):
    values=[v.split(':',1)[1] for v in lcov if v.startswith(k+':')]
    need(len(values)==1 and cov['nodeCoverage'][k]==int(values[0]),'Node summary disagrees with LCOV report')
need(all(cov['reports'][n]==entries[n] for n in ('coverage.xml','sonar-unit.lcov')),'distributed coverage artifact digest')

public=read('public-keyless-replay.json')
need(public['schema']=='crash-paradox.judges.public-keyless-replay/1' and public['candidate']==q['revision'] and
     public['candidate']!=b['draft'] and public['omegaCore']=='1.5.0' and
     re.fullmatch(r'[a-f0-9]{64}',public['sourceProjectionSha256']),'public keyless replay uses separate frozen source')
baseline_attempt={'worker':'baseline','A':2,'B':1,'exits':[75,0,0],'acks':[False,True,True],'verdict':'fail'}
final_attempt={'worker':'candidate','A':1,'B':1,'exits':[75,0,0],'acks':[False,True,True],'verdict':'pass'}
need(public['corrected']=={'verified':True,'previousFailureReachedNextAttempt':True,'attempts':[baseline_attempt,final_attempt]} and
     public['negative']=={'verified':False,'previousFailureReachedNextAttempt':True,'attempts':[baseline_attempt,baseline_attempt]},
     'keyless replay recorded both positive and no-success negative controls')
need(public['recovery']=={'kill':'SIGKILL','savedFrontier':['verify'],'resumeStatus':'succeeded','effectsBefore':['investigate'],
     'effectsAfter':['investigate','verify'],'sameEvidenceId':True},'standalone keyless replay recovery identity')
try:
    if a.original:
        original = checkout_root(a.original)
        need(checkout_head(original)==q['evidence_revision'],'original evidence checkout differs')
        need(isinstance(q['sha256'],dict) and q['sha256'],'original checkout artifact inventory')
        for file,digest in q['sha256'].items():
            need(sha(checkout_file(original,file))==digest,f'original checkout {file}')
        orig=read_json(checkout_file(original,'runs/2026-12-18/entry.json'))
        need(orig['candidate_sha']==q['revision'] and orig['candidate_source_sha256']==public['candidateSha256'] and orig['case_count']==q['cases'] and orig['guard_count']==q['guard_samples'] and
             len(orig['buckets'])==q['quarter_hours'] and orig['counts']['logical_jobs']==q['jobs'] and orig['counts']['receipts']==q['receipts'] and
             displayed_seconds(orig['measurement']['observedAwakeNs'])==q['duration_seconds'] and orig['provider_calls_during_entry']==0,
             'original checkout ledger totals differ from summary')
    if a.pr7:
        pr7 = checkout_root(a.pr7)
        need(checkout_head(pr7)==b['draft'],'PR #7 checkout differs')
        need(checkout_tree(pr7)==b['draft_tree'],'PR #7 checkout tree differs')
        file=g['tirion']['candidate_source_path']
        need(sha(checkout_file(pr7,file))==g['tirion']['candidate_source_sha256'],'working source differs from Tirion custody')
except (OSError, RuntimeError, ValueError, TypeError, KeyError, InvalidOperation, subprocess.SubprocessError) as exc:
    raise SystemExit(f'HOLD: checkout verification failed: {exc}') from exc
print(f'PASS: {len(entries)} files and semantic checks; original checkout={"matched" if a.original else "not requested"}; PR #7 checkout={"matched" if a.pr7 else "not requested"}.')
print('These checks validate consistency and optional public source bytes, not provider signatures, fresh Sonar observations, or claim authority to merge.')
