import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { STUDIO_PRICING } from '../src/lib/studioPricing.ts'
import { TEXTURE_EDIT_DRAFT_VERSION, MAX_TEXTURE_EDIT_BRIEF, TEXTURE_EDIT_PROPOSED_POINTS, isTextureEditBrief, textureEditDraftText } from '../src/lib/textureEditDraft.ts'

const owner = '11111111-1111-4111-8111-111111111111'
const model = '22222222-2222-4222-8222-222222222222'

test('draft-only texture edit price is half the immutable model price and does not modify billing', () => {
  assert.equal(TEXTURE_EDIT_DRAFT_VERSION, 'texture-edit-draft-v1')
  assert.deepEqual(TEXTURE_EDIT_PROPOSED_POINTS, { standard: 125, extended: 250 })
  assert.equal(STUDIO_PRICING.standard.points, 250)
  assert.equal(STUDIO_PRICING.extended.points, 500)
  assert.equal(MAX_TEXTURE_EDIT_BRIEF, 1200)
})

test('texture-only brief preserves the immutable source model and does not include account identity', () => {
  const brief = 'Repair the gold bracelet and deepen the green hoodie roughness.'
  const text = textureEditDraftText(owner, model, 'standard', brief)
  assert.match(text, /NOT A PAID JOB/)
  assert.match(text, /Source model ID: 22222222-/)
  assert.match(text, /Preserve source geometry/)
  assert.match(text, /50% proposal/)
  assert.match(text, /roughness/)
  assert.doesNotMatch(text, new RegExp(owner))
  assert.doesNotMatch(text, /runpod\.ai|api\.openai\.com/)
  assert.equal(isTextureEditBrief(brief), true)
  for (const bad of ['', 'tiny', 'x'.repeat(1201)]) assert.equal(isTextureEditBrief(bad), false)
  assert.throws(() => textureEditDraftText('other-account', model, 'standard', brief))
  assert.throws(() => textureEditDraftText(owner, '../wrong-model', 'standard', brief))
  assert.throws(() => textureEditDraftText(owner, model, 'invalid', brief))
  assert.throws(() => textureEditDraftText(owner, model, 'toString', brief))
})

test('component is explicitly a no-charge editor draft without hidden live API or point debit', async () => {
  const [code, gallery, css] = await Promise.all([
    readFile(new URL('../src/components/StudioTextureDraft.tsx', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/StudioGallery.tsx', import.meta.url), 'utf8'),
    readFile(new URL('../src/components/StudioGallery.css', import.meta.url), 'utf8'),
  ])
  assert.match(code, /texture-only GPU generation is not active yet/i)
  assert.match(code, /Generate textures · not available yet/)
  assert.match(code, /Copy texture brief · no charge/)
  assert.match(code, /disabled title=/)
  const executable = code.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
  assert.doesNotMatch(executable, /fetch\s*\(|reserveUserGeneration|\blocalStorage\b|\bsessionStorage\b|runpod\.ai|\bPOST\b/)
  assert.match(gallery, /currentSelection\.row\.origin === 'account'/)
  assert.match(gallery, /currentSelection\.row\.model\.downloadAllowed/)
  assert.match(gallery, /StudioTextureDraft/)
  assert.match(gallery, /studio-gallery-preview-mini/)
  assert.match(css, /studio-gallery-preview-mini/)
})
