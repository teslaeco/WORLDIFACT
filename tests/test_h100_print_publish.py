"""Offline publication gates and exact transport using real fixture file bytes.

The tetrahedron and synthetic 8192 atlas are test fixtures. They are never an
H100 result, source-fidelity evidence, a publication activation or print proof.
"""
import copy
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))
from tools.runpod_h100_print import publish as publication
import test_h100_print_collect as recovery_fixtures


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()


def run_git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL).decode().strip()


def initialize_git(root):
    run_git(root, 'init', '-b', 'main')
    run_git(root, 'config', 'user.email', 'offline-fixture@example.invalid')
    run_git(root, 'config', 'user.name', 'Offline publication fixture')


def commit(root, message):
    run_git(root, 'add', '.')
    run_git(root, 'commit', '-m', message)
    return run_git(root, 'rev-parse', 'HEAD')


class H100PrintPublishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recovery_fixtures.H100PrintCollectTests.setUpClass()
        cls.fixture_owner = recovery_fixtures.H100PrintCollectTests()

    def fixture(self, directory, *, make=False):
        root = Path(directory)
        cfg, client, receipts, artifacts = self.fixture_owner.fixture(make=make)
        cfg['printProfile'].update(minWallMm=2.5, minFeatureMm=1.6, clearanceMm=.5)
        flags = dict.fromkeys(publication.collect.APPROVALS, False)
        cfg.update(image='ghcr.io/teslaeco/worldifact-runpod3d@sha256:' + 'c' * 64,
                   imageSourceCommit='a' * 40, imageBuildRunId='12345')
        native_sha = artifacts['raw/original.glb']['sha256']
        geometry = {'topologyPassed': True, 'componentCount': 1, 'checks': {'boundaryEdges': {'count': 0}},
                    'boundsMm': [[0, -200, 0], [200, 0, 200]], 'dimensionsMm': [200, 200, 200]}
        qa = json.loads(client.objects['outputs/qa.json'][0])
        qa.update(sourceSha256=native_sha, triangles=4, printProfile=cfg['printProfile'], gameGeometry=geometry,
                  makeStatus='REVIEW_REQUIRED' if make else 'REFUSED', makeArtifactsExported=make)
        print_qa = json.loads(client.objects['outputs/print-qa.json'][0])
        print_qa.update(sourceSha256=native_sha, printProfile=cfg['printProfile'])
        if make:
            print_qa['makeGeometry'].update(componentCount=1, checks={'boundaryEdges': {'count': 0}})
            print_qa['wallThickness'] = {'status': 'UNKNOWN', 'minimumSampledMm': 3.0, 'exhaustive': False}
        else:
            print_qa['refusalReason'] = 'OFFLINE_FIXTURE_REFUSAL'
        # Exact current exporter schema: GAME topology is unchanged; its UVs
        # and scale are deliberately changed and must not be mislabeled.
        scene = {**flags, 'sourceSha256': native_sha, 'sourceTopologyChangedForGame': False,
                 'targetHeightMm': 200, 'supplierScaleConfirmed': False,
                 'nativeUvCorrection': 'V_TO_ONE_MINUS_V_ONCE', 'uvCornersCorrected': 12}
        for name, value in (('outputs/qa.json', qa), ('outputs/print-qa.json', print_qa),
                            ('outputs/scene-report.json', scene)):
            raw = encode(value)
            artifacts[name] = {'key': publication.collect.PREFIX + name, 'bytes': len(raw),
                               'sha256': publication.digest(raw), 'mime': 'application/json'}
            client.objects[name] = (raw, 'application/json', {'sha256': publication.digest(raw)})
        final = receipts['result.json']
        final.update(experiment='H100_PRINT_V1', artifacts=list(artifacts.values()))
        final['textureEvidence'] = copy.deepcopy(final['textureEvidence'])
        final['textureEvidence']['sourceSha256'] = final['referenceSha256']
        raw_final = encode(final)
        client.objects['result.json'] = (raw_final, 'application/json', {})
        source_cfg = copy.deepcopy(cfg)
        source_cfg.update(image=None, imageSourceCommit=None, imageBuildRunId=None)
        source_cfg['printProfile'].update(minWallMm=1.8, minFeatureMm=1.2, clearanceMm=.3)
        source_raw = encode(source_cfg)
        reviewed = {'id': publication.EXPERIMENT_ID, 'sourceManifestSha256': publication.digest(source_raw),
                    'printProfile': cfg['printProfile'], 'fixtureOnly': True}
        review_raw = encode(reviewed)
        cfg['reviewManifestSha256'] = publication.digest(review_raw)
        activation = {'id': publication.EXPERIMENT_ID, 'enabled': True, 'sourceManifestSha256': publication.digest(source_raw),
                      'reviewManifestSha256': cfg['reviewManifestSha256'],
                      'image': cfg['image'], 'imageSourceCommit': cfg['imageSourceCommit'], 'imageBuildRunId': cfg['imageBuildRunId']}
        run_raw = encode(activation)
        for name, raw in ((publication.SOURCE, source_raw), (publication.REVIEW, review_raw), (publication.RUN, run_raw)):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes(raw)
        viewer_specs = []
        for name in publication.VIEWER_FILES:
            target = root / publication.PUBLIC_PATH / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / publication.PUBLIC_PATH / name, target)
            viewer_specs.append({'name': name, 'bytes': target.stat().st_size, 'sha256': publication.file_digest(target)})
        gallery = root / publication.GALLERY_FILE
        gallery.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / publication.GALLERY_FILE, gallery)
        selected = publication.PUBLIC_BASE | (publication.PUBLIC_MAKE if make else frozenset())
        paths, evidence = {}, {}
        for name in selected | publication.EVIDENCE_NAMES:
            path = root / 'recovered' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(client.objects[name][0])
            paths[name] = path
            evidence[name] = publication.collect.validate_file(path, name, cfg)
        actual_qa = publication.selected_qa(paths, evidence, final, cfg, artifacts)
        metadata = lambda names: [{'name': name, 'bytes': artifacts[name]['bytes'], 'sha256': artifacts[name]['sha256']}
                                   for name in sorted(names)]
        marker = {'schemaVersion': 1, 'id': publication.EXPERIMENT_ID, 'enabled': True,
            'scope': publication.FIXED_SCOPE, 'jobId': publication.FIXED_JOB_ID,
            'reviewedCodeCommit': 'b' * 40, 'sourceManifestSha256': publication.digest(source_raw),
            'reviewManifestSha256': cfg['reviewManifestSha256'],
            'runActivationSha256': publication.digest(run_raw), 'image': cfg['image'],
            'imageSourceCommit': cfg['imageSourceCommit'], 'imageBuildRunId': cfg['imageBuildRunId'],
            'imageReceiptSha256': 'd' * 64, 'executionRunId': '23456', 'executionSourceCommit': 'e' * 40,
            'resultSha256': publication.digest(raw_final), 'evidenceFiles': metadata(publication.EVIDENCE_NAMES),
            'assets': metadata(selected), 'viewerFiles': viewer_specs, 'qa': actual_qa,
            'galleryEntry': {'name': publication.GALLERY_FILE, 'bytes': gallery.stat().st_size,
                             'sha256': publication.file_digest(gallery)},
            'publicationReview': {'accepted': True, 'reviewedAt': '2026-10-17T00:00:00Z',
                'reviewedBy': 'OFFLINE TEST FIXTURE; NOT A REAL REVIEW',
                'reviewedAssetSha256': [artifacts[name]['sha256'] for name in sorted(selected)]},
            'display': {'title': 'Offline publication fixture', 'summary': 'Test only; never deploy.', 'notes': []}}
        common = {'batch': publication.EXPERIMENT_ID, 'jobId': publication.FIXED_JOB_ID, 'scope': publication.FIXED_SCOPE}
        claim = {**common, 'githubRunId': marker['executionRunId'], 'image': cfg['image'], 'fingerprint': final['fingerprint'],
                 'reviewManifestSha256': cfg['reviewManifestSha256'], 'printProfile': cfg['printProfile'],
                 'sourceManifestSha256': marker['sourceManifestSha256'], 'imageReceiptSha256': marker['imageReceiptSha256']}
        execution = {**common, 'githubRunId': marker['executionRunId'], 'image': cfg['image'], 'fingerprint': final['fingerprint'],
                     'reviewManifestSha256': cfg['reviewManifestSha256'], 'printProfile': cfg['printProfile'],
                     **{key: final[key] for key in ('gpuEvidence', 'textureEvidence', 'gameTextureEvidence')},
                     'status': 'EXPORTED_REVIEW_REQUIRED', 'endpointId': 'testEndpoint123'}
        cleanup = {**common, 'identity': {**common, 'githubRunId': marker['executionRunId'], 'image': cfg['image'],
                    'endpointId': 'testEndpoint123'}, 'cleanup': {'deleted': True, 'endpointId': 'testEndpoint123'}}
        for name, value in (('operator-run-claim.json', claim), ('operator-execution.json', execution), ('operator-cleanup.json', cleanup)):
            client.objects[name] = (encode(value), 'application/json', {})
        (root / publication.MARKER).write_bytes(encode(marker))
        return cfg, client, marker, source_raw, run_raw, paths, evidence, final, artifacts

    def test_real_game_8192_png_and_refused_make_package_excludes_all_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg, client, marker, source_raw, run_raw, *_ = self.fixture(root)
            publication.validate_marker(marker, source_raw, run_raw, root)
            out = root / 'public-package'
            receipt = publication.build_package(client, marker, cfg, out, root)
            manifest = publication.verify_package(out, receipt['files'])
            self.assertEqual(manifest['models']['game']['texture']['width'], 8192)
            self.assertEqual(manifest['models']['make']['status'], 'REFUSED')
            self.assertIsNone(manifest['models']['make']['asset'])
            self.assertTrue(all(value is False for value in manifest['approvals'].values()))
            expected_reads = publication.PUBLIC_BASE | publication.EVIDENCE_NAMES | {
                'result.json', 'operator-run-claim.json', 'operator-execution.json', 'operator-cleanup.json'}
            self.assertEqual(set(client.reads), expected_reads)
            serialized = (out / 'manifest.json').read_text()
            self.assertNotIn('DO_NOT_PUBLISH_THIS_PLAN', serialized)
            self.assertNotIn('reference.png', serialized)
            self.assertNotIn('source.blend', serialized)
            self.assertFalse(receipt['privateSourcesPublished'])

    def test_complete_make_group_uses_actual_gltf_dimensions(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg, client, marker, *_ = self.fixture(root, make=True)
            receipt = publication.build_package(client, marker, cfg, root / 'package', root)
            manifest = publication.verify_package(root / 'package', receipt['files'])
            make = manifest['models']['make']
            self.assertEqual(set(make['downloads']), {'stl', 'threeMf', 'blend'})
            self.assertEqual(make['triangles'], 4)
            self.assertEqual(make['thickness']['status'], 'UNKNOWN')
            self.assertTrue(make['downloads']['blend']['filename'].startswith('make-'))
            self.assertAlmostEqual(make['dimensionsMm'][1], 200, places=3)

    def test_marker_requires_actual_review_and_all_exact_reviewed_assets(self):
        with tempfile.TemporaryDirectory() as folder:
            _, _, marker, source, run, *_ = self.fixture(folder)
            for mutate, code in (
                (lambda item: item['publicationReview'].update(accepted=False), 'ACTUAL_VISUAL_PUBLICATION_REVIEW_REQUIRED'),
                (lambda item: item['publicationReview']['reviewedAssetSha256'].pop(), 'VISUAL_REVIEW_DOES_NOT_BIND_ALL_PUBLIC_ASSETS'),
                (lambda item: item.update(sourceManifestSha256='0' * 64), 'PUBLICATION_SOURCE_OR_RUN_CHANGED'),
                (lambda item: item.update(runActivationSha256='1' * 64), 'PUBLICATION_SOURCE_OR_RUN_CHANGED'),
                (lambda item: item.update(reviewManifestSha256='2' * 64), 'PUBLICATION_SOURCE_REVIEW_CHANGED'),
            ):
                changed = copy.deepcopy(marker)
                mutate(changed)
                with self.assertRaisesRegex(ValueError, code):
                    publication.validate_marker(changed, source, run, folder)

    def test_private_or_incomplete_make_selection_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            _, _, marker, source, run, *_ = self.fixture(folder)
            for private in ('raw/original.glb', 'raw/decoder.npz', 'outputs/source.blend', 'reference.png',
                            '../outputs/game.glb', 'outputs/astra-response.json'):
                altered = copy.deepcopy(marker)
                altered['assets'][0]['name'] = private
                with self.assertRaisesRegex(ValueError, 'PRIVATE_OR_DUPLICATE_FILE_REJECTED'):
                    publication.validate_marker(altered, source, run, folder)
            marker['assets'].append({'name': 'outputs/make.glb', 'bytes': 123, 'sha256': 'f' * 64})
            with self.assertRaisesRegex(ValueError, 'PUBLIC_DERIVATIVE_SET_INCOMPLETE'):
                publication.validate_marker(marker, source, run, folder)

    def test_changed_viewer_cannot_receive_production_credentials(self):
        with tempfile.TemporaryDirectory() as folder:
            _, _, marker, source, run, *_ = self.fixture(folder)
            (Path(folder) / publication.PUBLIC_PATH / 'experiment-viewer.js').write_text('changed')
            with self.assertRaisesRegex(ValueError, 'REVIEWED_VIEWER_CHANGED'):
                publication.validate_marker(marker, source, run, folder)

    def test_actual_exporter_scene_schema_and_observed_qa_values_are_required(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg, _, marker, _, _, paths, evidence, final, artifacts = self.fixture(folder)
            scene_path = paths['outputs/scene-report.json']
            scene = json.loads(scene_path.read_bytes())
            self.assertIn('sourceTopologyChangedForGame', scene)
            self.assertNotIn('sourceGeometryEditedForGame', scene)
            publication.selected_qa(paths, evidence, final, cfg, artifacts)
            scene['sourceTopologyChangedForGame'] = True
            scene_path.write_bytes(encode(scene))
            with self.assertRaisesRegex(ValueError, 'GAME_QA_PROFILE_CHANGED'):
                publication.selected_qa(paths, evidence, final, cfg, artifacts)
            marker['qa']['game']['triangles'] += 1
            with self.assertRaisesRegex(ValueError, 'REVIEWED_QA_VALUES_CHANGED'):
                publication.manifest_from(marker, {}, {'game': {}, 'make': {}})

    def test_source_review_and_effective_b2b_profile_cannot_be_downgraded(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg, client, marker, _, _, paths, evidence, final, artifacts = self.fixture(folder)
            changed = copy.deepcopy(cfg)
            changed['printProfile'].update(minWallMm=1.8, minFeatureMm=1.2, clearanceMm=.3)
            with self.assertRaisesRegex(ValueError, 'CONFIRMED_B2B_PILOT_PROFILE_REQUIRED'):
                publication.selected_qa(paths, evidence, final, changed, artifacts)
            execution = json.loads(client.objects['operator-execution.json'][0])
            execution['reviewManifestSha256'] = '0' * 64
            client.objects['operator-execution.json'] = (encode(execution), 'application/json', {})
            with self.assertRaisesRegex(ValueError, 'OPERATOR_SOURCE_RUN_CHANGED'):
                publication.verify_receipts(client, marker, cfg)

    def test_cleanup_identity_and_final_result_changes_refuse_publication(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg, client, marker, *_ = self.fixture(folder)
            publication.verify_receipts(client, marker, cfg)
            changed = json.loads(client.objects['operator-cleanup.json'][0])
            changed['cleanup']['deleted'] = False
            client.objects['operator-cleanup.json'] = (encode(changed), 'application/json', {})
            with self.assertRaisesRegex(ValueError, 'H100_ENDPOINT_CLEANUP_NOT_CONFIRMED'):
                publication.verify_receipts(client, marker, cfg)
            marker['resultSha256'] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'REVIEWED_RESULT_CHANGED'):
                publication.verify_receipts(client, marker, cfg)

    def test_exact_real_static_size_boundary_and_ordered_part_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'input.glb'
            # Binary transport fixture, deliberately not claimed to be geometry.
            data = bytes(range(256)) * (publication.PART_BYTES // 256) + b'last-part'
            source.write_bytes(data)
            (root / 'assets').mkdir()
            spec = {'name': 'outputs/game.glb', 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
            result = publication.package_asset(source, spec, root / 'assets')
            self.assertNotIn('path', result)
            self.assertEqual([part['bytes'] for part in result['parts']], [publication.PART_BYTES, 9])
            joined = b''.join((root / part['path']).read_bytes() for part in result['parts'])
            self.assertEqual(joined, data)
            self.assertEqual(hashlib.sha256(joined).hexdigest(), result['sha256'])
            for index, part in enumerate(result['parts']):
                self.assertTrue(part['path'].endswith(f'.part-{index:04}'))
                self.assertEqual(publication.file_digest(root / part['path']), part['sha256'])

    def test_direct_and_chunked_renderer_rules_and_changed_transport_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'assets').mkdir()
            source = root / 'input'
            source.write_bytes(b'12345678')
            spec = {'name': 'outputs/game.glb', 'bytes': 8, 'sha256': publication.digest(b'12345678')}
            direct = publication.package_asset(source, spec, root / 'assets', part_bytes=8)
            self.assertIn('path', direct)
            (root / 'assets' / direct['filename']).unlink()
            source.write_bytes(b'changed!')
            with self.assertRaisesRegex(ValueError, 'PUBLIC_ASSET_HASH_CHANGED'):
                publication.package_asset(source, spec, root / 'assets', part_bytes=8)
            render_spec = {'name': 'outputs/pbr_front.png', 'bytes': 8, 'sha256': publication.digest(b'changed!')}
            with self.assertRaisesRegex(ValueError, 'RENDER_CANNOT_BE_CHUNKED'):
                publication.package_asset(source, render_spec, root / 'assets', part_bytes=4)

    def test_workflow_run_receipt_must_bind_success_source_and_review_time(self):
        marker = {'imageBuildRunId': '123', 'imageSourceCommit': 'a' * 40,
                  'publicationReview': {'reviewedAt': '2026-10-17T01:00:00Z'}}
        value = {'id': 123, 'repository': {'full_name': 'teslaeco/WORLDIFACT'},
                 'head_repository': {'full_name': 'teslaeco/WORLDIFACT'}, 'head_sha': 'a' * 40,
                 'path': '.github/workflows/h100-print-image.yml', 'head_branch': 'codex/h100-print-experiment-v1',
                 'event': 'push', 'run_attempt': 1, 'status': 'completed', 'conclusion': 'success',
                 'updated_at': '2026-10-17T00:30:00Z'}
        publication.validate_workflow_run(value, marker, 'image')
        for key, invalid in (('head_sha', 'b' * 40), ('event', 'pull_request'), ('run_attempt', 2),
                             ('conclusion', 'failure'), ('head_branch', 'main'), ('path', '.github/workflows/other.yml')):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'SUCCESSFUL_SOURCE_BOUND_WORKFLOW_REQUIRED'):
                publication.validate_workflow_run({**value, key: invalid}, marker, 'image')
        with self.assertRaisesRegex(ValueError, 'PUBLICATION_REVIEW_PRECEDES_COMPLETED_RUN'):
            publication.validate_workflow_run({**value, 'updated_at': '2026-10-17T02:00:00Z'}, marker, 'image')

    def test_new_marker_must_be_only_added_file_in_real_git_history(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            initialize_git(root)
            (root / 'base.txt').write_text('reviewed code')
            ancestor = commit(root, 'initial code')
            _, _, marker, *_ = self.fixture(root)
            (root / 'recovered').rename(root / 'fixture-recovered')
            marker['executionSourceCommit'] = ancestor
            (root / publication.MARKER).unlink()
            before = commit(root, 'reviewed source and publication code')
            marker['reviewedCodeCommit'] = before
            (root / publication.MARKER).write_bytes(encode(marker))
            after = commit(root, 'activate only inspected publication')
            event = root / 'event.json'
            event.write_bytes(encode({'before': before, 'after': after}))
            environment = {'GITHUB_EVENT_NAME': 'push', 'GITHUB_REPOSITORY': 'teslaeco/WORLDIFACT',
                'GITHUB_REF': 'refs/heads/main', 'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_RUN_ID': '34567',
                'GITHUB_SHA': after, 'GITHUB_EVENT_PATH': str(event)}
            publication.activation_gate(environment, root)
            with self.assertRaisesRegex(ValueError, 'FIRST_ATTEMPT_MAIN_PUBLICATION_REQUIRED'):
                publication.activation_gate({**environment, 'GITHUB_RUN_ATTEMPT': '2'}, root)
            (root / 'backend-change.txt').write_text('unrelated change')
            altered_after = commit(root, 'unrelated source change')
            event.write_bytes(encode({'before': before, 'after': altered_after}))
            with self.assertRaisesRegex(ValueError, 'PUBLICATION_MUST_ONLY_ADD_ITS_NEW_MARKER'):
                publication.activation_gate({**environment, 'GITHUB_SHA': altered_after}, root)

    def test_composed_application_preserves_backend_and_old_overlay_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg, client, marker, *_ = self.fixture(root / 'reviewed')
            package = root / 'package'
            receipt = publication.build_package(client, marker, cfg, package, root / 'reviewed')
            release, overlay = root / 'release', root / 'overlay'
            release.mkdir(); overlay.mkdir()
            for directory in (release, overlay):
                initialize_git(directory)
                (directory / 'server').mkdir()
                (directory / 'server/auth.ts').write_text('preserved authentication and billing source')
                (directory / 'owner.txt').write_text('old' if directory == release else 'reviewed owner overlay')
                gallery = directory / publication.GALLERY_FILE
                gallery.parent.mkdir(parents=True, exist_ok=True)
                gallery.write_bytes((ROOT / publication.GALLERY_FILE).read_bytes().replace(publication.GALLERY_ADDITION, b''))
            base = commit(release, 'application base')
            owner = commit(overlay, 'reviewed owner overlay')
            with patch.object(publication, 'BASE_COMMIT', base), patch.object(publication, 'OVERLAY_COMMIT', owner), \
                    patch.object(publication, 'OVERLAY_FILES', ('owner.txt', publication.GALLERY_FILE)):
                first = publication.compose(release, overlay, package, receipt, root / 'reviewed', marker)
                self.assertEqual(first['protectedTrackedFiles'], 1)
                self.assertEqual((release / 'owner.txt').read_text(), 'reviewed owner overlay')
                publication.assert_composition(release, overlay, root / 'reviewed', marker)
                (release / 'server/auth.ts').write_text('unrelated authentication change')
                with self.assertRaisesRegex(ValueError, 'PROTECTED_APPLICATION_SOURCE_CHANGED'):
                    publication.assert_composition(release, overlay, root / 'reviewed', marker)

    def test_gallery_can_only_add_the_exact_reviewed_anchor(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _, _, marker, *_ = self.fixture(root)
            original = publication.verify_gallery_entry(root, marker)
            path = root / publication.GALLERY_FILE
            self.assertEqual(original.count(publication.GALLERY_ADDITION), 1)
            # Even a marker updated with the new hash cannot authorize changes
            # elsewhere in this page; the previous production blob is pinned.
            changed = original.replace(b'owner-showcase-nav', b'changed-navigation')
            path.write_bytes(changed)
            marker['galleryEntry'].update(bytes=len(changed), sha256=publication.digest(changed))
            with self.assertRaisesRegex(ValueError, 'PREVIOUS_OWNER_GALLERY_SOURCE_CHANGED'):
                publication.verify_gallery_entry(root, marker)
            path.write_bytes(original + publication.GALLERY_ADDITION)
            marker['galleryEntry'].update(bytes=path.stat().st_size, sha256=publication.file_digest(path))
            with self.assertRaisesRegex(ValueError, 'EXACT_ONE_GALLERY_LINK_REQUIRED'):
                publication.verify_gallery_entry(root, marker)

    def test_every_deferred_viewer_runtime_dependency_must_match_the_pin(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            entries = []
            for name in publication.VENDOR_FILES:
                path = root / 'dist' / name
                path.parent.mkdir(parents=True, exist_ok=True)
                raw = ('offline runtime fixture ' + name).encode()
                path.write_bytes(raw)
                entries.append({'path': 'public/' + name, 'bytes': len(raw), 'sha256': publication.digest(raw)})
            (root / 'config').mkdir()
            (root / 'config/foundation-assets.json').write_bytes(encode({'files': entries}))
            self.assertEqual(publication.verify_vendor(root)['sameOriginRuntimeFilesVerified'], 6)
            (root / 'dist' / publication.VENDOR_FILES[-2]).write_bytes(b'wrong RoomEnvironment')
            with self.assertRaisesRegex(ValueError, 'PINNED_VIEWER_RUNTIME_BYTES_CHANGED'):
                publication.verify_vendor(root)

    def test_live_hash_verification_uses_only_exact_public_gets(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg, client, marker, *_ = self.fixture(root)
            package = root / 'package'
            receipt = publication.build_package(client, marker, cfg, package, root)
            calls = []

            class Response(io.BytesIO):
                status = 200
                def __init__(self, data, url):
                    super().__init__(data); self.url = url
                def geturl(self): return self.url

            def opener(request, *, timeout):
                calls.append(request.full_url)
                self.assertEqual(request.method, 'GET')
                self.assertNotIn('Authorization', request.headers)
                self.assertTrue(request.full_url.startswith(publication.ORIGIN + '/h100-print-experiment/'))
                relative = request.full_url.split('/h100-print-experiment/', 1)[1] or 'index.html'
                return Response((package / relative).read_bytes(), request.full_url)

            result = publication.verify_live(package, receipt['files'], opener=opener)
            self.assertEqual(result['result'], 'H100_PRINT_EXPERIMENT_LIVE')
            self.assertEqual(len(calls), len(receipt['files']))
            self.assertTrue(result['joinedDerivativeHashesVerified'])
            def corrupt(request, *, timeout):
                return Response(b'not the published bytes', request.full_url)
            with self.assertRaisesRegex(ValueError, 'PUBLIC_GET_HASH_CHANGED'):
                publication.verify_live(package, receipt['files'], opener=corrupt)


if __name__ == '__main__':
    unittest.main()
