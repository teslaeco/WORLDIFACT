import { hasStudioArtifactHeader } from './studioArtifact.ts'

export const IMPORTED_STUDIO_REVISION = 'general3d-owner-library-v1' as const
export const IMPORTED_STUDIO_ARTIFACT_LIMIT = 256 * 1024 * 1024
export const IMPORTED_STUDIO_GEOMETRY_LIMIT = 50_000_000
export type ImportedStudioArtifact = {
  id: string; name: string; mime: string; bytes: number; sha256: string; width?: number; height?: number
}
export type ImportedStudioModel = {
  revision: typeof IMPORTED_STUDIO_REVISION | 'native-text-owner-library-v1'
  geometryEngine: 'microsoft/TRELLIS.2-4B' | 'openai/shap-e:text300M'
  planner: 'no-astra-image-conditioned' | 'native-text'
  conditioning: 'single-image' | 'text'
  preview: 'textured' | 'untextured-geometry' | 'downsampled-2k'
  artifacts: ImportedStudioArtifact[]
}
const object = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value)
const hash = /^[a-f0-9]{64}$/
export const isImportedStudioArtifactId = (value: string) => /^(?:geometry|manifest|source|original|preview-2k|texture-[a-f0-9]{64})$/.test(value)
const exact = (value: Record<string, unknown>, fields: string[]) => Object.keys(value).length === fields.length && fields.every(field => Object.hasOwn(value, field))

/** Public metadata contains immutable file identities, never storage keys or URLs. */
export function readImportedStudioModel(value: unknown): ImportedStudioModel | undefined {
  const native = object(value) && value.revision === 'native-text-owner-library-v1'
  if (!object(value) || !exact(value, ['revision', 'geometryEngine', 'planner', 'conditioning', 'preview', 'artifacts']) ||
    (native ? value.geometryEngine !== 'openai/shap-e:text300M' || value.planner !== 'native-text' || value.conditioning !== 'text' || value.preview !== 'untextured-geometry'
      : value.revision !== IMPORTED_STUDIO_REVISION || value.geometryEngine !== 'microsoft/TRELLIS.2-4B' || value.planner !== 'no-astra-image-conditioned' || value.conditioning !== 'single-image') ||
    !['textured', 'untextured-geometry', 'downsampled-2k'].includes(String(value.preview)) ||
    !Array.isArray(value.artifacts) || value.artifacts.length < (native ? 1 : 3) || native && value.artifacts.length !== 1 || value.artifacts.length > 68) return
  const seen = new Set<string>(), artifacts: ImportedStudioArtifact[] = []
  for (const item of value.artifacts) {
    if (!object(item) || typeof item.id !== 'string' || !isImportedStudioArtifactId(item.id) || seen.has(item.id) ||
      typeof item.sha256 !== 'string' || !hash.test(item.sha256) || !Number.isSafeInteger(item.bytes) ||
      Number(item.bytes) < 1 || Number(item.bytes) > IMPORTED_STUDIO_ARTIFACT_LIMIT) return
    const texture = item.id.startsWith('texture-')
    if (!exact(item, ['id', 'name', 'mime', 'bytes', 'sha256', ...(texture ? ['width', 'height'] : [])])) return
    if (texture) {
      if (item.id !== `texture-${item.sha256}` || !Number.isSafeInteger(item.width) || !Number.isSafeInteger(item.height) ||
        Number(item.width) < 1 || Number(item.height) < 1 || Number(item.width) > 16384 || Number(item.height) > 16384 ||
        !(item.mime === 'image/png' && item.name === `${item.sha256}.png` || item.mime === 'image/jpeg' && item.name === `${item.sha256}.jpg`)) return
    } else if (item.id === 'preview-2k' ? item.name !== 'model.preview-2K.glb' || item.mime !== 'model/gltf-binary' || Number(item.bytes) < 20 || Number(item.bytes) > IMPORTED_STUDIO_GEOMETRY_LIMIT
      : item.id === 'geometry' ? item.name !== 'model.geometry.glb' || item.mime !== 'model/gltf-binary' || Number(item.bytes) < 20 || Number(item.bytes) > IMPORTED_STUDIO_GEOMETRY_LIMIT
      : item.id === 'original' ? item.name !== 'model.textured.glb' || item.mime !== 'model/gltf-binary' || Number(item.bytes) < 20
      : item.id === 'manifest' ? item.name !== 'manifest.json' || item.mime !== 'application/json' || Number(item.bytes) > 262144
      : item.name !== 'source.blend' || item.mime !== 'application/octet-stream') return
    seen.add(item.id)
    artifacts.push({ id: item.id, name: String(item.name), mime: String(item.mime), bytes: Number(item.bytes), sha256: item.sha256,
      ...(texture ? { width: Number(item.width), height: Number(item.height) } : {}) })
  }
  if ((value.preview === 'downsampled-2k') !== seen.has('preview-2k')) return
  if (!seen.has('geometry') || !native && (!seen.has('manifest') || !seen.has('original'))) return
  if (native) return { revision: 'native-text-owner-library-v1', geometryEngine: 'openai/shap-e:text300M', planner: 'native-text', conditioning: 'text', preview: 'untextured-geometry', artifacts }
  return { revision: IMPORTED_STUDIO_REVISION, geometryEngine: 'microsoft/TRELLIS.2-4B', planner: 'no-astra-image-conditioned', conditioning: 'single-image', preview: value.preview as ImportedStudioModel['preview'], artifacts }
}

