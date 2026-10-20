/** Read-only incident signal. It never authorizes START, retries a provider or settles points. */
export const STUDIO_ADMISSION_STALL_MS = 90_000
export type StudioAdmissionAlert = {
  revision: 'studio-admission-stall-v1'
  reason: 'STAGED_START_UNCONFIRMED' | 'AUTHORIZED_QUEUE_UNCONFIRMED'
  ageSeconds: number
  operatorReviewRequired: true
}

export function studioAdmissionAlert(input: {
  phase?: 'staged' | 'authorized'
  accountState?: 'reserved' | 'failed' | 'completed'
  accountCreatedAt?: number
  now: number
}): StudioAdmissionAlert | undefined {
  const { phase, accountState, accountCreatedAt, now } = input
  if ((phase !== 'staged' && phase !== 'authorized') || accountState !== 'reserved' ||
      typeof accountCreatedAt !== 'number' || !Number.isSafeInteger(accountCreatedAt) || accountCreatedAt <= 0 ||
      !Number.isSafeInteger(now) || now < accountCreatedAt || now - accountCreatedAt < STUDIO_ADMISSION_STALL_MS) return undefined
  return {
    revision: 'studio-admission-stall-v1',
    reason: phase === 'staged' ? 'STAGED_START_UNCONFIRMED' : 'AUTHORIZED_QUEUE_UNCONFIRMED',
    ageSeconds: Math.floor((now - accountCreatedAt) / 1000),
    operatorReviewRequired: true,
  }
}
