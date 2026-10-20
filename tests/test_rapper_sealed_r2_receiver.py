"""Sealed Rapper R2 handoff: CPU-only cryptographic and conditional-write tests."""
import base64,hashlib,io,json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"/"native_multiview"))
import receive_sealed_owner_sources as m
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding,rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from botocore.exceptions import ClientError


def packed(files):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_STORED) as z:
        for name,blob in files.items():
            z.writestr(name,blob if isinstance(blob,bytes) else json.dumps(blob).encode())
    return stream.getvalue()


def fake_seal(plaintext,private):
    public=private.public_key()
    fp=m.sha(public.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo))
    secret=bytes(range(32));nonce=bytes(range(12))
    encrypted=AESGCM(secret).encrypt(nonce,plaintext,m.AAD)
    wrapped=public.encrypt(secret,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=m.AAD))
    manifest={"format":"WORLDIFACT-OWNER-RAPPER-FOURVIEW-R2-SEALED-V1",
        "publicKeySpkiSha256":fp,"recipientPrivateKeyObject":m.PRIVATE_KEY,
        "ciphertextSha256":m.sha(encrypted),"plaintextZipSha256":m.sha(plaintext),
        "plaintextZipBytes":len(plaintext),"encryptedSource":True,"gpuCalls":0,
        "authenticatedContext":base64.b64encode(m.AAD).decode(),
        "nonce":base64.b64encode(nonce).decode(),
        "wrappedKey":base64.b64encode(wrapped).decode()}
    sealed=packed({"manifest.json":manifest,"ciphertext.bin":encrypted})
    overrides={"SEALED_SHA":m.sha(sealed),"PUBLIC_FINGERPRINT":fp,
        "CIPHER_SHA":m.sha(encrypted),"BUNDLE_SHA":m.sha(plaintext),"BUNDLE_BYTES":len(plaintext)}
    return sealed,overrides

class KeyPatch:
    def __init__(self,**fields):self.fields=fields;self.patchers=[]
    def __enter__(self):
        for k,v in self.fields.items():
            obj=patch.object(m,k,v);obj.start();self.patchers.append(obj)
    def __exit__(self,*args):
        for obj in reversed(self.patchers):obj.stop()

class MockR2:
    def __init__(self):self.items={};self.writes=0;self.bucket=m.BUCKET
    def get_object(self,Bucket,Key):
        assert Bucket==m.BUCKET
        if Key not in self.items:
            raise ClientError({"Error":{"Code":"NoSuchKey"},"ResponseMetadata":{"HTTPStatusCode":404}},"GetObject")
        content=self.items[Key]
        return {"ContentLength":len(content),"Body":io.BytesIO(content)}
    def put_object(self,Bucket,Key,Body,ContentLength,IfNoneMatch,**kwargs):
        assert Bucket==m.BUCKET and IfNoneMatch=="*" and len(Body)==ContentLength
        if Key in self.items:raise AssertionError("OVERWRITE_ATTEMPT")
        self.items[Key]=Body;self.writes+=1

