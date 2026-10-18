import assert from 'node:assert/strict';
import test from 'node:test';
import { observedDeployment, assertBaseline, assertUnchanged, BASELINE } from './release_guard.mjs';

const payload = () => ({ success: true, result: { deployments: [{ id: 'deployment-1', versions: [{ version_id: BASELINE, percentage: 100 }] }] } });
test('the exact reviewed live version is accepted', () => {
  const current = observedDeployment(payload());
  assertBaseline(current, { id: 'overnight-print-gallery-20261019', baselineVersionId: BASELINE });
});
test('split deployments, partial percentages and failure payloads stop publication', () => {
  let p = payload(); p.result.deployments[0].versions.push({ version_id: BASELINE, percentage: 0 }); assert.throws(() => observedDeployment(p));
  p = payload(); p.result.deployments[0].versions[0].percentage = 99; assert.throws(() => observedDeployment(p));
  p = payload(); p.success = false; assert.throws(() => observedDeployment(p));
});
test('another editor publishing the same version still changes the deployment identity', () => {
  assert.throws(() => assertUnchanged({ id: 'deployment-1', versionId: BASELINE }, { id: 'deployment-2', versionId: BASELINE }), /concurrent/u);
});
test('another production version cannot be overwritten with the pinned old applications', () => {
  assert.throws(() => assertBaseline({ versionId: '00000000-0000-0000-0000-000000000000' }, { id: 'overnight-print-gallery-20261019', baselineVersionId: BASELINE }), /Production changed/u);
});
