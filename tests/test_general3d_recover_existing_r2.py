"""No real R2 credentials, no network or provider operations in mock tests."""
import io,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.general3d.recover_rapper_existing_r2_once import (
    SHA,SIZE,NAME,TARGET,PREFIXES,candidates,recover,Stop
)
class Client:
 def __init__(self,keys):
  self.keys=keys;self.calls=[]
 def head_object(self,**kw):
  self.calls.append(("HEAD",kw["Key"]))
  raise Missing()
 def list_objects_v2(self,**kw):
  self.calls.append(("LIST",kw["Prefix"]))
  return {"Contents":[{"Key":key,"Size":SIZE} for key in self.keys
             if key.startswith(kw["Prefix"])],"IsTruncated":False}
 def get_object(self,**kw):raise AssertionError("Must not request nonexistent/foreign object bytes")
 def put_object(self,**kw):raise AssertionError("No unnecessary R2 writes allowed")
class Missing(Exception):
 response={"ResponseMetadata":{"HTTPStatusCode":404},"Error":{"Code":"NotFound"}}

class RecoverTests(unittest.TestCase):
 def test_no_matching_owner_object_results_in_zero_writes(self):
  c=Client(["owner-sources/other-user/"+NAME])
  out=recover(c)
  self.assertEqual(out["state"],"OWNER_ARCHIVE_NOT_PRESENT_IN_KNOWN_PRIVATE_R2_PREFIXES")
  self.assertEqual(out["r2Writes"],0)
  self.assertTrue(all(method in ("HEAD","LIST") for method,_ in c.calls))
 def test_sized_foreign_file_does_not_match_prefix(self):
  c=Client(["jobs/other-user/"+NAME,"private/other/"+NAME])
  self.assertEqual(candidates(c),[])
 def test_prefix_validation_and_digest(self):
  self.assertEqual(SIZE,7956749)
  self.assertIn(SHA,TARGET)
  self.assertEqual(len(PREFIXES),5)

if __name__=="__main__":unittest.main()
