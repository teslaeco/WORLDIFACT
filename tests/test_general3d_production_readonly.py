"""CPU-only production read audit tests. No credential or provider network access."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.general3d.production_readiness_readonly import (
    SOURCE_KEY,SHA,SIZE,provider_summary,original_input_status,Refuse
)

class FakeAPI:
 def __init__(self,bad=False):self.calls=[];self.bad=bad
 def request(self,origin,method,path):
  self.calls.append((method,path))
  if method!='GET':raise AssertionError("PAID_OR_WRITE_METHOD_NOT_ALLOWED")
  if path=="/v2/serverless":
   return {"endpoints":[{"workers":{"min":0}}],"pagination":{"hasNextPage":False}}
  if path=="/v2/pods":return {"pods":[],"pagination":{"hasNextPage":False}}
  if path=="/v2/network-volumes":
   return {"networkVolumes":[{"size":50}],"pagination":{"hasNextPage":False}}
  if path.startswith("/v2/catalog/"):
   return {"gpus":[{"pool":"ADA_80_PRO","memory":80,"name":"NVIDIA H100",
    "availability":"HIGH","price":{"serverless":4.5}}]}
  raise AssertionError("UNKNOWN_API_PATH")

class FakeStore:
 bucket="worldifact-artifacts"
 class Client:
  def head_object(self,*,Bucket,Key):
   if Key!=SOURCE_KEY:raise AssertionError("UNSCOPED_SOURCE")
   return {"ContentLength":SIZE-1}
 client=Client()

class ProductionReadAuditTests(unittest.TestCase):
 def test_get_only_provider_with_existing_network_volume(self):
  api=FakeAPI()
  report=provider_summary(api)
  self.assertEqual(report["h10080ServerlessChoices"][0]["modeled40MinUsd"],3.0)
  self.assertEqual(report["networkVolumes"],1)
  self.assertEqual(report["pods"],0)
  self.assertTrue(all(method=="GET" for method,_ in api.calls))
 def test_foreign_or_undersized_r2_input_fails_closed(self):
  with self.assertRaisesRegex(Refuse,"R2_SOURCE_SIZE_CHANGED"):
   original_input_status(FakeStore())
 def test_exact_source_key_not_older_robot(self):
  self.assertIn("rapper-v6",SOURCE_KEY)
  self.assertIn(SHA,SOURCE_KEY)
  self.assertEqual(SIZE,7956749)

if __name__=="__main__":unittest.main()