function imageDimensions(bytes: Uint8Array, mime: string): [number, number] | undefined {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  if (mime === 'image/png') {
    if (bytes.length < 33 || ![137, 80, 78, 71, 13, 10, 26, 10].every((n, i) => bytes[i] === n) ||
      view.getUint32(8) !== 13 || view.getUint32(12) !== 0x49484452) return
    return [view.getUint32(16), view.getUint32(20)]
  }
  if (bytes.length < 4 || bytes[0] !== 255 || bytes[1] !== 216) return
  let at = 2
  while (at + 4 <= bytes.length) {
    if (bytes[at++] !== 255) return
    while (at < bytes.length && bytes[at] === 255) at++
    const marker = bytes[at++]
    if (marker === 217 || marker === 218 || marker === undefined) return
    if (marker === 1 || marker >= 208 && marker <= 216) continue
    if (at + 2 > bytes.length) return
    const length = view.getUint16(at)
    if (length < 2 || at + length > bytes.length) return
    if ([192, 193, 194, 195, 197, 198, 199, 201, 202, 203, 205, 206, 207].includes(marker)) {
      if (length < 7) return
      return [view.getUint16(at + 5), view.getUint16(at + 3)]
    }
    at += length
  }
}

/** Byte identity and container checks do not certify visual or physical quality. */
export async function validateImportedStudioArtifact(blob: Blob, artifact: ImportedStudioArtifact): Promise<void> {
  if (blob.size !== artifact.bytes || blob.size > IMPORTED_STUDIO_ARTIFACT_LIMIT || artifact.id === 'geometry' && blob.size > IMPORTED_STUDIO_GEOMETRY_LIMIT)
    throw new Error(`The saved artifact download is incomplete (${blob.size} of ${artifact.bytes} bytes). Retry this file, not generation.`)
  const data = await blob.arrayBuffer(), bytes = new Uint8Array(data)
  const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', data)), byte => byte.toString(16).padStart(2, '0')).join('')
  if (digest !== artifact.sha256) throw new Error('The saved artifact hash does not match its account record.')
  if (artifact.id === 'geometry' || artifact.id === 'preview-2k' || artifact.id === 'original' || artifact.id === 'source') {
    if (!hasStudioArtifactHeader(artifact.id === 'source' ? 'blend' : 'model', bytes.subarray(0, 1024), bytes.length))
      throw new Error('The saved artifact does not match its recorded format.')
  } else if (artifact.id.startsWith('texture-')) {
    const dimensions = imageDimensions(bytes, artifact.mime)
    if (!dimensions || dimensions[0] !== artifact.width || dimensions[1] !== artifact.height) throw new Error('The texture does not match its recorded pixel dimensions.')
  } else {
    try { if (!object(JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes)))) throw new Error() }
    catch { throw new Error('The saved texture manifest is invalid.') }
  }
}
