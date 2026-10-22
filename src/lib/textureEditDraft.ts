import { STUDIO_PRICING, type StudioBudgetTier } from './studioPricing.ts'

/** Draft-only prices. A verified server quote and explicit customer consent are
 * mandatory before any future GPU request; this module cannot bill points. */
export const TEXTURE_EDIT_DRAFT_VERSION = 'texture-edit-draft-v1'
export const MAX_TEXTURE_EDIT_BRIEF = 1200
const UUID = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
export const TEXTURE_EDIT_PROPOSED_POINTS: Readonly<Record<StudioBudgetTier, number>> = Object.freeze({
  standard: STUDIO_PRICING.standard.points / 2,
  extended: STUDIO_PRICING.extended.points / 2,
})

export function isTextureEditBrief(value: string): boolean {
  const brief = value.trim()
  return brief.length >= 12 && brief.length <= MAX_TEXTURE_EDIT_BRIEF
}

/** Never changes source geometry or attempts a provider submission. No API keys,
 * account email, or browser storage data is ever included in the copied text. */
export function textureEditDraftText(ownerId: string, modelId: string, tier: StudioBudgetTier, brief: string): string {
  if (!UUID.test(ownerId) || !UUID.test(modelId) || !isTextureEditBrief(brief) || (tier !== 'standard' && tier !== 'extended'))
    throw new Error('A verified account, model and texture brief are required.')
  return [
    'WORLDIFACT TEXTURE-ONLY DRAFT — NOT A PAID JOB',
    'Source model ID: ' + modelId,
    'Preserve source geometry, UV correspondence and original GLB/texture revisions.',
    'Change only approved base color / roughness / metallic / normal maps; do not regenerate or deform the mesh.',
    'Requested adjustment: ' + brief.trim(),
    'Proposed pricing tier: ' + tier + ' (50% proposal; server pricing NOT ACTIVE).',
    'Require owner-only artifact access, separately accepted server quote, a fresh result revision and full-file SHA-256.',
  ].join('\n')
}
