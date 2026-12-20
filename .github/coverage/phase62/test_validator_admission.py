"""Behavioral tests of the actual scan admission CLI. No scanner or credentials."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

SOURCE = Path.cwd()
VALIDATOR = SOURCE / ".github/sonar/validate_coverage.py"
BASE = "adf225eda5e2f9700b3704b165f259732c6875fb"
CONTROLLER = "3d1cdaf76317811aa8aa51ef47df7a8e3528f393"
ARCHIVE_SHA = "e3613569897d6af2ea16632ad938a6703665605f386eadb3ff621dcabd5d581c"
RUN = "50619512214"
FIXTURE = Path(os.environ["CP_VALIDATOR_FIXTURE"]).resolve(strict=True)
ARCHIVE = Path(os.environ["CP_VALIDATOR_ARCHIVE"]).resolve(strict=True)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def control_payload(src):
    return json.dumps(src,separators=(",",":")).encode()

class Admission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if subprocess.check_output(["git","-C",str(FIXTURE),"rev-parse","HEAD"], text=True).strip()!=BASE:
            raise RuntimeError("wrong historic fixture checkout")
        cls.original=ARCHIVE.read_bytes()
        if sha(cls.original)!=ARCHIVE_SHA:
            raise RuntimeError("wrong hosted fixture bytes")
        with ZipFile(io.BytesIO(cls.original)) as report:
            cls.inputs={k:report.read(k) for k in report.namelist() if k!="SHA256SUMS"}

    def invoke(self, *, archive=None, changes=None, target=None, emit=True, digest=None, stale_manifest=False):
        with tempfile.TemporaryDirectory(prefix="cp-validator-") as scratch:
            dest=Path(scratch)
            os.chmod(dest,0o700)
            z=dest/"reports.zip"
            if changes is None:
                z.write_bytes(self.original if archive is None else archive)
            else:
                records=dict(self.inputs)
                for k,v in changes.items():
                    if v is None:
                        records.pop(k)
                    else:
                        records[k]=v
                manifest="".join(f"{sha(v)}  {k}\n" for k,v in (self.inputs if stale_manifest else records).items())
                with ZipFile(z,"w",compression=ZIP_DEFLATED) as report:
                    for k,v in records.items():
                        report.writestr(k,v)
                    report.writestr("SHA256SUMS",manifest)
            args=[str(VALIDATOR),"--repo",str(FIXTURE),"--digest",digest or sha(z.read_bytes()),"--source",BASE,"--controller",CONTROLLER,"--run",RUN,"--attempt","1"]
            if emit:
                args.append("--emit")
            if target is not None:
                (dest/"target.json").write_bytes(control_payload(target))
                args.append("--use-target")
            saved=Path.cwd()
            old=sys.argv
            console=io.StringIO()
            exit_reason=None
            try:
                os.chdir(dest)
                sys.argv=args
                with contextlib.redirect_stdout(console):
                    try:
                        runpy.run_path(str(VALIDATOR),run_name="__main__")
                    except SystemExit as e:
                        exit_reason=str(e.code)
            finally:
                sys.argv=old
                os.chdir(saved)
            admitted=dest/"admitted-coverage"
            values={p.name:p.read_bytes() for p in admitted.iterdir()} if admitted.is_dir() else {}
            return exit_reason,console.getvalue(),values

    def rejected(self, fragment, **kw):
        code,stdout,outputs=self.invoke(**kw)
        self.assertIsNotNone(code)
        self.assertTrue(code.startswith("HOLD: "),code)
        self.assertIn(fragment,code)
        self.assertEqual(stdout,"")
        self.assertEqual(outputs,{})

    def test_exact_hosted_artifact_emits_unmodified_reports(self):
        code,stdout,outputs=self.invoke(target=dict(head=BASE,base=BASE,pr=0,branch="main"))
        self.assertIsNone(code)
        result=json.loads(stdout)
        self.assertEqual(result["source"],BASE)
        self.assertEqual(result["python"],dict(lines_hit=1194,lines_found=1459,branches_hit=204,branches_found=324))
        self.assertEqual(result["javascript"],dict(lines_hit=566,lines_found=662,branches_hit=101,branches_found=164))
        self.assertEqual(outputs,{k:self.inputs[k] for k in ("coverage.xml","lcov.info")})

    def test_read_only_validation_has_no_emitted_files(self):
        code,stdout,outputs=self.invoke(emit=False)
        self.assertIsNone(code)
        self.assertEqual(json.loads(stdout)["source"],BASE)
        self.assertEqual(outputs,{})

    def test_pr_binding_does_not_treat_real_main_archive_as_pr(self):
        target=dict(head=BASE,base="c"*40,pr=99,branch="offline-fixture")
        self.rejected("provenance mismatch",target=target)
        # Test-only metadata over real reports, not a new hosted PR run.
        identity=json.loads(self.inputs["provenance.json"])
        identity.update(pr=99,base=target["base"],branch=target["branch"])
        changes={"provenance.json":control_payload(identity)}
        code,stdout,outputs=self.invoke(target=target,changes=changes)
        self.assertIsNone(code)
        self.assertEqual(json.loads(stdout)["source"],BASE)
        self.assertEqual(set(outputs),{"coverage.xml","lcov.info"})
        self.rejected("provenance mismatch",target={**target,"pr":98},changes=changes)

    def test_digest_and_required_receipts_fail_closed(self):
        self.rejected("archive digest mismatch",digest="0"*64)
        self.rejected("unexpected ZIP inventory",changes={"adoption-summary.json":None})
        self.rejected("manifest mismatch",changes={"versions.txt":b"different test-only label\n"},stale_manifest=True)
        obs=json.loads(self.inputs["adoption-summary.json"])
        self.rejected("adoption outcome missing",changes={"adoption-summary.json":control_payload({**obs,"cases":35})})
        obs=json.loads(self.inputs["dispatch-summary.json"])
        self.rejected("offline recovery outcome missing",changes={"dispatch-summary.json":control_payload({**obs,"reviewDecision":"REVIEW"})})

    def test_report_summaries_are_not_accepted_in_place_of_rows(self):
        xml=ET.fromstring(self.inputs["coverage.xml"])
        xml.set("lines-covered", str(int(xml.get("lines-covered"))+1))
        self.rejected("inconsistent Python totals",changes={"coverage.xml":ET.tostring(xml)})
        lcov=self.inputs["lcov.info"].decode().splitlines()
        i=next(i for i,row in enumerate(lcov) if row.startswith("LH:"))
        lcov[i]=f"LH:{int(lcov[i][3:])+1}"
        self.rejected("inconsistent JavaScript totals",changes={"lcov.info":("\n".join(lcov)+"\n").encode()})

    def test_missing_source_and_wrong_tree_refuse_reports(self):
        inventory=json.loads(self.inputs["inventory.json"])
        self.rejected("inventory revision or tree mismatch",changes={"inventory.json":control_payload({**inventory,"tree":"d"*40})})
        lcov=self.inputs["lcov.info"].decode().split("end_of_record",1)[1].lstrip()
        self.rejected("missing JavaScript source mapping",changes={"lcov.info":lcov.encode()})

if __name__=="__main__":
    unittest.main()
