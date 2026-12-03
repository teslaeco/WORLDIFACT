import base64
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import control
import oracle

KEY='ssh-ed25519 '+base64.b64encode(bytes.fromhex('0000000b')+b'ssh-ed25519'+bytes.fromhex('00000020')+bytes(range(32))).decode()
POD={'id':oracle.POD,'name':'worldifact-unreal-login-restore','gpu':{'id':'NVIDIA A40','count':1},'disk':240,
     'status':'EXITED','actions':['start'],'cost':.59}


class ControllerTests(TestCase):
    def test_budget_is_atomic_and_cumulative(self):
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            oracle.reserve(folder,'1',180,1000)
            with self.assertRaisesRegex(ValueError,'already reserved'): oracle.reserve(folder,'2',60,1100)
            with self.assertRaisesRegex(ValueError,'already reserved'): oracle.reserve(folder,'1',60,20000)
            oracle.reserve(folder,'2',180,20000)
            with self.assertRaisesRegex(ValueError,'USD 10'): oracle.reserve(folder,'3',180,40000)
            self.assertLessEqual(oracle.report(folder)['reservedCents'],1000)

    def test_wrong_host_or_price_rejected(self):
        for changed in ({'id':'wrong'},{'cost':float('nan')},{'cost':0},{'cost':.81},{'disk':60},{'gpu':{'count':0}}):
            with self.assertRaises(ValueError): control.check_pod(POD | changed,quote=True)

    def test_a_second_start_preserves_current_session(self):
        archive=mock.Mock()
        with mock.patch.object(control,'request',return_value=POD|{'status':'RUNNING'}) as req:
            control.start(archive,30,'coast','999')
            req.assert_called_once_with()
            archive.assert_not_called()

    def test_stop_different_session_forbidden(self):
        current={'start':1000,'deadline':3000,'activeRequest':'2'}
        self.assertFalse(control.owned_live(POD|{'status':'RUNNING','startedAt':'1970-01-01T02:00:00Z'},current))
        self.assertTrue(control.owned_live(POD|{'status':'RUNNING','startedAt':'1970-01-01T00:16:51Z'},current))
        self.assertFalse(control.owned_live(POD,{'activeRequest':None}))

    def test_failed_bootstrap_stops_the_paid_pod(self):
        obs=mock.Mock(side_effect=[{'deadline':7777777777,'key':KEY},{'success':True}])
        started=POD|{'status':'RUNNING','ssh':{'direct':{'host':'8.8.8.8','port':2222,'username':'root'}}}
        with mock.patch.object(control,'request',side_effect=[POD,POD,{},started,{'exitCode':1}]), \
                mock.patch.object(control,'until'), mock.patch.object(control,'stop') as stop:
            with self.assertRaisesRegex(RuntimeError,'watchdog'): control.start(obs,60,'coast','88')
            stop.assert_called_once()

    def test_host_pins_and_key_validation(self):
        with TemporaryDirectory() as temp:
            folder=Path(temp)
            with self.assertRaises(ValueError): oracle.configure_session(folder,KEY,'127.0.0.1',22)
            cfg,alias=oracle.configure_session(folder,KEY+' comment','8.8.8.8',2222)
            self.assertIn('StrictHostKeyChecking yes',cfg.read_text())
            self.assertEqual((folder/'known_hosts').read_text(),f'{alias} {KEY}\n')
        for invalid in ('ssh-ed25519 AAAA','ssh-rsa AAAA',''):
            with self.assertRaises(ValueError): oracle.public_key(invalid)

    def test_older_dispatch_cannot_close_new_owner(self):
        with TemporaryDirectory() as tmp, mock.patch('oracle.time.time', return_value=1000):
            folder=Path(tmp)
            oracle.reserve(folder,'101',30,1000)
            oracle.change_lease(folder,'101','claim')
            self.assertEqual(oracle.report(folder)['activeRequest'],'101')
            oracle.change_lease(folder,'101','close')
            oracle.reserve(folder,'102',30,1030)
            with self.assertRaises(ValueError): oracle.change_lease(folder,'101','close')
            self.assertIsNone(oracle.report(folder)['activeRequest'])
