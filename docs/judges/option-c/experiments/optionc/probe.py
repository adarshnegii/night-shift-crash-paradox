"""Independent test of the receipt contract on the bundled, hash-pinned workers."""
import json, shutil, sqlite3, subprocess, sys, tempfile
from pathlib import Path

worker = Path(sys.argv[1]).resolve()
helper = Path(sys.argv[2]).resolve()
job, payload = 'option-c-job-A', 'receipt-payload-A'
if len(sys.argv) > 3 and sys.argv[3] == 'original':
    # Known public v0 contract: DB JOB [--crash], receipts(job_id).
    with tempfile.TemporaryDirectory(prefix="optionc-legacy-") as root:
        shutil.copyfile(worker,Path(root)/"worker.py")
        shutil.copyfile(helper,Path(root)/"database.py")
        db=Path(root)/"receipts.db"
        def once(crash):
            p=subprocess.run([sys.executable,"-B",str(Path(root)/"worker.py"),
                              str(db),job,*(["--crash"] if crash else [])],
                cwd=root,env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","TMPDIR":root},
                text=True,capture_output=True,timeout=8)
            with sqlite3.connect(db.as_uri()+"?mode=ro",uri=True) as c:
                rows=c.execute("SELECT job_id FROM receipts ORDER BY job_id").fetchall()
            return {"exit":p.returncode,"ack":p.stdout.strip()=="ACK","rows":rows}
        first,second=once(True),once(False)
        reproduced=(first["exit"]==75 and first["ack"] is False and first["rows"]==[(job,)]
                    and second["exit"]==0 and second["ack"] is True and second["rows"]==[(job,),(job,)])
        print(json.dumps({"pass":False if reproduced else None,"reproduced":reproduced,
                          "after_commit":first,"after_retry":second,"contract":"published v0 job-id-only"}))
    raise SystemExit(0)

with tempfile.TemporaryDirectory(prefix='optionc-receipts-') as root:
    def prepare(root):
        shutil.copyfile(worker,Path(root)/'worker.py')
        shutil.copyfile(helper,Path(root)/'database.py')
    prepare(root)
    db = Path(root) / 'receipts.db'
    def invoke(j, p, *flags):
        outcome = subprocess.run([sys.executable, '-B', str(Path(root)/'worker.py'), str(db), j, p, *flags],
            cwd=root, env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','TMPDIR':root}, 
            text=True, capture_output=True, timeout=8)
        return {'exit': outcome.returncode, 'ack': outcome.stdout.strip() == 'ACK'}
    def rows():
        if not db.exists(): return {'exists':False, 'rows':[]}
        with sqlite3.connect(db.as_uri()+'?mode=ro', uri=True) as c:
            tables=c.execute("select name from sqlite_master where name='receipts'").fetchall()
            return {'exists':bool(tables), 'rows':c.execute(
                 'SELECT job_id,payload FROM receipts ORDER BY job_id,payload').fetchall() if tables else [],
                 'integrity':c.execute('PRAGMA integrity_check').fetchone()[0]}
    fresh=invoke(job,'not-committed','--before')
    before = rows()
with tempfile.TemporaryDirectory(prefix='optionc-receipts-') as root:
    prepare(root)
    db=Path(root)/'receipts.db'
    interrupted=invoke(job,payload,'--after')
    persisted=rows()
    retry=invoke(job,payload)
    replayed=rows()
    conflict=invoke(job,'conflicting-payload')
    after_conflict=rows()
    distinct=invoke('option-c-job-B',payload)
    final=rows()
one=[(job,payload)]
checks={
 'before_exit_no_ack':fresh=={'exit':75,'ack':False},
 'empty_queryable_schema':before.get('exists') and before['rows']==[],
 'after_exit_no_ack':interrupted=={'exit':75,'ack':False},
 'one_effect_after_commit':persisted['rows']==one,
 'identical_retry_ack':retry=={'exit':0,'ack':True},
 'retry_no_duplicate':replayed['rows']==one,
 'conflict_rejected_unchanged':conflict=={'exit':65,'ack':False} and after_conflict==replayed,
 'separate_job_and_integrity':distinct=={'exit':0,'ack':True} and final['rows']==one+[('option-c-job-B',payload)] and final['integrity']=='ok',
}
print(json.dumps({'pass':all(checks.values()),'checks':checks,'before':before,'after_commit':persisted, 'after_retry':replayed,'after_conflict':after_conflict,'final':final}))
