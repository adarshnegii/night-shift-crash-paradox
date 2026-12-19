"""Negative controls for the verifier only, never official failures."""
import csv, json, tempfile, unittest
from pathlib import Path
from shutil import copyfile
from verify import audit,P
class Verify(unittest.TestCase):
 def test_reference(self):self.assertIn('4,265',audit())
 def corrupted(self,name,mutate):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)
   for f in ('entry.json','cases.csv','guards.csv'):copyfile(P/f,p/f)
   a=(p/name).read_text().splitlines();mutate(a);(p/name).write_text('\n'.join(a)+'\n')
   with self.assertRaises(ValueError):audit(p)
 def test_case_missing(self):self.corrupted('cases.csv',lambda r:r.pop(9))
 def test_guard_missing(self):self.corrupted('guards.csv',lambda r:r.pop(100))
 def test_receipt_unbound(self):
  def alter(r):
   x=r[3].split(',');x[10]=str(int(x[10])+1);r[3]=','.join(x)
  self.corrupted('cases.csv',alter)
 def test_clock_pause(self):
  def alter(r):
   x=r[7].split(',');x[2]=str(int(x[2])+3000000000);r[7]=','.join(x)
  self.corrupted('guards.csv',alter)
 def test_missing_checkpoint(self):
  def alter(r):
   x=r[7].split(',');x[-1]='0';r[7]=','.join(x)
  self.corrupted('cases.csv',alter)
if __name__=='__main__':unittest.main()
