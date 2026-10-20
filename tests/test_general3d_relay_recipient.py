"""Recipient key tests use synthetic private R2 fake and never publish keys."""
import io,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.general3d.relay_recipient_once import (
 obtain_key,public_proof,BUCKET,PRIVATE_KEY_OBJECT,SOURCE_SHA,SOURCE_BYTES,Refused
)
class Missing(Exception):
 response={"ResponseMetadata":{"HTTPStatusCode":404},"Error":{"Code":"NotFound"}}
class Fake:
 def __init__(self):self.objects={};self.calls=[]
 def head_object(self,*,Bucket,Key):
  self.calls.append("HEAD")
  assert Bucket==BUCKET and Key==PRIVATE_KEY_OBJECT
  if Key not in self.objects:raise Missing()
  return {"ContentLength":len(self.objects[Key])}
 def put_object(self,*,Bucket,Key,Body,ContentType,ContentLength,IfNoneMatch,Metadata):
  self.calls.append("PUT")
  assert Bucket==BUCKET and Key==PRIVATE_KEY_OBJECT and IfNoneMatch=="*"
  assert Metadata["purpose"]=="worldifact-rapper-sealed-once"
  assert isinstance(Body,bytes) and ContentLength==len(Body)
  if Key in self.objects:raise RuntimeError("Duplicate")
  self.objects[Key]=Body
 def get_object(self,*,Bucket,Key):
  self.calls.append("GET")
  assert Bucket==BUCKET and Key==PRIVATE_KEY_OBJECT
  data=self.objects[Key]
  return {"Body":io.BytesIO(data),"ContentLength":len(data)}
class RelayRecipientTests(unittest.TestCase):
 def test_create_only_private_recipient_and_idempotent_public_proof(self):
  f=Fake()
  first=public_proof(obtain_key(f))
  self.assertEqual(f.calls.count("PUT"),1)
  second=public_proof(obtain_key(f))
  self.assertEqual(second,first)
  self.assertEqual(f.calls.count("PUT"),1)
  self.assertEqual(first["sourceBytes"],SOURCE_BYTES)
  self.assertEqual(first["sourceSha256"],SOURCE_SHA)
  self.assertTrue(first["publicKeyPem"].startswith("-----BEGIN PUBLIC KEY-----"))
  self.assertNotIn("PRIVATE KEY",first["publicKeyPem"])
  self.assertFalse(first["privateKeyOrCredentialIncluded"])
  self.assertTrue(first["privateKeyStoredInPrivateR2"])
 def test_unknown_existing_key_not_replaced(self):
  f=Fake();f.objects[PRIVATE_KEY_OBJECT]=b"bad key"
  with self.assertRaisesRegex(Refused,"PRIVATE_KEY_BYTES_INVALID"):
   obtain_key(f)
  self.assertEqual(f.calls.count("PUT"),0)
if __name__=="__main__":unittest.main()
