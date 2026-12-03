import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import OracleModelPreview from './OracleModelPreview'
import StudioModelThumbnail from './StudioModelThumbnail'
import StudioTextureDraft from './StudioTextureDraft'
import { useAccount } from '../lib/account'
import { listStudioModels, readStudioModel, STUDIO_ARCHIVE_EVENT, STUDIO_ARCHIVE_SIGNAL_KEY, type StudioArchiveEntry } from '../lib/studioArchive'
import { getStudioLibraryModel, isStudioLibraryTemporaryError, isStudioLibraryId, listStudioLibrary, readStudioLibraryModel, readStudioLibraryExport, readStudioLibraryArtifact, StudioLibraryAccountError } from '../lib/studioLibrary'
import { formatStudioGenerationDuration, type StudioLibraryModel } from '../lib/studioProtocol'
import { inspectGLB } from '../lib/glb'
import { previewFileName } from '../lib/studioView'
import './StudioGallery.css'

type Props = { compact?: boolean; requestedModelId?: string }
type Row = { key: string; origin: 'account'; model: StudioLibraryModel } | { key: string; origin: 'device'; model: StudioArchiveEntry }
type CloudState = { owner: string; models: StudioLibraryModel[]; cursor: string | null; loading: boolean; error: string }
type CloudScope = { owner: string; controller: AbortController; page: AbortController | null; version: number; models: StudioLibraryModel[]; cursor: string | null; loading: boolean }
const emptyCloud = (owner = ''): CloudState => ({ owner, models: [], cursor: null, loading: false, error: '' })

function generatedWith(model: StudioLibraryModel): string {
  if (model.imported) return 'General3D · TRELLIS.2-4B geometry · No AI planning call · Single reference image'
  const execution = model.studioExecution
  if (!execution) return 'Legacy model · original AI provider not recorded'
  const provider = { astra: 'GPT-6 Astra', sol: 'GPT-6.1 Sol', luna: 'GPT-6 Luna' }[execution.model]
  const mode = execution.mode === 'fast' ? 'Fast' : 'Slow / Quality'
  // The user's dropdown does not certify which model OpenAI returned.
  // Only a matching server-validated Oracle terminal receipt can do that.
  return model.providerEvidence
    ? `Oracle-confirmed: ${provider} · ${mode}`
    : `Selected: ${provider} · ${mode} · Oracle receipt not verified`
}

function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