class ReceiverTests(unittest.TestCase):
    def test_authentic_seal_decrypts_only_under_matching_private_key(self):
        private=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        plaintext=b"private source fixture"*30
        sealed,params=fake_seal(plaintext,private)
        pem=private.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
        with KeyPatch(**params):
            self.assertEqual(m.decrypt_sealed(sealed,pem),plaintext)
            other=rsa.generate_private_key(public_exponent=65537,key_size=3072)
            bad=other.private_bytes(serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
            with self.assertRaisesRegex(m.InvalidTransfer,"PRIVATE_RECIPIENT_KEY_MISMATCH"):
                m.decrypt_sealed(sealed,bad)
            tampered=bytearray(sealed);tampered[-8]^=1
            with self.assertRaises(m.InvalidTransfer):m.decrypt_sealed(bytes(tampered),pem)

    def test_real_canned_manifest_is_not_accepted_as_plain_archive(self):
        data=packed({"manifest.json":{"something":True},"ciphertext.bin":b"plaintext"})
        with self.assertRaisesRegex(m.InvalidTransfer,"SEALED_SOURCE_CHANGED"):
            m.exact_sealed_package(data)
    def test_existing_verified_objects_require_zero_writes(self):
        a=b"private original source";b=b"reviewed mask"
        files={m.SOURCE_NAME:a,m.MASK_NAME:b}
        expected={m.SOURCE_NAME:{"bytes":len(a),"sha256":m.sha(a)},
                  m.MASK_NAME:{"bytes":len(b),"sha256":m.sha(b)}}
        store=MockR2()
        with KeyPatch(EXPECTED=expected):
            first=m.transfer(store,files)
            self.assertEqual(store.writes,2)
            self.assertEqual(sum(v["r2Writes"] for v in first.values()),2)
            second=m.transfer(store,files)
            self.assertEqual(store.writes,2)
            self.assertTrue(all(x["status"]=="EXISTING_FULL_SHA_VERIFIED" for x in second.values()))
            store.items[m.PREFIX+m.SOURCE_NAME]=b"an attacker changed data"
            with self.assertRaises(m.InvalidTransfer):m.transfer(store,files)

    def test_private_key_read_is_bounded_without_exact_16k_claim(self):
        store=MockR2()
        store.items[m.PRIVATE_KEY]=b"private-key-fixture"
        self.assertEqual(m.read_object(store,m.PRIVATE_KEY,16384,max_only=True),b"private-key-fixture")
        with self.assertRaises(m.InvalidTransfer):
            m.read_object(store,m.PRIVATE_KEY,16384)
    def test_qa_input_must_be_source_bound_and_not_b2b_claim(self):
        source=packed({"front.png":b"1","three_quarter.png":b"2","right.png":b"3","back.png":b"4",
            "manifest.json":{"project":"WORLDIFACT","variant":"RAPPER_MULTI_VIEW",
                             "views":[{"view":n} for n in ("front","three_quarter","right","back")]}})
        mask=packed({"manifest.json":{"sourceSha256":m.SOURCE_SHA,"reviewedForeground":True,
            "manufacturingValidated":False,"sourceKind":"GENERATED_SYNTHETIC_UNCALIBRATED",
            "masks":[{"view":x} for x in ("front","three_quarter","right","back")]}})
        expected={m.SOURCE_NAME:{"bytes":len(source),"sha256":m.sha(source)},
                  m.MASK_NAME:{"bytes":len(mask),"sha256":m.sha(mask)}}
        bundle=packed({m.SOURCE_NAME:source,m.MASK_NAME:mask,"transfer-manifest.json":{
            "privacy":"PRIVATE_R2_ONLY","sourceKind":"GENERATED_SYNTHETIC_UNCALIBRATED",
            "reviewType":"AI_VISUAL_QA_NOT_VENDOR_APPROVAL","files":expected}})
        with KeyPatch(EXPECTED=expected):
            self.assertEqual(m.extract_verified_inputs(bundle)[m.MASK_NAME],mask)
            changed=packed({"manifest.json":{"sourceSha256":m.SOURCE_SHA,"reviewedForeground":False,
                "manufacturingValidated":False,"sourceKind":"GENERATED_SYNTHETIC_UNCALIBRATED","masks":[{}, {}, {}, {}]}})
            with self.assertRaises(m.InvalidTransfer):
                m.extract_verified_inputs(packed({m.SOURCE_NAME:source,m.MASK_NAME:changed,
                    "transfer-manifest.json":{"privacy":"PRIVATE_R2_ONLY",
                      "sourceKind":"GENERATED_SYNTHETIC_UNCALIBRATED",
                      "reviewType":"AI_VISUAL_QA_NOT_VENDOR_APPROVAL","files":{
                        m.SOURCE_NAME:expected[m.SOURCE_NAME],
                        m.MASK_NAME:{"bytes":len(changed),"sha256":m.sha(changed)}}}}))


class AiQaReadinessTests(unittest.TestCase):
    def test_new_aiqa_mask_probe_never_invents_ready_gpu(self):
        import tempfile,os
        import readiness_aiqa_readonly as q
        self.assertEqual(q.QA_SHA,m.MASK_SHA)
        self.assertEqual(q.QA_BYTES,m.MASK_SIZE)
        with tempfile.TemporaryDirectory() as d:
            start=os.getcwd()
            os.chdir(d)
            try:
                def fake_main():
                    Path("native-h100-readiness.json").write_text(json.dumps({
                        "status":"NO_GO",
                        "reasons":["IMMUTABLE_APACHE_GPU_BUNDLE_UNVERIFIED"],
                        "input":{"source":"HASH_VERIFIED_FOUR_VIEW",
                                 "mask":"HASH_VERIFIED_DRAFT","reviewed":True},
                        "gpuCreation":0,"providerPost":0,"newModelGenerated":False}))
                with patch.object(q.base,"main",side_effect=fake_main):
                    q.main()
                report=json.loads(Path("native-rapper-aiqa-readiness.json").read_text())
                self.assertEqual(report["status"],"NO_GO")
                self.assertEqual(report["maskAdmission"],"AI_VISUAL_QA_NOT_MANUFACTURING_APPROVED")
                self.assertEqual(report["maskSha256"],m.MASK_SHA)
                self.assertEqual(report["gpuCreation"],0)
            finally:
                os.chdir(start)

if __name__=="__main__":unittest.main()
