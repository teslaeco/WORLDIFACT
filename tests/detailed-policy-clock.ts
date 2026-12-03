import { after, mock } from 'node:test'

// The archived, explicitly capped Astra policy is active on this fixture date.
// Tests of the expiry boundary pass their own times to the production guard.
export const DETAILED_POLICY_TEST_TIME = Date.parse('2026-10-02T12:00:00Z')

export function installDetailedPolicyClock() {
  mock.timers.enable({ apis: ['Date'], now: DETAILED_POLICY_TEST_TIME })
  after(() => mock.timers.reset())
  return mock.timers
}
