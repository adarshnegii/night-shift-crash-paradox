#!/usr/bin/env python3
"""Offline data verifier. Optional exact public Git checkout cross-checks."""
import argparse, datetime, hashlib, json, re, subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
BASE=Path(__file__).resolve().parent
def need(valid, why):
    if not valid:
        raise SystemExit(f'HOLD: {why}')
def hashed(blob): return hashlib.sha256(blob).hexdigest()
def read(name): return json.loads((BASE/name).read_text())
def git(repo,*args): return subprocess.check_output(['git','-C',str(repo),*args])
def sha(path): return hashed(path.read_bytes())
def utc(value):
    out=datetime.datetime.fromisoformat(value.replace('Z','+00:00'))
    need(out.utcoffset()==datetime.timedelta(0),'UTC evidence timestamp')
    return out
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
     q['duration_seconds']==21600.689 and q['revision']=='d4d2b6c76d1d05893df0375686a74ccb2b8f8ba1' and
     q['evidence_revision']=='7efbe8692ec8aac4361d69670d903eed357f40a0','original ledger summary')
need(g['source_revision']==end['revision']==o['sourceSha']==b['draft']==r['native_observations']['head'],'same exact candidate')
need(g['public_tree']==b['draft_tree']==r['native_observations']['tree'],'same exact tree')
need(o['trustedCheck']['id']==end['check']==156131294166 and o['trustedCheck']['head_sha']==b['draft'] and o['trustedCheck']['app']==b['check_app']==12526 and o['trustedCheck']['conclusion']=='success','exact successful GitHub check')
need(c['series'][0]['duplication_percent']==55.4 and end['duplication_percent']==1.3 and end['security_rating']=='A' and c['series'][0]['security_rating']=='D','recorded measurements')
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
need(0<receipt['elapsedSeconds']<=2700 and receipt['actualSignal']=='SIGKILL' and receipt['activeStage']=='native' and
     receipt['independentChildSurvivedOrReturned'] is True,'bounded rehearsal duration and actual native interruption')
tick=[utc(value) for value in (receipt['coordinatorSignalUtc'],receipt['coordinatorReapedUtc'],receipt['resumedUtc'],
       receipt['stageCompletedUtc'],stages[-1]['observedAt'],receipt['verifiedUtc'])]
need(tick==sorted(tick) and (tick[-1]-tick[0]).total_seconds()<=receipt['elapsedSeconds'],'rehearsal timestamp chronology')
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
if a.original:
    need(git(a.original,'rev-parse','HEAD').decode().strip()==q['evidence_revision'],'original evidence checkout differs')
    for file,digest in q['sha256'].items(): need(sha(a.original/file)==digest,f'original checkout {file}')
    orig=json.loads((a.original/'runs/2026-12-18/entry.json').read_bytes())
    need(orig['candidate_sha']==q['revision'] and orig['candidate_source_sha256']==public['candidateSha256'] and orig['case_count']==q['cases'] and orig['guard_count']==q['guard_samples'] and
         len(orig['buckets'])==q['quarter_hours'] and orig['counts']['logical_jobs']==q['jobs'] and orig['counts']['receipts']==q['receipts'] and
         round(int(orig['measurement']['observedAwakeNs'])/1e9,3)==q['duration_seconds'] and orig['provider_calls_during_entry']==0,
         'original checkout ledger totals differ from summary')
if a.pr7:
    need(git(a.pr7,'rev-parse','HEAD').decode().strip()==b['draft'],'PR #7 checkout differs')
    need(git(a.pr7,'rev-parse','HEAD^{tree}').decode().strip()==b['draft_tree'],'PR #7 checkout tree differs')
    file=g['tirion']['candidate_source_path']
    need(sha(a.pr7/file)==g['tirion']['candidate_source_sha256'],'working source differs from Tirion custody')
print(f'PASS: {len(entries)} files and semantic checks; original checkout={"matched" if a.original else "not requested"}; PR #7 checkout={"matched" if a.pr7 else "not requested"}.')
print('These checks validate consistency and optional public source bytes, not provider signatures, fresh Sonar observations, or claim authority to merge.')

