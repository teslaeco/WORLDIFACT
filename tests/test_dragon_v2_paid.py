import base64, hashlib, json, unittest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from tools.general3d import dragon_v2_paid as v2
from tools.general3d import native_text_h100_once as core

class Checks(unittest.TestCase):
    def setUp(self):
        self.before = core.CONFIRM, core.PROMPT, core.native_job
    def tearDown(self):
        core.CONFIRM, core.PROMPT, core.native_job = self.before
    def env(self):
        return {'GITHUB_REPOSITORY':'teslaeco/WORLDIFACT','GITHUB_EVENT_NAME':'push',
          'GITHUB_REF':'refs/heads/main','GITHUB_RUN_ATTEMPT':'1','GITHUB_RUN_ID':'39999999999',
          'NATIVE_TEXT_CONFIRMATION':v2.CONFIRM,'NATIVE_TEXT_JOB_ID':v2.JOB,'NATIVE_TEXT_SCOPE':v2.SCOPE,
          'NATIVE_TEXT_APPROVED_IMAGE':'ghcr.io/teslaeco/worldifact-runpod3d@sha256:'+'b'*64,
          'NATIVE_TEXT_REVIEWED_LICENSE':'true','NATIVE_TEXT_CPU_CONTRACT_PASS':'true',
          'NATIVE_TEXT_IMAGE_CPU_VALIDATED':'true','ARTIFACT_BUCKET':'worldifact-artifacts',
          'ARTIFACT_S3_ENDPOINT':'https://test.r2.cloudflarestorage.com',
          'ARTIFACT_ACCESS_KEY_ID':'inert-fixture','ARTIFACT_SECRET_ACCESS_KEY':'inert-fixture'}
    def test_distinct_dragon_and_real_context_required(self):
        e=self.env(); identity=v2.bind(e,now=v2.EXPIRES-1)
        job=core.native_job(identity,1792760000000)
        self.assertEqual(job['jobId'],v2.JOB); self.assertEqual(job['subject'],'dragon')
        self.assertEqual(job['seed'],1042)
        for field,value in [('NATIVE_TEXT_JOB_ID','f9ff09f3-e395-4bc4-ba53-76c26230f830'),
                            ('GITHUB_EVENT_NAME','pull_request'),('GITHUB_RUN_ATTEMPT','2'),
                            ('GITHUB_REF','refs/heads/other'),('NATIVE_TEXT_CONFIRMATION','wrong')]:
            with self.assertRaises(core.Refused): v2.bind({**e,field:value},now=v2.EXPIRES-1)
    def test_expiry_blocks_paid_run_but_not_targeted_cleanup(self):
        with self.assertRaises(core.Refused): v2.bind(self.env(),now=v2.EXPIRES)
        self.assertEqual(v2.bind(self.env(),cleanup=True,now=v2.EXPIRES+1)['job'],v2.JOB)
    def test_one_new_paid_identity_preserves_old_model_and_replay_never_dispatches(self):
        from test_native_text_h100_once import Store, Provider
        e=self.env();v2.bind(e,now=v2.EXPIRES-1)
        store=Store();old='jobs/native-text-pilot-v1/'+v2.SCOPE+'/f9ff09f3-e395-4bc4-ba53-76c26230f830/outputs/game.glb'
        store.blobs[old]=b'original-preserved-fixture'
        provider=Provider(store,e)
        result=core.run(e,api=provider,store=store,clock=lambda:1792760000,sleep=lambda _:None)
        self.assertEqual(result['status'],'GAME_EXPERIMENTAL_REVIEW_REQUIRED')
        self.assertEqual(result['jobId'],v2.JOB)
        self.assertEqual(store.blobs[old],b'original-preserved-fixture')
        self.assertTrue(result['endpointCleanup']['deleted'])
        posts=len([c for c in provider.calls if c[1]=='POST'])
        with self.assertRaises(core.Refused): core.run(e,api=provider,store=store,clock=lambda:1792760000,sleep=lambda _:None)
        self.assertEqual(len([c for c in provider.calls if c[1]=='POST']),posts)
    def test_private_delivery_preserves_exact_glb_and_authenticates_ciphertext(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        public=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
        raw=b'fixture-not-a-live-glb'; report={'bytes':len(raw),'glbSha256':hashlib.sha256(raw).hexdigest()}
        sealed=v2.seal_model(raw,report,public); d=lambda k:base64.b64decode(sealed[k])
        aes=key.decrypt(d('wrappedKey'),padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
        result=json.loads(AESGCM(aes).decrypt(d('nonce'),d('ciphertext'),d('aad')))
        self.assertEqual(base64.b64decode(result['glbBase64']),raw)
        with self.assertRaises(Exception): AESGCM(aes).decrypt(d('nonce'),d('ciphertext')[:-1]+bytes([d('ciphertext')[-1]^1]),d('aad'))
        with self.assertRaises(core.Refused): v2.seal_model(raw+b'x',report,public)

if __name__=='__main__': unittest.main()
