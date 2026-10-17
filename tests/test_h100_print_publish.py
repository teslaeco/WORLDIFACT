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
from tools.runpod_h100_print import resume_planner as planner_resume
from tools.runpod_h100_print import resume_gpu as gpu_resume
import test_h100_print_collect as recovery_fixtures
from test_h100_print_planner_resume import PlannerResumeFixture
from test_h100_print_gpu_resume import GPUResumeFixture
from test_h100_print_make_revision import MakeRevisionFixture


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
            'plannerResume': None, 'gpuResume': None,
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

    def resume_metadata_fixture(self, root):
        """Synthetic review metadata; no provider response or model success is invented."""
        root = Path(root)
        for relative in (publication.SOURCE, publication.REVIEW, publication.RUN, planner_resume.PROMPT):
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)
        cfg = publication.config(root / publication.SOURCE, root / publication.RUN,
                                 review_path=root / publication.REVIEW, allow_expired=True)
        activation = {'schemaVersion': 1, 'id': publication.EXPERIMENT_ID, 'enabled': True,
            'sourceManifestSha256': cfg['sourceManifestSha256'], 'reviewManifestSha256': cfg['reviewManifestSha256'],
            'image': planner_resume.FIXED_IMAGE, 'imageReceiptSha256': planner_resume.FIXED_IMAGE_PROOF,
            'priorExecutionRunId': publication.PRIOR_EXECUTION_RUN,
            'priorExecutionSourceCommit': publication.PRIOR_EXECUTION_SOURCE,
            'priorDispatchClaimSha256': publication.PRIOR_DISPATCH_SHA256,
            'priorResponseSha256': publication.PRIOR_RESPONSE_SHA256,
            'priorResponseId': planner_resume.PRIOR_RESPONSE_ID,
            'repairPromptSha256': publication.file_digest(root / planner_resume.PROMPT),
            'astraSpeedPolicy': {'serviceTier': 'ultrafast', 'maxOutputTokens': 12000,
                'responseTimeoutSeconds': 600, 'totalModeledMicroUsd': 5000000,
                'inputMicroUsdPerToken': 75, 'outputMicroUsdPerToken': 300,
                'approvedAt': '2026-10-17T20:25:49Z'}}
        raw = encode(activation)
        (root / publication.RESUME).write_bytes(raw)
        chain = {'activationSha256': publication.digest(raw),
            'priorExecutionRunId': publication.PRIOR_EXECUTION_RUN,
            'priorExecutionSourceCommit': publication.PRIOR_EXECUTION_SOURCE,
            'priorDispatchClaimSha256': publication.PRIOR_DISPATCH_SHA256,
            'priorResponseSha256': publication.PRIOR_RESPONSE_SHA256,
            'priorResponseId': planner_resume.PRIOR_RESPONSE_ID, 'priorConservativeMicroUsd': 535680,
            'repairDispatchClaimSha256': 'f' * 64, 'repairResponseSha256': 'a' * 64,
            'repairResponseId': 'resp_offline_repair_fixture', 'repairStatus': 'completed',
            'repairPromptSha256': activation['repairPromptSha256'], 'repairConservativeMicroUsd': 510000,
            'combinedConservativeMicroUsd': 1045680, 'combinedModeledMaximumMicroUsd': 4295280,
            'astraSpeedPolicy': copy.deepcopy(activation['astraSpeedPolicy']),
            'requestedServiceTier': 'ultrafast', 'observedServiceTier': 'ultrafast', 'ultrafastObserved': True,
            'attempts': [{'ordinal': 1, 'fixtureOnly': True}, {'ordinal': 2, 'fixtureOnly': True}]}
        marker = {'plannerResume': chain, 'imageReceiptSha256': planner_resume.FIXED_IMAGE_PROOF,
                  'executionRunId': '45678', 'executionSourceCommit': 'e' * 40}
        return cfg, marker, chain

    def test_resume_marker_binds_frozen_attempt_and_cumulative_allowance(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg, marker, chain = self.resume_metadata_fixture(root)
            self.assertEqual(publication.validate_planner_resume(marker, root, cfg), chain)
            for field, invalid, error in (
                ('activationSha256', '0' * 64, 'PUBLICATION_PLANNER_RESUME_BINDING_CHANGED'),
                ('priorExecutionRunId', '11111', 'PUBLICATION_PLANNER_RESUME_BINDING_CHANGED'),
                ('priorDispatchClaimSha256', '0' * 64, 'PUBLICATION_PLANNER_RESUME_BINDING_CHANGED'),
                ('priorResponseSha256', '0' * 64, 'PUBLICATION_PLANNER_RESUME_BINDING_CHANGED'),
                ('priorConservativeMicroUsd', 0, 'PUBLICATION_PLANNER_RESUME_BINDING_CHANGED'),
                ('repairStatus', 'incomplete', 'PUBLICATION_PLANNER_RESUME_BINDING_CHANGED'),
                ('combinedConservativeMicroUsd', 510000, 'PUBLICATION_COMBINED_ASTRA_ALLOWANCE_CHANGED'),
                ('combinedModeledMaximumMicroUsd', 5000001, 'PUBLICATION_COMBINED_ASTRA_ALLOWANCE_CHANGED'),
                ('astraSpeedPolicy', {**chain['astraSpeedPolicy'], 'totalModeledMicroUsd': 9000000},
                 'PUBLICATION_ASTRA_SPEED_POLICY_CHANGED'),
                ('requestedServiceTier', 'default', 'PUBLICATION_ASTRA_SPEED_POLICY_CHANGED'),
                ('observedServiceTier', 'unrecognized-value', 'PUBLICATION_ASTRA_OBSERVED_TIER_CHANGED'),
                ('ultrafastObserved', False, 'PUBLICATION_ASTRA_OBSERVED_TIER_CHANGED'),
            ):
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, error):
                    publication.validate_planner_resume({**marker, 'plannerResume': {**chain, field: invalid}}, root, cfg)
            for observed in ('default', 'unknown'):
                with self.subTest(observed=observed):
                    downgraded = {**chain, 'observedServiceTier': observed, 'ultrafastObserved': False}
                    self.assertEqual(publication.validate_planner_resume(
                        {**marker, 'plannerResume': downgraded}, root, cfg), downgraded)
            with self.assertRaisesRegex(ValueError, 'FAILED_PRIOR_RUN_CANNOT_BE_PUBLICATION_EXECUTION'):
                publication.validate_planner_resume({**marker, 'executionRunId': publication.PRIOR_EXECUTION_RUN}, root, cfg)
            (root / planner_resume.PROMPT).write_text('changed compact prompt')
            with self.assertRaisesRegex(planner_resume.Refused, 'ASTRA_REPAIR_PROMPT_CHANGED'):
                publication.validate_planner_resume(marker, root, cfg)

    def test_activated_resume_cannot_be_silently_dropped_from_publication(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIsNone(publication.validate_planner_resume({'plannerResume': None}, root))
            (root / publication.RESUME).parent.mkdir(parents=True)
            (root / publication.RESUME).write_text('{}')
            with self.assertRaisesRegex(ValueError, 'ACTIVATED_PLANNER_RESUME_PROVENANCE_REQUIRED'):
                publication.validate_planner_resume({'plannerResume': None}, root)

    def test_only_bound_successful_resume_can_follow_the_actual_failed_workflow(self):
        marker = {'executionRunId': '45678', 'executionSourceCommit': 'e' * 40,
                  'plannerResume': {'priorExecutionRunId': publication.PRIOR_EXECUTION_RUN,
                                    'priorExecutionSourceCommit': publication.PRIOR_EXECUTION_SOURCE},
                  'publicationReview': {'reviewedAt': '2026-10-17T21:00:00Z'}}
        run = {'id': 45678, 'repository': {'full_name': 'teslaeco/WORLDIFACT'},
               'head_repository': {'full_name': 'teslaeco/WORLDIFACT'}, 'head_sha': 'e' * 40,
               'path': '.github/workflows/h100-print-resume-once.yml', 'head_branch': 'main',
               'event': 'push', 'run_attempt': 1, 'status': 'completed', 'conclusion': 'success',
               'created_at': '2026-10-17T20:00:00Z', 'updated_at': '2026-10-17T20:40:00Z'}
        prior = {**run, 'id': int(publication.PRIOR_EXECUTION_RUN),
                 'head_sha': publication.PRIOR_EXECUTION_SOURCE,
                 'path': '.github/workflows/h100-print-execute-once.yml', 'conclusion': 'failure',
                 'updated_at': '2026-10-17T19:47:07Z'}
        publication.validate_workflow_run(run, marker, 'execution')
        publication.validate_prior_execution_run(prior, marker, run)
        for field, invalid in (('path', '.github/workflows/h100-print-execute-once.yml'),
                               ('run_attempt', 2), ('run_attempt', True), ('conclusion', 'failure'),
                               ('head_sha', publication.PRIOR_EXECUTION_SOURCE)):
            with self.subTest(resume=field), self.assertRaisesRegex(ValueError, 'SUCCESSFUL_SOURCE_BOUND_WORKFLOW_REQUIRED'):
                publication.validate_workflow_run({**run, field: invalid}, marker, 'execution')
        for field, invalid in (('id', 11111), ('head_sha', 'a' * 40), ('conclusion', 'success'),
                               ('run_attempt', 2), ('run_attempt', True), ('head_repository', {'full_name': 'other/fork'})):
            with self.subTest(prior=field), self.assertRaisesRegex(ValueError, 'EXACT_PRIOR_FAILED_WORKFLOW_REQUIRED'):
                publication.validate_prior_execution_run({**prior, field: invalid}, marker, run)
        with self.assertRaisesRegex(ValueError, 'PRIOR_FAILURE_MUST_PRECEDE_RESUME_AND_REVIEW'):
            publication.validate_prior_execution_run({**prior, 'updated_at': '2026-10-17T20:10:00Z'}, marker, run)
        with self.assertRaisesRegex(ValueError, 'SUCCESSFUL_SOURCE_BOUND_WORKFLOW_REQUIRED'):
            publication.validate_workflow_run(run, {**marker, 'plannerResume': None}, 'execution')

    def test_resume_chain_is_rechecked_from_raw_receipts_before_gpu_and_cleanup_acceptance(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cfg, client, marker, *_ = self.fixture(root)
            chain = {'fixtureOnly': True, 'repairResponseId': 'resp_test_repair'}
            marker['plannerResume'] = chain
            for name in ('operator-run-claim.json', 'operator-execution.json'):
                value = json.loads(client.objects[name][0])
                value['plannerResume'] = copy.deepcopy(chain)
                client.objects[name] = (encode(value), 'application/json', {})
            for name in publication.PLANNER_RECEIPTS:
                client.objects[name] = (encode({'fixtureOnly': True, 'githubRunId': marker['executionRunId']}), 'application/json', {})
            # The pure helper's actual raw-response/cost gates are tested in
            # test_h100_print_planner_resume.py. This test isolates the publication
            # boundary and proves resumed execution still passes every GPU and
            # cleanup check, with no mocked asset or provider implementation.
            with patch.object(publication, 'resumed_planner_evidence', return_value=chain) as reader:
                publication.verify_receipts(client, marker, cfg, root=root)
                self.assertEqual(set(reader.call_args.args[0]), set(publication.PLANNER_RECEIPTS))
                self.assertTrue(all(type(raw) is bytes for raw in reader.call_args.args[0].values()))
                claim = json.loads(client.objects['operator-run-claim.json'][0])
                claim['plannerResume'] = None
                client.objects['operator-run-claim.json'] = (encode(claim), 'application/json', {})
                with self.assertRaisesRegex(ValueError, 'OPERATOR_AND_PUBLICATION_PLANNER_RESUME_DIFFER'):
                    publication.verify_receipts(client, marker, cfg, root=root)
                claim['plannerResume'] = chain
                client.objects['operator-run-claim.json'] = (encode(claim), 'application/json', {})
                cleanup = json.loads(client.objects['operator-cleanup.json'][0])
                cleanup['cleanup']['deleted'] = False
                client.objects['operator-cleanup.json'] = (encode(cleanup), 'application/json', {})
                with self.assertRaisesRegex(ValueError, 'H100_ENDPOINT_CLEANUP_NOT_CONFIRMED'):
                    publication.verify_receipts(client, marker, cfg, root=root)
                del client.objects['astra-response.json']
                with self.assertRaisesRegex(ValueError, 'DURABLE_PLANNER_RESUME_PROVENANCE_MISSING'):
                    publication.verify_receipts(client, marker, cfg, root=root)

    def test_raw_resume_evidence_uses_real_cpu_validator_and_preserves_both_attempt_costs(self):
        # The fixture supplies synthetic API responses and patches their pinned
        # hashes only inside its context. Publication runs the real receipt and
        # cost validators; no network, paid API, or customer output is involved.
        with PlannerResumeFixture() as fixture:
            fixture.mutate = lambda response: response.update(service_tier='default')
            fixture.complete()
            records = {name: fixture.store.values[publication.collect.PREFIX + name]
                       for name in publication.PLANNER_RECEIPTS}
            chain = publication.resumed_planner_evidence(records, fixture.cfg, fixture.root)
            self.assertEqual(chain, fixture.chain())
            self.assertEqual(chain['priorConservativeMicroUsd'], 535680)
            self.assertEqual(chain['repairConservativeMicroUsd'], 510000)
            self.assertEqual(chain['combinedConservativeMicroUsd'], 1045680)
            self.assertEqual(chain['combinedModeledMaximumMicroUsd'], 4295280)
            self.assertEqual(chain['requestedServiceTier'], 'ultrafast')
            self.assertEqual(chain['observedServiceTier'], 'default')
            self.assertFalse(chain['ultrafastObserved'])
            self.assertEqual(chain['astraSpeedPolicy']['maxOutputTokens'], 12000)
            self.assertEqual(chain['astraSpeedPolicy']['responseTimeoutSeconds'], 600)
            self.assertEqual(chain['astraSpeedPolicy']['totalModeledMicroUsd'], 5000000)
            self.assertEqual([attempt['status'] for attempt in chain['attempts']], ['incomplete', 'completed'])
            self.assertEqual(len(fixture.calls), 2)

            missing = {name: raw for name, raw in records.items() if name != 'astra-response.json'}
            with self.assertRaisesRegex(ValueError, 'DURABLE_PLANNER_RESUME_PROVENANCE_MISSING'):
                publication.resumed_planner_evidence(missing, fixture.cfg, fixture.root)
            altered = {**records, 'astra-response.json': records['astra-response.json'] + b'\n'}
            with self.assertRaisesRegex(planner_resume.Refused, 'ASTRA_RESUME_ORIGINAL_BYTES_CHANGED'):
                publication.resumed_planner_evidence(altered, fixture.cfg, fixture.root)

            response = json.loads(records['astra-repair-response.json'])
            response['usage']['output_tokens'] = 12001
            response['usage']['total_tokens'] = response['usage']['input_tokens'] + 12001
            with self.assertRaisesRegex(planner_resume.Refused, 'ASTRA_RESUME_PROVIDER_USAGE_INVALID'):
                publication.resumed_planner_evidence(
                    {**records, 'astra-repair-response.json': encode(response)}, fixture.cfg, fixture.root)

            review = json.loads(records['astra-review-receipt.json'])
            review['plannerResume'] = {**chain, 'combinedConservativeMicroUsd': 510000}
            with self.assertRaisesRegex(ValueError, 'COMPLETED_PLANNER_RESUME_REVIEW_REQUIRED'):
                publication.resumed_planner_evidence(
                    {**records, 'astra-review-receipt.json': encode(review)}, fixture.cfg, fixture.root)
            review = json.loads(records['astra-review-receipt.json'])
            review['ultrafastObserved'] = True
            with self.assertRaisesRegex(ValueError, 'COMPLETED_PLANNER_RESUME_REVIEW_REQUIRED'):
                publication.resumed_planner_evidence(
                    {**records, 'astra-review-receipt.json': encode(review)}, fixture.cfg, fixture.root)

    def test_gpu_resume_marker_requires_the_completed_plan_and_distinct_new_execution(self):
        with GPUResumeFixture() as fixture:
            binding = fixture.chain()
            marker = {'gpuResume': binding, 'plannerResume': fixture.planner_chain(),
                'imageReceiptSha256': fixture.cfg['imageReceiptSha256'],
                'executionRunId': fixture.environment['GITHUB_RUN_ID'], 'executionSourceCommit': fixture.after}
            self.assertEqual(publication.validate_gpu_resume(marker, fixture.root, fixture.cfg), binding)
            for field, invalid in (('activationSha256', '0' * 64), ('priorPreparedJobSha256', '0' * 64),
                                   ('priorRepairResponseSha256', '0' * 64), ('astraCallsAdded', 1),
                                   ('astraCallsAdded', False), ('gpuPool', 'HOPPER_80')):
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'PUBLICATION_GPU_RESUME_BINDING_CHANGED'):
                    publication.validate_gpu_resume(
                        {**marker, 'gpuResume': {**binding, field: invalid}}, fixture.root, fixture.cfg)
            with self.assertRaisesRegex(ValueError, 'ACTIVATED_GPU_RESUME_PROVENANCE_REQUIRED'):
                publication.validate_gpu_resume({**marker, 'gpuResume': None}, fixture.root, fixture.cfg)
            with self.assertRaisesRegex(ValueError, 'GPU_RESUME_REQUIRES_BOTH_PLANNER_ATTEMPTS'):
                publication.validate_gpu_resume({**marker, 'plannerResume': None}, fixture.root, fixture.cfg)
            with self.assertRaisesRegex(ValueError, 'FAILED_PRIOR_RUN_CANNOT_BE_PUBLICATION_EXECUTION'):
                publication.validate_gpu_resume({**marker, 'executionRunId': gpu_resume.PRIOR_RUN}, fixture.root, fixture.cfg)
            self.assertEqual(publication.gpu_continuation_evidence(fixture.records(), fixture.cfg, fixture.root), binding)
            for name in publication.GPU_RESUME_RECEIPTS:
                altered = {**fixture.records(), name: fixture.records()[name] + b'\n'}
                with self.subTest(raw=name), self.assertRaises(gpu_resume.Refused):
                    publication.gpu_continuation_evidence(altered, fixture.cfg, fixture.root)
            missing = {name: raw for name, raw in fixture.records().items() if name != 'prepared-job.json'}
            with self.assertRaisesRegex(ValueError, 'DURABLE_GPU_RESUME_PROVENANCE_MISSING'):
                publication.gpu_continuation_evidence(missing, fixture.cfg, fixture.root)

    def test_gpu_resume_run_chain_keeps_both_prior_failures_separate(self):
        marker = {'executionRunId': '555666777', 'executionSourceCommit': 'e' * 40,
            'plannerResume': {'priorExecutionRunId': publication.PRIOR_EXECUTION_RUN,
                              'priorExecutionSourceCommit': publication.PRIOR_EXECUTION_SOURCE},
            'gpuResume': {'priorExecutionRunId': publication.PRIOR_GPU_EXECUTION_RUN,
                          'priorExecutionSourceCommit': publication.PRIOR_GPU_EXECUTION_SOURCE},
            'publicationReview': {'reviewedAt': '2026-10-17T22:00:00Z'}}
        current = {'id': 555666777, 'repository': {'full_name': 'teslaeco/WORLDIFACT'},
            'head_repository': {'full_name': 'teslaeco/WORLDIFACT'}, 'head_sha': 'e' * 40,
            'path': '.github/workflows/h100-print-gpu-resume-once.yml', 'head_branch': 'main',
            'event': 'push', 'run_attempt': 1, 'status': 'completed', 'conclusion': 'success',
            'created_at': '2026-10-17T21:00:00Z', 'updated_at': '2026-10-17T21:40:00Z'}
        prior_gpu = {**current, 'id': int(publication.PRIOR_GPU_EXECUTION_RUN),
            'head_sha': publication.PRIOR_GPU_EXECUTION_SOURCE, 'conclusion': 'failure',
            'path': '.github/workflows/h100-print-resume-once.yml',
            'created_at': '2026-10-17T20:40:00Z', 'updated_at': '2026-10-17T20:44:00Z'}
        prior_planner = {**current, 'id': int(publication.PRIOR_EXECUTION_RUN),
            'head_sha': publication.PRIOR_EXECUTION_SOURCE, 'conclusion': 'failure',
            'path': '.github/workflows/h100-print-execute-once.yml',
            'created_at': '2026-10-17T19:44:00Z', 'updated_at': '2026-10-17T19:47:07Z'}
        publication.validate_workflow_run(current, marker, 'execution')
        publication.validate_prior_gpu_execution_run(prior_gpu, marker, current)
        publication.validate_prior_execution_run(prior_planner, marker, prior_gpu)
        for field, invalid in (('path', '.github/workflows/h100-print-resume-once.yml'),
                               ('conclusion', 'failure'), ('run_attempt', 2)):
            with self.subTest(current=field), self.assertRaisesRegex(ValueError, 'SUCCESSFUL_SOURCE_BOUND_WORKFLOW_REQUIRED'):
                publication.validate_workflow_run({**current, field: invalid}, marker, 'execution')
        for field, invalid in (('id', int(publication.PRIOR_EXECUTION_RUN)), ('head_sha', 'a' * 40),
                               ('conclusion', 'success'), ('run_attempt', True),
                               ('head_repository', {'full_name': 'other/fork'})):
            with self.subTest(prior=field), self.assertRaisesRegex(ValueError, 'EXACT_PRIOR_GPU_ADMISSION_FAILURE_REQUIRED'):
                publication.validate_prior_gpu_execution_run({**prior_gpu, field: invalid}, marker, current)
        with self.assertRaisesRegex(ValueError, 'GPU_ADMISSION_FAILURE_MUST_PRECEDE_EXECUTION_AND_REVIEW'):
            publication.validate_prior_gpu_execution_run(
                {**prior_gpu, 'updated_at': '2026-10-17T21:01:00Z'}, marker, current)
        with self.assertRaisesRegex(ValueError, 'PRIOR_FAILURE_MUST_PRECEDE_RESUME_AND_REVIEW'):
            publication.validate_prior_execution_run(
                {**prior_planner, 'updated_at': '2026-10-17T20:41:00Z'}, marker, prior_gpu)

    def test_gpu_resume_publication_revalidates_saved_plan_and_keeps_cleanup_required(self):
        with tempfile.TemporaryDirectory() as folder, GPUResumeFixture() as fixture:
            _, client, marker, *_ = self.fixture(Path(folder))
            cfg = fixture.cfg
            planner, gpu = fixture.planner_chain(), fixture.chain()
            marker.update(sourceManifestSha256=cfg['sourceManifestSha256'],
                reviewManifestSha256=cfg['reviewManifestSha256'], image=cfg['image'],
                imageReceiptSha256=cfg['imageReceiptSha256'], plannerResume=planner, gpuResume=gpu,
                executionRunId=fixture.environment['GITHUB_RUN_ID'], executionSourceCommit=fixture.after)
            final = json.loads(client.objects['result.json'][0])
            final['referenceSha256'] = next(item['sha256'] for item in cfg['images'] if item['name'] == 'reference.png')
            final['textureEvidence']['sourceSha256'] = final['referenceSha256']
            final['planner'] = json.loads(fixture.records()['prepared-job.json'])['planner']
            final['gpuEvidence']['configuredImage'] = cfg['image']
            raw_final = encode(final)
            client.objects['result.json'] = (raw_final, 'application/json', {})
            marker['resultSha256'] = publication.digest(raw_final)
            for name in ('operator-run-claim.json', 'operator-execution.json'):
                proof = json.loads(client.objects[name][0])
                proof.update(sourceManifestSha256=cfg['sourceManifestSha256'],
                    reviewManifestSha256=cfg['reviewManifestSha256'], printProfile=cfg['printProfile'],
                    image=cfg['image'], imageReceiptSha256=cfg['imageReceiptSha256'],
                    githubRunId=marker['executionRunId'], plannerResume=planner, gpuResume=gpu)
                if name == 'operator-execution.json':
                    proof.update({key: copy.deepcopy(final[key]) for key in
                                  ('gpuEvidence', 'textureEvidence', 'gameTextureEvidence')})
                client.objects[name] = (encode(proof), 'application/json', {})
            cleanup = json.loads(client.objects['operator-cleanup.json'][0])
            cleanup['identity'].update(githubRunId=marker['executionRunId'], image=cfg['image'])
            client.objects['operator-cleanup.json'] = (encode(cleanup), 'application/json', {})
            for name, raw in fixture.records().items():
                client.objects[name] = (raw, 'application/json', {})
            with patch.object(gpu_resume.prep, 'openai', side_effect=AssertionError('Publication called OpenAI')):
                publication.verify_receipts(client, marker, cfg, root=fixture.root)
            self.assertEqual(gpu['astraCallsAdded'], 0)
            self.assertEqual(fixture.records(), fixture.original)
            proof = json.loads(client.objects['operator-execution.json'][0])
            proof['gpuResume'] = None
            client.objects['operator-execution.json'] = (encode(proof), 'application/json', {})
            with self.assertRaisesRegex(ValueError, 'OPERATOR_AND_PUBLICATION_GPU_RESUME_DIFFER'):
                publication.verify_receipts(client, marker, cfg, root=fixture.root)
            proof['gpuResume'] = gpu
            client.objects['operator-execution.json'] = (encode(proof), 'application/json', {})
            wrong_final = copy.deepcopy(final)
            wrong_final['planner']['responseId'] = 'resp_WRONG_PRESERVED_PLAN'
            client.objects['result.json'] = (encode(wrong_final), 'application/json', {})
            marker['resultSha256'] = publication.digest(encode(wrong_final))
            with self.assertRaisesRegex(ValueError, 'GPU_RESUME_FINAL_PLANNER_CHANGED'):
                publication.verify_receipts(client, marker, cfg, root=fixture.root)
            client.objects['result.json'] = (raw_final, 'application/json', {})
            marker['resultSha256'] = publication.digest(raw_final)
            cleanup['cleanup']['deleted'] = False
            client.objects['operator-cleanup.json'] = (encode(cleanup), 'application/json', {})
            with self.assertRaisesRegex(ValueError, 'H100_ENDPOINT_CLEANUP_NOT_CONFIRMED'):
                publication.verify_receipts(client, marker, cfg, root=fixture.root)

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

    def test_local_make_package_keeps_h100_parent_refused_and_private_review_files_private(self):
        revision = publication.make_revision
        with tempfile.TemporaryDirectory() as folder, GPUResumeFixture() as gpu_fixture, MakeRevisionFixture() as local:
            root = Path(folder)
            _, client, marker, *_ = self.fixture(root)
            cfg = gpu_fixture.cfg
            planner, gpu = gpu_fixture.planner_chain(), gpu_fixture.chain()
            marker.update(sourceManifestSha256=cfg['sourceManifestSha256'], reviewManifestSha256=cfg['reviewManifestSha256'],
                image=cfg['image'], imageReceiptSha256=cfg['imageReceiptSha256'], plannerResume=planner, gpuResume=gpu,
                executionRunId=gpu_fixture.environment['GITHUB_RUN_ID'], executionSourceCommit=gpu_fixture.after)
            final = json.loads(client.objects['result.json'][0])
            final['referenceSha256'] = next(item['sha256'] for item in cfg['images'] if item['name'] == 'reference.png')
            final['textureEvidence']['sourceSha256'] = final['referenceSha256']
            final['planner'] = json.loads(gpu_fixture.records()['prepared-job.json'])['planner']
            final['gpuEvidence']['configuredImage'] = cfg['image']
            raw_final = encode(final)
            client.objects['result.json'] = (raw_final, 'application/json', {})
            marker['resultSha256'] = publication.digest(raw_final)
            for name in ('operator-run-claim.json', 'operator-execution.json'):
                proof = json.loads(client.objects[name][0])
                proof.update(sourceManifestSha256=cfg['sourceManifestSha256'], reviewManifestSha256=cfg['reviewManifestSha256'],
                    printProfile=cfg['printProfile'], image=cfg['image'], imageReceiptSha256=cfg['imageReceiptSha256'],
                    githubRunId=marker['executionRunId'], plannerResume=planner, gpuResume=gpu)
                if name == 'operator-execution.json':
                    proof.update({key: copy.deepcopy(final[key]) for key in ('gpuEvidence', 'textureEvidence', 'gameTextureEvidence')})
                client.objects[name] = (encode(proof), 'application/json', {})
            cleanup = json.loads(client.objects['operator-cleanup.json'][0])
            cleanup['identity'].update(githubRunId=marker['executionRunId'], image=cfg['image'])
            client.objects['operator-cleanup.json'] = (encode(cleanup), 'application/json', {})
            for name, raw in gpu_fixture.records().items():
                client.objects[name] = (raw, 'application/json', {})
            artifact_map = {publication.collect.check_artifact(item): item for item in final['artifacts']}
            local.receipt.update({key: cfg[key] for key in
                ('id', 'scope', 'jobId', 'image', 'sourceManifestSha256', 'reviewManifestSha256', 'printProfile')})
            local.receipt['parent'].update(executionRunId=marker['executionRunId'], executionSourceCommit=marker['executionSourceCommit'],
                resultSha256=marker['resultSha256'], fingerprint=final['fingerprint'],
                gameSha256=artifact_map['outputs/game.glb']['sha256'], gameBytes=artifact_map['outputs/game.glb']['bytes'],
                printQaSha256=artifact_map['outputs/print-qa.json']['sha256'], printQaBytes=artifact_map['outputs/print-qa.json']['bytes'])
            local.qa['sourceGameSha256'] = local.receipt['parent']['gameSha256']
            local.qa['printProfile'] = cfg['printProfile']
            (local.root/'make-qa.json').write_bytes(encode(local.qa))
            local.refresh()
            marker.update(schemaVersion=2, makeRevision={'revisionId': 'make-v1', 'origin': 'LOCAL_CPU_REPAIR',
                'receiptBytes': len(local.rawreceipt), 'receiptSha256': publication.digest(local.rawreceipt)})
            marker['assets'] += [{'name': 'outputs/' + item['name'], 'bytes': item['bytes'], 'sha256': item['sha256']}
                for item in local.receipt['files'] if item['name'] in revision.MAKE_NAMES]
            marker['publicationReview']['reviewedAssetSha256'] = [item['sha256'] for item in marker['assets']]
            marker['qa']['make'] = revision.inspect_revision_files(local.receipt, local.paths, cfg)['make']
            (gpu_fixture.root/revision.RECEIPT_PATH).write_bytes(local.rawreceipt)
            (gpu_fixture.root/publication.MARKER).write_bytes(encode(marker))
            for name in publication.VIEWER_FILES:
                path = gpu_fixture.root/publication.PUBLIC_PATH/name
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT/publication.PUBLIC_PATH/name, path)
            local_prefix = revision.PREFIX[len(publication.collect.PREFIX):]
            for item in local.receipt['files']:
                client.objects[local_prefix+item['name']] = ((local.root/item['name']).read_bytes(),
                    item['mime'], {'sha256': item['sha256']})
            client.objects[local_prefix+revision.RECEIPT_NAME] = (local.rawreceipt, 'application/json',
                {'sha256': publication.digest(local.rawreceipt)})
            # The fixture has real synthetic local Git ancestry; patch only the
            # fixed parent IDs, never raw chain/cost/image/geometry validation.
            with patch.object(revision, 'PARENT_RUN', marker['executionRunId']), \
                    patch.object(revision, 'PARENT_SOURCE', marker['executionSourceCommit']), \
                    patch.object(gpu_resume.prep, 'openai', side_effect=AssertionError('Publication called OpenAI')):
                out = root/'local-public-package'
                receipt = publication.build_package(client, marker, cfg, out, gpu_fixture.root)
                manifest = publication.verify_package(out, receipt['files'])
                self.assertEqual(manifest['models']['make']['status'], 'REVIEW_REQUIRED')
                self.assertIn('Local CPU repair make-v1', manifest['models']['make']['reason'])
                self.assertEqual(manifest['models']['game']['texture']['width'], 8192)
                self.assertEqual(receipt['parentWorkerMakeStatus'], 'REFUSED')
                self.assertEqual(client.objects['result.json'][0], raw_final)
                self.assertEqual(len(final['artifacts']), 18)
                self.assertEqual(gpu_fixture.records(), gpu_fixture.original)
                self.assertTrue(all(value is False for value in manifest['approvals'].values()))
                public_names = [item['path'] for item in receipt['files']]
                self.assertFalse(any('review_' in name or 'gcode' in name or 'assessment' in name or 'qa.json' in name
                                     or 'source' in name for name in public_names))
                original = client.objects[local_prefix+'make.stl']
                client.objects[local_prefix+'make.stl'] = (original[0]+b'x', original[1], original[2])
                with self.assertRaises(ValueError):
                    publication.build_package(client, marker, cfg, root/'changed-local-package', gpu_fixture.root)
                self.assertFalse((root/'changed-local-package').exists())
                with self.assertRaisesRegex(ValueError, 'LOCAL_MAKE_REQUIRES_EXPLICIT_SCHEMA'):
                    publication.load_make_revision({**marker, 'schemaVersion': 1}, gpu_fixture.root, cfg)
                changed = copy.deepcopy(marker)
                changed['makeRevision']['receiptSha256'] = '0' * 64
                with self.assertRaisesRegex(ValueError, 'REVIEWED_LOCAL_MAKE_RECEIPT_CHANGED'):
                    publication.load_make_revision(changed, gpu_fixture.root, cfg)
                cleanup['cleanup']['deleted'] = False
                client.objects['operator-cleanup.json'] = (encode(cleanup), 'application/json', {})
                with self.assertRaisesRegex(ValueError, 'H100_ENDPOINT_CLEANUP_NOT_CONFIRMED'):
                    publication.verify_receipts(client, marker, cfg, root=gpu_fixture.root)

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
