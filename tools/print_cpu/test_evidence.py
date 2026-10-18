"""Meaningful CPU activation, resource, preservation and exact-render input tests."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from tools.print_cpu.execute import CODE_PATHS, DEADLINE, MAX_RUNTIME, SOURCE_PREFIX, SOURCE_SHA, SOURCE_BYTES, EvidenceStore, activation_template, validate_configuration, execute
from tools.print_cpu.neutral_glb import read_neutral
from tools.print_cpu.process_group import run_bounded


class Store:
    def __init__(self):
        self.calls = []
    def put_file(self, key, path, mime):
        self.calls.append(key)
        return {'key': key, 'bytes': path.stat().st_size, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'mime': mime}
    def create_json(self, key, value):
        return True


class CpuEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.hashes = {name: 'a' * 64 for name in CODE_PATHS}
        with patch('tools.print_cpu.execute.digest', return_value='a' * 64):
            self.cfg = activation_template()

    def test_timeout_stops_wrapper_and_its_descendant(self):
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'child.pid'
            child = "import os,time;from pathlib import Path;Path(" + repr(str(marker)) + ").write_text(str(os.getpid()));time.sleep(60)"
            parent = "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c'," + repr(child) + "]);time.sleep(60)"
            with self.assertRaises(subprocess.TimeoutExpired):
                run_bounded([sys.executable, '-c', parent], timeout=.5, capture_output=True, text=True)
            self.assertTrue(marker.exists())
            state = Path('/proc') / marker.read_text() / 'stat'
            self.assertTrue(not state.exists() or state.read_text().split()[2] == 'Z')

    def test_owner_deadline_rejects_late_start_including_preservation_reserve(self):
        validate_configuration(self.cfg, now=DEADLINE - MAX_RUNTIME - 301, code_hashes=self.hashes)
        with self.assertRaisesRegex(ValueError, 'INSUFFICIENT_TIME'):
            validate_configuration(self.cfg, now=DEADLINE - MAX_RUNTIME - 299, code_hashes=self.hashes)

    def test_existing_candidate_claim_stops_before_download_or_cpu_execution(self):
        class ClaimedStore:
            def read(self, key, limit):
                if key.endswith('independent-cleanup.json'):
                    return b'{"deleted":true}'
                return json.dumps({'artifact': {'key': SOURCE_PREFIX + 'outputs/game.glb',
                    'sha256': SOURCE_SHA, 'bytes': SOURCE_BYTES}}).encode()
            def create_json(self, key, value):
                return False
        with tempfile.TemporaryDirectory() as temporary:
            marker = Path(temporary) / 'activation.json'
            marker.write_text('{}')
            env = {'GITHUB_REPOSITORY': 'teslaeco/WORLDIFACT', 'GITHUB_RUN_ATTEMPT': '1',
                'GITHUB_REF': 'refs/heads/codex/robot-four-view-adapter', 'GITHUB_EVENT_NAME': 'push',
                'GITHUB_RUN_ID': '123', 'GITHUB_SHA': 'a' * 40}
            with patch.dict(os.environ, env), patch('tools.print_cpu.execute.ACTIVATION', marker), \
                    patch('tools.print_cpu.execute.validate_configuration', return_value=self.cfg), \
                    patch('tools.print_cpu.execute.S3Store.from_env', return_value=ClaimedStore()), \
                    patch('tools.print_cpu.execute.download') as download, \
                    patch('tools.print_cpu.execute.run_bounded') as run:
                with self.assertRaisesRegex(ValueError, 'CPU_VARIANT_ALREADY_CLAIMED'):
                    execute('robot-core-detail-200')
                download.assert_not_called()
                run.assert_not_called()

    def test_changed_source_or_refinement_scope_is_rejected(self):
        for name, value in [('sourceSha256', 'b' * 64), ('maxRefinementPasses', 3), ('gpuRequestsAllowed', True)]:
            modified = {**self.cfg, name: value}
            with self.assertRaises(ValueError):
                validate_configuration(modified, now=0, code_hashes=self.hashes)

    def test_missing_or_changed_execution_code_is_rejected(self):
        changed = dict(self.hashes)
        changed.pop(CODE_PATHS[0])
        with self.assertRaisesRegex(ValueError, 'CPU_CODE_CHANGED'):
            validate_configuration({**self.cfg, 'codeSha256': changed}, now=0, code_hashes=self.hashes)

    def test_checkpoint_keeps_prior_mutated_reports_and_deduplicates_identical_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            report = root / 'repair-qa.json'
            report.write_text('{"stage":1}')
            store = Store()
            evidence = EvidenceStore(store, 'private/')
            first = evidence.preserve(report)
            self.assertEqual(evidence.preserve(report), first)
            report.write_text('{"stage":2}')
            second = evidence.preserve(report)
            self.assertNotEqual(first['key'], second['key'])
            self.assertEqual(len(store.calls), 2)
            self.assertEqual(len(evidence.items), 2)

    def test_ambiguous_upload_is_not_retried_and_other_files_are_preserved(self):
        class FailingStore(Store):
            def put_file(self, key, path, mime):
                if path.name == 'first.json':
                    self.calls.append(key)
                    raise TimeoutError('uncertain acknowledgement')
                return super().put_file(key, path, mime)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'first.json').write_text('{"stage":1}')
            (root / 'second.json').write_text('{"stage":2}')
            store = FailingStore()
            evidence = EvidenceStore(store, 'private/')
            with self.assertRaisesRegex(ValueError, 'PRESERVATION_INCOMPLETE'):
                evidence.phase(root, 'initial')
            saved = evidence.phase(root, 'final', strict=False)
            self.assertEqual(set(saved), {'second.json'})
            self.assertEqual(len(store.calls), 2)
            self.assertEqual(len(evidence.errors), 2)

    def test_symlink_is_not_uploaded(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'actual').write_text('secret')
            (root / 'link.json').symlink_to(root / 'actual')
            store = Store()
            with self.assertRaisesRegex(ValueError, 'UNSAFE_CPU_FILE'):
                EvidenceStore(store, 'private/').preserve(root / 'link.json')
            self.assertEqual(store.calls, [])

    @staticmethod
    def glb(path, *, duplicate_instance=False, external=False):
        vertices = np.array([[0, 0, 0], [.1, 0, 0], [0, .2, 0], [0, 0, .1]], dtype='<f4')
        faces = np.array([0, 2, 1, 0, 1, 3, 1, 2, 3, 2, 0, 3], dtype='<u4')
        binary = vertices.tobytes() + faces.tobytes()
        doc = {'asset': {'version': '2.0'}, 'buffers': [{'byteLength': len(binary)}],
            'bufferViews': [{'buffer': 0, 'byteLength': 48}, {'buffer': 0, 'byteOffset': 48, 'byteLength': 48}],
            'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': 4, 'type': 'VEC3'},
                          {'bufferView': 1, 'componentType': 5125, 'count': 12, 'type': 'SCALAR'}],
            'meshes': [{'primitives': [{'attributes': {'POSITION': 0}, 'indices': 1}]}],
            'nodes': [{'mesh': 0}], 'scenes': [{'nodes': [0]}], 'scene': 0}
        if duplicate_instance:
            doc['nodes'].append({'mesh': 0})
        if external:
            doc['buffers'][0]['uri'] = 'https://invalid.example/model.bin'
        encoded = json.dumps(doc).encode()
        encoded += b' ' * (-len(encoded) % 4)
        raw = struct.pack('<III', 0x46546c67, 2, 28 + len(encoded) + len(binary)) + struct.pack('<II', len(encoded), 0x4e4f534a) + encoded + struct.pack('<II', len(binary), 0x004e4942) + binary
        path.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def test_renderer_preserves_exact_geometry_and_rejects_hidden_instances(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'make.glb'
            identity = self.glb(path)
            xyz, faces = read_neutral(path, identity, 4)
            np.testing.assert_allclose(xyz[2], [0, 0, .2], atol=1e-8)
            self.assertEqual(len(faces), 12)
            identity = self.glb(path, duplicate_instance=True)
            with self.assertRaisesRegex(ValueError, 'EXACTLY_ONE_MESH_INSTANCE'):
                read_neutral(path, identity, 4)

    def test_renderer_rejects_external_resources_and_mismatched_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'make.glb'
            identity = self.glb(path, external=True)
            with self.assertRaisesRegex(ValueError, 'GLB_EMBEDDED_BUFFER'):
                read_neutral(path, identity, 4)
            with self.assertRaisesRegex(ValueError, 'GLB_IDENTITY'):
                read_neutral(path, '0' * 64, 4)


if __name__ == '__main__':
    unittest.main()
