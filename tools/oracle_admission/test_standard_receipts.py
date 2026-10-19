import hashlib
import json
import unittest
import tempfile
from pathlib import Path

import install_standard_admission as installer

import standard_receipts as target


def raw(value):
    return (json.dumps(value, sort_keys=True, indent=2) + '\n').encode()


def sha(value):
    return hashlib.sha256(value).hexdigest()


def fixture():
    proofs = {}
    for name,(revision,coverage) in target.CHAIN_LAYOUT.items():
        proofs[name] = raw({
            'revision': revision,
            'sha256': {key: target.CURRENT[key] for key in coverage},
            'maintenance_fence': 'pidfd-origin-terminal-consent-v2',
            'cancelled_cleanup_interruption_approved': False,
            'offline_generic_pipeline': True,
            'offline_cabinet_pipeline': True,
            'offline_standard_pipeline': True,
            'preserve_history': 'unchanged',
        })
    proofs[target.GENERIC_RECEIPT] = raw({'fixture': 'generic-kept-byte-for-byte'})
    proofs[target.GUARD_RECEIPT] = raw({'fixture': 'guard-kept-byte-for-byte'})
    proofs[target.CONSTRUCTION_RECEIPT] = raw({
        'revision': 'worldifact-standard-construction-v1',
        'sha256': {key: target.CURRENT[key] for key in target.SOURCES},
        'receipt_sha256': {name: sha(proofs[name]) for name in target.CHAIN_RECEIPTS},
        **{gate: True for gate in target.GATES},
    })
    proofs[target.MODEL_RECEIPT] = raw({
        'revision': 'studio-execution-v1',
        'sha256': {key: target.CURRENT[key] for key in ('server.py','codex_runner.py','studio_execution.py')},
        'construction_receipt_sha256': sha(proofs[target.CONSTRUCTION_RECEIPT]),
        'offline_model_pipeline': True,
        'models': ['astra','sol','luna'],
        'modes': ['standard','fast'],
    })
    return proofs


class StandardReceiptRebindTests(unittest.TestCase):
    def changed(self):
        return {
            'server.py': b'# standard successor server\n',
            'durable_admission.py': b'# standard successor admission\n',
        }

    def test_rebind_updates_complete_server_bound_chain(self):
        originals = fixture()
        target.validate_current(originals)
        changed = self.changed()
        values = target.rebound(originals, changed)
        self.assertEqual(set(values), target.WRITES)
        target.validate_rebound(originals, changed, values)
        server = sha(changed['server.py'])
        for name,(_revision,coverage) in target.CHAIN_LAYOUT.items():
            proof = target.decode(values[name])
            if 'server.py' in coverage:
                self.assertEqual(proof['sha256']['server.py'], server)
        construction = target.decode(values[target.CONSTRUCTION_RECEIPT])
        self.assertEqual(construction['sha256']['server.py'], server)
        model = target.decode(values[target.MODEL_RECEIPT])
        self.assertEqual(model['sha256']['server.py'], server)

    def test_guard_and_generic_are_never_rewritten(self):
        originals = fixture()
        values = target.rebound(originals, self.changed())
        self.assertNotIn(target.GUARD_RECEIPT, values)
        self.assertNotIn(target.GENERIC_RECEIPT, values)
        combined = {name:(values[name] if name in values else originals[name]) for name in target.ALL_RECEIPTS}
        self.assertEqual(combined[target.GUARD_RECEIPT], originals[target.GUARD_RECEIPT])
        self.assertEqual(combined[target.GENERIC_RECEIPT], originals[target.GENERIC_RECEIPT])

    def test_tampered_predecessor_receipt_is_refused(self):
        originals = fixture()
        proof = target.decode(originals['.worldifact-standard-context.json'])
        proof['sha256']['server.py'] = '0' * 64
        originals['.worldifact-standard-context.json'] = raw(proof)
        with self.assertRaises(target.ReceiptError):
            target.validate_current(originals)


    def test_installed_complete_chain_verified_using_only_changed_write_set(self):
        originals = fixture()
        changed = self.changed()
        rebound = target.rebound(originals, changed)
        with tempfile.TemporaryDirectory(prefix='standard-readback-') as temp:
            root = Path(temp)
            for name, raw in originals.items():
                destination = root / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(rebound.get(name, raw))
            all_installed = installer.verify_installed_chain(root, originals, changed, rebound)
            self.assertEqual(set(all_installed), target.ALL_RECEIPTS)
            self.assertEqual({name:all_installed[name] for name in target.WRITES}, rebound)
            with self.assertRaisesRegex(target.ReceiptError, 'receipt_write_set_invalid'):
                target.validate_rebound(originals, changed, all_installed)

    def test_installed_readback_refuses_changed_and_immutable_tampering(self):
        originals = fixture()
        changed = self.changed()
        rebound = target.rebound(originals, changed)
        with tempfile.TemporaryDirectory(prefix='standard-readback-') as temp:
            root = Path(temp)
            for name, raw in originals.items():
                destination = root / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(rebound.get(name, raw))
            write_name = next(iter(sorted(target.WRITES)))
            (root / write_name).write_bytes(b'{"tampered":true}\n')
            with self.assertRaisesRegex(installer.InstallError, 'receipt_readback_mismatch'):
                installer.verify_installed_chain(root, originals, changed, rebound)
            (root / write_name).write_bytes(rebound[write_name])
            (root / target.GUARD_RECEIPT).write_bytes(b'{"tampered":true}\n')
            with self.assertRaisesRegex(installer.InstallError, 'immutable_receipt_readback_mismatch'):
                installer.verify_installed_chain(root, originals, changed, rebound)


if __name__ == '__main__':
    unittest.main()
