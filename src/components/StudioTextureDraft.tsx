import { useState } from 'react'
import { MAX_TEXTURE_EDIT_BRIEF, TEXTURE_EDIT_PROPOSED_POINTS, isTextureEditBrief, textureEditDraftText } from '../lib/textureEditDraft'
import type { StudioBudgetTier } from '../lib/studioPricing'

type Props = { ownerId: string; modelId: string }

/** Client-side brief only: no API, localStorage, GPU, points reservation or
 * image changes. The parent only shows this for a verified owned model. */
export default function StudioTextureDraft({ ownerId, modelId }: Props) {
  const [description, setDescription] = useState('')
  const [tier, setTier] = useState<StudioBudgetTier>('standard')
  const [message, setMessage] = useState('')
  const valid = isTextureEditBrief(description)
  async function copyDraft() {
    if (!valid) return
    try {
      const text = textureEditDraftText(ownerId, modelId, tier, description)
      await navigator.clipboard.writeText(text)
      setMessage('Brief copied. No generation started and no points used.')
    } catch {
      setMessage('Copy unavailable here. Select your text and copy it manually; nothing was submitted.')
    }
  }
  return <details className="studio-texture-draft">
    <summary>Adjust textures · prepare a half-price request</summary>
    <p>Describe color or PBR-material corrections for this saved model. The original geometry and 8K textures will remain untouched. This is an unsaved draft on this page; texture-only GPU generation is not active yet.</p>
    <label htmlFor="studio-texture-draft-tier">Proposed texture-only price — server confirmation required</label>
    <select id="studio-texture-draft-tier" value={tier} onChange={event => { setTier(event.target.value as StudioBudgetTier); setMessage('') }}>
      <option value="standard">Standard · proposed {TEXTURE_EDIT_PROPOSED_POINTS.standard} points (vs 250 model)</option>
      <option value="extended">Extended · proposed {TEXTURE_EDIT_PROPOSED_POINTS.extended} points (vs 500 model)</option>
    </select>
    <label htmlFor="studio-texture-draft-description">Your texture edit instructions</label>
    <textarea id="studio-texture-draft-description" rows={3} value={description}
      maxLength={MAX_TEXTURE_EDIT_BRIEF} onChange={event => { setDescription(event.target.value); setMessage('') }}
      placeholder="For example: repair the gold watch surface, deepen the green hoodie fabric, preserve the exact silhouette and all geometry." />
    <div className="studio-texture-draft-controls">
      <button type="button" disabled={!valid} onClick={() => { void copyDraft() }}>Copy texture brief · no charge</button>
      <button type="button" disabled title="A secured texture-only GPU endpoint and server-side billing are not active.">Generate textures · not available yet</button>
    </div>
    {message && <p role="status">{message}</p>}
  </details>
}