export default function StudioGallery({ compact = false, requestedModelId = '' }: Props) {
  const { user, refresh: refreshAccount } = useAccount()
  // Background session refreshes retain the verified user. Revoke active work
  // only when that user is removed or its identity changes.
  const owner = user?.id || ''
  const currentOwner = useRef(owner)
  currentOwner.current = owner
  const scope = useRef<CloudScope | null>(null)
  const previewUrl = useRef('')
  const previewRegion = useRef<HTMLDivElement>(null)
  const previewTrigger = useRef<HTMLButtonElement | null>(null)
  const returnPreviewFocus = useRef(false)
  const operation = useRef<{ owner: string; controller: AbortController } | null>(null)
  const reloadAccountMetadata = useRef<((active: CloudScope) => Promise<void>) | null>(null)
  const targetRequest = useRef<AbortController | null>(null)
  const refreshVersion = useRef({ value: 0 })
  const [entries, setEntries] = useState<StudioArchiveEntry[]>([])
  const [cloud, setCloud] = useState<CloudState>(emptyCloud)
  const [target, setTarget] = useState<{ owner: string; id: string; model?: StudioLibraryModel; error?: string } | null>(null)
  const [query, setQuery] = useState('')
  const [expanded, setExpanded] = useState(false)
  const [miniPreview, setMiniPreview] = useState(true)
  const [selected, setSelected] = useState<{ owner: string; row: Row; url: string; byteLength: number } | null>(null)
  const [activity, setActivity] = useState({ owner: '', busyId: '', error: '' })
  const [fileProgress, setFileProgress] = useState<{ owner: string; key: string; loaded: number; total: number } | null>(null)
  const [previewRevision, setPreviewRevision] = useState(0)
  const [localError, setLocalError] = useState('')
  const [loading, setLoading] = useState(true)

  const invalidateAccount = useCallback((activeOwner: string, message: string, recoverAccount = true) => {
    const active = scope.current
    if (!active || active.owner !== activeOwner || currentOwner.current !== activeOwner) return
    active.controller.abort(); active.page?.abort(); active.version++
    active.controller = new AbortController(); active.page = null
    active.models = []; active.cursor = null; active.loading = false
    operation.current?.controller.abort(); operation.current = null
    if (previewUrl.current) URL.revokeObjectURL(previewUrl.current)
    previewUrl.current = ''
    setSelected(null); setTarget(null)
    setFileProgress(null)
    setActivity({ owner: activeOwner, busyId: '', error: '' })
    setCloud({ ...emptyCloud(activeOwner), error: message })
    if (recoverAccount) {
      const controller = active.controller, version = active.version
      void refreshAccount().then(user => {
        if (user?.id !== activeOwner || currentOwner.current !== activeOwner || scope.current !== active ||
          active.controller !== controller || controller.signal.aborted || active.version !== version) return
        // Renewed sessions may reload metadata once, never revoked file work.
        // A repeated account error must not start another refresh loop.
        return reloadAccountMetadata.current?.(active)
      }).catch(() => {})
    }
  }, [refreshAccount])

  const refreshLocal = useCallback(async () => {
    const version = ++refreshVersion.current.value
    setLoading(true)
    setLocalError('')
    try {
      const models = await listStudioModels()
      if (version === refreshVersion.current.value) setEntries(models)
    } catch (e) { if (version === refreshVersion.current.value) setLocalError(e instanceof Error ? e.message : 'Could not read the model gallery on this device.') }
    finally { if (version === refreshVersion.current.value) setLoading(false) }
  }, [])

  const loadAccountPage = useCallback(async (replace = false, recoverAccount = true) => {
    const active = scope.current
    if (!active || active.owner !== currentOwner.current || active.controller.signal.aborted || (!replace && active.loading)) return
    active.page?.abort()
    const page = new AbortController(), version = ++active.version
    active.page = page; active.loading = true
    const valid = () => scope.current === active && currentOwner.current === active.owner && active.version === version && !page.signal.aborted && !active.controller.signal.aborted
    setCloud({ owner: active.owner, models: active.models, cursor: active.cursor, loading: true, error: '' })
    try {
      const result = await listStudioLibrary(active.owner, replace ? null : active.cursor, AbortSignal.any([active.controller.signal, page.signal]))
      if (!valid()) return
      const models = new Map((replace ? [] : active.models).map(model => [model.id, model]))
      for (const model of [...result.models, ...(replace ? result.recentModels ?? [] : [])]) {
        const timing = model.generationTiming ?? active.models.find(entry => entry.id === model.id)?.generationTiming
        models.set(model.id, timing ? { ...model, generationTiming: timing } : model)
      }
      active.models = [...models.values()]
      active.cursor = result.nextCursor
      setCloud({ owner: active.owner, models: active.models, cursor: active.cursor, loading: false, error: '' })
    } catch (e) {
      if (valid()) {
        if (e instanceof StudioLibraryAccountError) invalidateAccount(active.owner, e.message, recoverAccount)
        else setCloud({ owner: active.owner, models: active.models, cursor: active.cursor, loading: false,
          error: e instanceof Error ? e.message : 'Account models are temporarily unavailable. Device copies are still available.' })
      }
    } finally { if (valid()) active.loading = false }
  }, [invalidateAccount])

  useEffect(() => {
    const active: CloudScope | null = owner ? { owner, controller: new AbortController(), page: null, version: 0, models: [], cursor: null, loading: false } : null
    scope.current = active
    setCloud(emptyCloud(owner))
    setSelected(null)
    setActivity({ owner, busyId: '', error: '' })
    if (active) void loadAccountPage(true)
    return () => {
      active?.controller.abort()
      active?.page?.abort()
      if (scope.current === active) scope.current = null
      operation.current?.controller.abort()
      operation.current = null
      if (previewUrl.current) URL.revokeObjectURL(previewUrl.current)
      previewUrl.current = ''
    }
  }, [owner, loadAccountPage])

  const loadRequestedModel = useCallback((activeOwner: string, modelId: string, recoverAccount = true) => {
    targetRequest.current?.abort()
    const controller = new AbortController()
    targetRequest.current = controller
    setTarget(null)
    if (!activeOwner || !modelId) return controller
    if (!isStudioLibraryId(modelId)) {
      setTarget({ owner: activeOwner, id: modelId, error: 'This account model link is invalid.' })
      return controller
    }
    const signal = scope.current?.owner === activeOwner ? AbortSignal.any([controller.signal, scope.current.controller.signal]) : controller.signal
    const valid = () => !signal.aborted && currentOwner.current === activeOwner && targetRequest.current === controller
    void getStudioLibraryModel(activeOwner, modelId, signal).then(model => {
      if (valid()) setTarget({ owner: activeOwner, id: modelId, model })
    }).catch(e => {
      if (valid()) {
        if (e instanceof StudioLibraryAccountError) invalidateAccount(activeOwner, e.message, recoverAccount)
        else setTarget({ owner: activeOwner, id: modelId, error: e instanceof Error ? e.message : 'This account model is unavailable.' })
      }
    })
    return controller
  }, [invalidateAccount])

  useEffect(() => {
    const controller = loadRequestedModel(owner, requestedModelId)
    return () => controller.abort()
  }, [owner, requestedModelId, loadRequestedModel])

  reloadAccountMetadata.current = active => {
    const listing = loadAccountPage(true, false)
    if (requestedModelId) loadRequestedModel(active.owner, requestedModelId, false)
    return listing
  }

  useEffect(() => {
    const refreshState = refreshVersion.current
    const update = () => { void refreshLocal(); void loadAccountPage(true) }
    const storage = (event: StorageEvent) => { if (event.key === STUDIO_ARCHIVE_SIGNAL_KEY) update() }
    void refreshLocal()
    window.addEventListener(STUDIO_ARCHIVE_EVENT, update)
    window.addEventListener('storage', storage)
    return () => {
      refreshState.value++
      window.removeEventListener(STUDIO_ARCHIVE_EVENT, update)
      window.removeEventListener('storage', storage)
    }
  }, [refreshLocal, loadAccountPage])

  const accountModels = useMemo(() => {
    const models = new Map((owner && cloud.owner === owner ? cloud.models : []).map(model => [model.id, model]))
    if (owner && target?.owner === owner && target.id === requestedModelId && target.model) models.set(target.model.id, target.model)
    return [...models.values()].sort((a, b) => Number(b.id === requestedModelId) - Number(a.id === requestedModelId) || b.completedAt.localeCompare(a.completedAt) || a.id.localeCompare(b.id))
  }, [owner, cloud, target, requestedModelId])
  const rows = useMemo<Row[]>(() => [
    ...accountModels.map(model => ({ key: `account:${owner}:${model.id}`, origin: 'account' as const, model })),
    ...entries.map(model => ({ key: `device:${model.id}`, origin: 'device' as const, model })),
  ].sort((a, b) => {
    const pinned = Number(b.origin === 'account' && b.model.id === requestedModelId) - Number(a.origin === 'account' && a.model.id === requestedModelId)
    if (pinned) return pinned
    const aTime = Date.parse(a.origin === 'account' ? a.model.completedAt : a.model.savedAt)
    const bTime = Date.parse(b.origin === 'account' ? b.model.completedAt : b.model.savedAt)
    return (Number.isFinite(bTime) ? bTime : 0) - (Number.isFinite(aTime) ? aTime : 0) || a.key.localeCompare(b.key)
  }), [owner, accountModels, entries, requestedModelId])
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const items = needle ? rows.filter(item => item.model.prompt.toLowerCase().includes(needle)) : rows
    return compact && !expanded ? items.slice(0, 6) : items
  }, [rows, query, compact, expanded])
  const cloudVisible = !!owner && cloud.owner === owner
  const busyId = activity.owner === owner ? activity.busyId : ''
  const currentSelection = selected?.owner === owner ? selected : null
  const error = [localError, cloudVisible ? cloud.error : '', activity.owner === owner ? activity.error : '',
    owner && target?.owner === owner && target.id === requestedModelId ? target.error : ''].filter(Boolean).join(' ')

  const selectedPreviewUrl = currentSelection?.url
  useEffect(() => {
    if (selectedPreviewUrl) {
      previewRegion.current?.focus({ preventScroll: true })
      previewRegion.current?.scrollIntoView({ block: 'start', behavior: 'instant' })
    } else if (returnPreviewFocus.current) {
      returnPreviewFocus.current = false
      previewTrigger.current?.focus()
    }
  }, [selectedPreviewUrl])

  function cancelDownload() {
    operation.current?.controller.abort()
    operation.current = null
    setFileProgress(null)
    setActivity({ owner, busyId: '', error: '' })
  }

  function closePreview() {
    operation.current?.controller.abort()
    operation.current = null
    setFileProgress(null)
    if (previewUrl.current) URL.revokeObjectURL(previewUrl.current)
    previewUrl.current = ''
    returnPreviewFocus.current = true
    setSelected(null)
    setActivity({ owner, busyId: '', error: '' })
  }

  async function open(item: Row, download: boolean, trigger?: HTMLButtonElement, format: 'model' | 'unreal' | 'fbx' | 'blend' | 'pbr' | { artifactId: string } = 'model') {
    const activeOwner = owner
    if (currentOwner.current !== activeOwner || (item.origin === 'account' && !activeOwner)) return
    const usesGlb = format === 'model' || format === 'unreal'
    if (!usesGlb && (item.origin !== 'account' || !download)) return
    if (!download) previewTrigger.current = trigger ?? null
    operation.current?.controller.abort()
    const active = { owner: activeOwner, controller: new AbortController() }
    operation.current = active
    const valid = () => operation.current === active && currentOwner.current === activeOwner && !active.controller.signal.aborted
    const progress = (loaded: number, total: number) => {
      if (valid() && total > 0 && loaded >= 0 && loaded <= total) setFileProgress({ owner: activeOwner, key: item.key, loaded, total })
    }
    setFileProgress(null)
    setActivity({ owner: activeOwner, busyId: item.key, error: '' })
    try {
      let selectedItem = item
      if (item.origin === 'account') {
        // Detail is requested only for this explicitly opened model. Listing
        // the library never fans out into historical worker status reads.
        try {
          const model = await getStudioLibraryModel(activeOwner, item.model.id, active.controller.signal)
          if (!valid()) return
          selectedItem = { ...item, model }
          const account = scope.current
          if (account?.owner === activeOwner) {
            account.models = account.models.map(entry => entry.id === model.id ? model : entry)
            setCloud(previous => previous.owner === activeOwner ? { ...previous, models: account.models } : previous)
          }
          setTarget(previous => previous?.owner === activeOwner && previous.id === model.id ? { ...previous, model } : previous)
        } catch (e) {
          if (!valid()) return
          if (e instanceof StudioLibraryAccountError) {
            invalidateAccount(activeOwner, e instanceof Error ? e.message : 'Sign in again to open your account models.')
            return
          }
          if (!isStudioLibraryTemporaryError(e)) throw e
          // Optional timing cannot disable a valid saved file. This receipt's
          // ownership/expiry is still checked by the existing artifact GET.
        }
      }
      const blob = selectedItem.origin === 'account'
        ? typeof format === 'object'
          ? await readStudioLibraryArtifact(activeOwner, selectedItem.model, format.artifactId, active.controller.signal, undefined, progress)
          : usesGlb
          ? await readStudioLibraryModel(activeOwner, selectedItem.model, active.controller.signal, undefined, undefined, progress)
          : await readStudioLibraryExport(activeOwner, selectedItem.model, format, active.controller.signal)
        : await readStudioModel(selectedItem.model.id)
      if (!valid()) return
      if (format === 'unreal') {
        const { packageForUnreal } = await import('../lib/unrealExport')
        const kit = await packageForUnreal(blob, { signal: active.controller.signal, onProgress: progress })
        if (valid()) downloadBlob(kit.blob, kit.name)
        return
      }
      if (format === 'model') {
        const data = await blob.arrayBuffer()
        if (!valid()) return
        inspectGLB(data)
      }
      if (download) downloadBlob(blob, format === 'model'
        ? previewFileName({ id: item.model.id, origin: 'archive', label: item.model.prompt })
        : `WORLDIFACT-${item.model.id}-${typeof format === 'object' && selectedItem.origin === 'account'
          ? selectedItem.model.imported!.artifacts.find(artifact => artifact.id === format.artifactId)!.name
          : format === 'pbr' ? 'textures.zip' : `model.${format}`}`)
      else {
        if (previewUrl.current) URL.revokeObjectURL(previewUrl.current)
        const url = URL.createObjectURL(blob)
        previewUrl.current = url
        setMiniPreview(true)
        setSelected({ owner: activeOwner, row: selectedItem, url, byteLength: blob.size })
      }
    } catch (e) {
      if (valid()) {
        if (e instanceof StudioLibraryAccountError) invalidateAccount(activeOwner, e.message)
        else setActivity({ owner: activeOwner, busyId: '', error: e instanceof Error ? e.message : 'This model could not be opened.' })
      }
    } finally {
      if (valid()) {
        operation.current = null
        setFileProgress(null)
        setActivity(previous => ({ ...previous, busyId: '' }))
      }
    }
  }

  function importedFiles(item: Row) {
    if (item.origin !== 'account' || !item.model.imported) return null
    return <details>
      <summary>Geometry and extracted textures</summary>
      <p>These buttons download separate files; they do not apply textures to the preview. Texture dimensions describe each image; they do not measure mesh quality. GAME asset; physical use is unvalidated.</p>
      {item.model.imported.artifacts.map(artifact => <div key={artifact.id}>
        <button type="button" disabled={!!busyId} onClick={() => void open(item, true, undefined, { artifactId: artifact.id })}>
          {artifact.id === 'preview-2k' ? 'Download colored preview GLB (2K)' : artifact.id === 'geometry' ? 'Download geometry GLB' : artifact.id === 'original' ? 'Download original textured GLB' : artifact.id === 'manifest' ? 'Download texture manifest'
            : artifact.id === 'source' ? 'Download source BLEND' : `Download texture ${artifact.sha256.slice(0, 8)} · ${artifact.width}×${artifact.height}`}
        </button>
        <small>{(artifact.bytes / 1048576).toFixed(2)} MB · SHA-256: {artifact.sha256}</small>
      </div>)}
    </details>
  }

  return <section className={`studio-gallery ${compact ? 'studio-gallery-compact' : ''}`} aria-labelledby="studio-gallery-title">
    <div className="studio-gallery-heading">
      <div>
        {!compact && <span className="studio-gallery-eyebrow">MY 3D MODELS</span>}
        <h2 id="studio-gallery-title">{compact ? 'Your creations' : 'Your model gallery'}</h2>
        {compact ? <details className="shop-gallery-details"><summary>About your library</summary><p>Completed Studio models on your account appear across devices. Device copies, including procedural blueprint models, stay in this browser. The device archive is not a cloud backup; keep your own file copies.</p></details> : <p>Completed Studio models on your account appear across devices. Device copies, including procedural blueprint models, stay in this browser. The device archive is not a cloud backup; keep your own file copies.</p>}
      </div>
      <div className="studio-gallery-heading-actions">
        <button type="button" disabled={loading || (cloudVisible && cloud.loading)} onClick={() => { void refreshLocal(); void loadAccountPage(true) }}>{loading || (cloudVisible && cloud.loading) ? 'Refreshing…' : 'Refresh'}</button>
        {compact && <button type="button" aria-expanded={expanded} aria-controls="studio-gallery-models" onClick={() => setExpanded(value => !value)}>{expanded ? 'Collapse library' : 'Expand library'}</button>}
        <Link to="/account/models">Open full library →</Link>
      </div>
    </div>

    {currentSelection && <div className={`studio-gallery-preview ${miniPreview ? 'studio-gallery-preview-mini' : ''}`} ref={previewRegion} tabIndex={-1} role="region" aria-label="Selected model preview">
      <div className="studio-gallery-preview-copy">
        <strong>{currentSelection.row.model.prompt}</strong>
        {currentSelection.row.origin === 'account' && <small>{generatedWith(currentSelection.row.model)}</small>}
        {currentSelection.row.origin === 'account' && currentSelection.row.model.imported?.preview === 'untextured-geometry' &&
          <small>{currentSelection.row.model.imported.revision === 'native-text-owner-library-v1' ? 'Experimental Shap-E text → 3D · Original geometry and vertex colors · Quality unreviewed' : 'Untextured geometry preview. Use the separate downloads for preserved original files.'}</small>}
        {currentSelection.row.origin === 'account' && currentSelection.row.model.imported?.preview === 'downsampled-2k' &&
          <small>Colored preview · 2048×2048 textures downsampled from the original 8K materials. Original geometry preserved; full 8K model available below.</small>}
        <small>Recorded worker generation time: {formatStudioGenerationDuration(currentSelection.row.origin === 'account' ? currentSelection.row.model.generationTiming : undefined)} · Excludes upload and queue time.</small>
        <small>{(currentSelection.byteLength / 1048576).toFixed(1)} MB · GLB · UNREVIEWED · {currentSelection.row.origin === 'account' ? 'Account model' : 'Device copy'}</small>
      </div>
      <div className="studio-gallery-actions">
        <button type="button" disabled={!!busyId} onClick={() => void open(currentSelection.row, true)}>{currentSelection.row.origin === 'account' && currentSelection.row.model.imported ? 'Download preview GLB' : 'Download original GLB'}</button>
        {currentSelection.row.origin === 'account' && !currentSelection.row.model.imported && <details>
          <summary>Other original files</summary>
          <p>Downloads are available when the original generation saved this format.</p>
          <button type="button" disabled={!!busyId} onClick={() => void open(currentSelection.row, true, undefined, 'fbx')}>Download FBX</button>
          <button type="button" disabled={!!busyId} onClick={() => void open(currentSelection.row, true, undefined, 'blend')}>Download BLEND</button>
          <button type="button" disabled={!!busyId} onClick={() => void open(currentSelection.row, true, undefined, 'pbr')}>Download texture ZIP</button>
        </details>}
        {importedFiles(currentSelection.row)}
        <button type="button" aria-expanded={!miniPreview} aria-controls="studio-gallery-model-viewport" onClick={() => setMiniPreview(value => !value)}>{miniPreview ? 'Expand 3D preview' : 'Small 3D preview'}</button>
        <button type="button" onClick={() => setPreviewRevision(value => value + 1)}>Restart preview</button>
        <button type="button" onClick={closePreview}>Close preview</button>
      </div>
      <div id="studio-gallery-model-viewport"><OracleModelPreview key={`${currentSelection.url}:${previewRevision}`} url={currentSelection.url} label={currentSelection.row.model.prompt} customerMode /></div>
      {owner && currentSelection.row.origin === 'account' && currentSelection.row.model.downloadAllowed &&
        <StudioTextureDraft key={`${owner}:${currentSelection.row.model.id}`} ownerId={owner} modelId={currentSelection.row.model.id} />}
    </div>}

    {busyId && fileProgress?.owner === owner && fileProgress.key === busyId && fileProgress.total > 0 && <div className="studio-gallery-progress" role="status" aria-live="polite">
      <label htmlFor="studio-gallery-download-progress">Reading and verifying selected file: {Math.floor(fileProgress.loaded / fileProgress.total * 100)}% · {(fileProgress.loaded / 1048576).toFixed(1)} / {(fileProgress.total / 1048576).toFixed(1)} MiB</label>
      <progress id="studio-gallery-download-progress" value={fileProgress.loaded} max={fileProgress.total} />
    </div>}
    {busyId && <button type="button" onClick={cancelDownload}>Cancel file loading</button>}
    <details className="shop-gallery-details" open={!compact}><summary>Find a creation</summary><label className="studio-gallery-search">Find a saved model
      <input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Search descriptions" />
    </label></details>

    {error && <p className="studio-gallery-error" role="alert">{error}</p>}
    {!owner && <p>Sign in to see completed Studio models on your account. Device copies below have no verified account ownership.</p>}
    {cloudVisible && cloud.loading && <p role="status">Loading account model records…</p>}
    {!loading && !(cloudVisible && cloud.loading) && !error && rows.length === 0 && <p className="studio-gallery-empty">No completed models were found here yet. Completed Studio models appear on your account automatically. Local Studio and procedural blueprint files saved in this browser also appear here.</p>}
    {!loading && rows.length > 0 && filtered.length === 0 && <p className="studio-gallery-empty">No saved models match this search.</p>}

    <div className="studio-gallery-grid" id="studio-gallery-models">
      {filtered.map(item => <article key={item.key} aria-label={item.origin === 'account' && item.model.id === requestedModelId ? 'Requested account model' : undefined}>
        <StudioModelThumbnail key={item.key} owner={owner} source={item} accountSignal={scope.current?.owner === owner ? scope.current.controller.signal : undefined} onAccountError={invalidateAccount} />
        <strong>{item.model.prompt}</strong>
        <small>{item.origin === 'account' ? 'Account model · Studio · UNREVIEWED' : item.model.source === 'blueprint' ? `Device copy · Procedural blueprint · ${item.model.generation.model} · UNREVIEWED` : 'Device copy · Studio · UNREVIEWED'}</small>
        {item.origin === 'account' && <small>{generatedWith(item.model)}</small>}
        {item.origin === 'account' && item.model.imported?.preview === 'untextured-geometry' && <small>{item.model.imported.revision === 'native-text-owner-library-v1' ? 'Experimental text → 3D · Quality unreviewed' : 'Untextured geometry preview · Separate files below'}</small>}
        <details className="shop-gallery-details" open={!compact}><summary>File details</summary>
        {item.origin === 'account' ? <>
          {item.model.id === requestedModelId && <small>Requested model</small>}
          <small>Completed: {new Date(item.model.completedAt).toLocaleString()} · GLB fetched when opened</small>
          <small>Recorded worker generation time: {formatStudioGenerationDuration(item.model.generationTiming)}{!item.model.generationTiming && ' · Open this model to check its recorded duration.'}</small>
          {!item.model.downloadAllowed && <small>This model is preserved on your account. Eligible account access is required to open its cloud file.</small>}
        </> : <>
          <small>{new Date(item.model.savedAt).toLocaleString()} · {(item.model.byteLength / 1048576).toFixed(1)} MB</small>
          <small>Recorded worker generation time: {formatStudioGenerationDuration()}.</small>
          <small>Stored only in this browser; account ownership is unverified.</small>
        </>}</details>
        <div className="studio-gallery-actions">
          <button type="button" disabled={!!busyId} onClick={event => void open(item, false, event.currentTarget)}>{busyId === item.key ? 'Opening…' : 'Preview 3D'}</button>
          <button type="button" disabled={!!busyId} onClick={() => void open(item, true)}>{item.origin === 'account' && item.model.imported ? 'Download preview GLB' : 'Download GLB'}</button>
          <button type="button" disabled={!!busyId || (item.origin === 'account' && !item.model.downloadAllowed)} onClick={() => void open(item, true, undefined, 'unreal')}>{item.origin === 'account' && item.model.imported ? 'Export preview to Unreal' : 'Export to Unreal'}</button>
        </div>
        {importedFiles(item)}
      </article>)}
    </div>
    {cloudVisible && cloud.cursor && (!compact || expanded) && <button type="button" disabled={cloud.loading} onClick={() => void loadAccountPage()}>{cloud.loading ? 'Loading…' : 'Load more account models'}</button>}
  </section>
}
