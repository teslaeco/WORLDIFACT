import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { inspectGLB } from '../lib/glb'
import { fromSilhouettes } from '../lib/silhouette-runtime/silhouette.js'
import { videoReferencePhotos } from '../lib/videoReferencePhotos'
import './SilhouetteGenerator.css'

const ModelPreview = lazy(() => import('./OracleModelPreview'))
const inputs = '/experiments/lighthouse/inputs/'
const views = ['front', 'right'] as const
type Direction = typeof views[number]
type Photo = { dataUrl: string; name: string }
type Pair = Record<Direction, Photo>
type Language = 'pl' | 'en'
type Point = [number, number]

function examples(kind: 'render' | 'sketch'): Pair {
  const name = (side: string) => side + (kind === 'sketch' ? '-sketch' : '') + '.png'
  return { front: { name: name('front'), dataUrl: inputs + name('front') },
    right: { name: name('side'), dataUrl: inputs + name('side') } }
}

async function prepareImage(file: File): Promise<Photo> {
  if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || !file.size || file.size > 20 * 1024 * 1024) throw Error()
  const bitmap = await createImageBitmap(file)
  try {
    if (!bitmap.width || !bitmap.height || bitmap.width * bitmap.height > 64_000_000) throw Error()
    const scale = Math.min(1, 768 / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(scale * bitmap.width))
    canvas.height = Math.max(1, Math.round(scale * bitmap.height))
    const ctx = canvas.getContext('2d')
    if (!ctx) throw Error()
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    return { name: file.name, dataUrl: canvas.toDataURL('image/png') }
  } finally { bitmap.close() }
}

function Outline({ photo, pl, onDone }: { photo: Photo; pl: boolean; onDone: (photo?: Photo) => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [points, setPoints] = useState<Point[]>([])
  const image = useRef<HTMLImageElement>(null)
  const [error, setError] = useState(false)
  useEffect(() => { dialog.current?.showModal() }, [])
  const valid = points.length > 2 && Math.abs(points.reduce((sum, [x, y], i) => {
    const next = points[(i + 1) % points.length]
    return sum + x * next[1] - y * next[0]
  }, 0)) > 0.0001
  function apply() {
    if (!image.current || !valid) return
    const canvas = document.createElement('canvas')
    canvas.width = image.current.naturalWidth
    canvas.height = image.current.naturalHeight
    const ctx = canvas.getContext('2d')
    if (!ctx) { setError(true); return }
    ctx.beginPath()
    points.forEach(([u, v], i) => { if (!i) ctx.moveTo(u * canvas.width, v * canvas.height); else ctx.lineTo(u * canvas.width, v * canvas.height) })
    ctx.closePath()
    ctx.clip()
    ctx.drawImage(image.current, 0, 0)
    onDone({ ...photo, dataUrl: canvas.toDataURL('image/png') })
  }
  return <dialog ref={dialog} onCancel={() => onDone()} className="silhouette-dialog">
    <h3>{pl ? 'Zaznacz obiekt' : 'Outline the subject'}</h3>
    <p>{pl ? 'Kliknij kolejne punkty obrysu. Pozostaw margines wokół obiektu.' : 'Click around the outline. Leave a margin around the object.'}</p>
    <div className="silhouette-outline" onPointerDown={event => {
      const rect = event.currentTarget.getBoundingClientRect()
      setPoints([...points, [(event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height]])
    }}>
      <img ref={image} alt={photo.name} src={photo.dataUrl} draggable={false} />
      <svg viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden="true"><polygon points={points.map(p => p.join(',')).join(' ')} /></svg>
    </div>
    <p>{pl ? 'Punkty' : 'Points'} · {points.length}</p>
    {error && <p role="alert">{pl ? 'Brak obsługi edycji obrazu.' : 'Image editing is unavailable.'}</p>}
    <button type="button" disabled={!points.length} onClick={() => setPoints(points.slice(0, -1))}>{pl ? 'Cofnij punkt' : 'Undo point'}</button>
    <button type="button" onClick={() => onDone()}>{pl ? 'Anuluj' : 'Cancel'}</button>
    <button type="button" disabled={!valid} onClick={apply}>{pl ? 'Zastosuj obrys' : 'Apply outline'}</button>
  </dialog>
}

export default function SilhouetteGenerator({ language = 'pl' }: { language?: Language }) {
  const pl = language === 'pl'
  const [pair, setPair] = useState<Pair>(() => examples('render'))
  const [frames, setFrames] = useState<Photo[]>([])
  const [outline, setOutline] = useState<Direction | null>(null)
  const [busy, setBusy] = useState(false), [error, setError] = useState('')
  const [result, setResult] = useState<{ url: string; triangles: number } | null>(null)
  const mounted = useRef(true)
  useEffect(() => { mounted.current = true; return () => { mounted.current = false } }, [])
  useEffect(() => () => { if (result) URL.revokeObjectURL(result.url) }, [result])
  const label = (v: Direction) => v === 'front' ? (pl ? 'Przód' : 'Front') : (pl ? 'Prawy bok' : 'Right side')
  function replace(next: Pair) { setPair(next); setResult(null); setError('') }
  async function changeInput(task: () => Promise<void>) {
    setBusy(true); setError('')
    try { await task() }
    catch { if (mounted.current) setError(pl ? 'Nie udało się odczytać pliku. Wybierz inny obraz lub film.' : 'The file could not be decoded. Choose another image or video.') }
    finally { if (mounted.current) setBusy(false) }
  }
  async function readVideo(file?: File) {
    await changeInput(async () => {
      const isExample = !file
      if (!file) {
        const response = await fetch(inputs + 'front-side.mp4', { credentials: 'omit' })
        if (!response.ok) throw Error()
        file = new File([await response.blob()], 'front-side.mp4', { type: 'video/mp4' })
      }
      if (!file.size || file.size > 40 * 1024 * 1024) throw Error()
      const next = await videoReferencePhotos(file)
      if (!mounted.current) return
      setFrames(next)
      if (isExample) replace({ front: next[0], right: next[2] })
    })
  }
  async function generate() {
    if (pair.front.dataUrl === pair.right.dataUrl) {
      setError(pl ? 'Wybierz dwa różne ujęcia tego samego obiektu.' : 'Choose two different views of the same object.')
      return
    }
    setBusy(true); setError(''); setResult(null)
    try {
      const blob = await fromSilhouettes(views.map(view => ({ view, dataUrl: pair[view].dataUrl })), 'hq', 1024)
      const geometry = inspectGLB(await blob.arrayBuffer())
      if (mounted.current) setResult({ url: URL.createObjectURL(blob), triangles: geometry.triangles })
    } catch { if (mounted.current) setError(pl ? 'Oba widoki muszą przedstawiać cały obiekt z marginesem na przezroczystym lub jednolitym tle. Możesz zaznaczyć obrys.' : 'Both views need the complete object, a margin and a transparent or uniform background. Use the outline tool if needed.') }
    finally { if (mounted.current) setBusy(false) }
  }
  return <section className="lh-section silhouette-generator" aria-labelledby="silhouette-title">
    <h2 id="silhouette-title">{pl ? 'Model z dwóch obrysów' : 'Build from two silhouettes'}</h2>
    <p>{pl ? 'Ustaw pionowo przód i prawy bok tego samego obiektu. Przeglądarka przecina oba obrysy. Kolory zakrytych powierzchni są szacowane, a mapa normalnych jest proceduralna.' : 'Choose upright front and right-side views of the same object. Your browser intersects the silhouettes. Hidden surface colors are estimated and the normal map is procedural.'}</p>
    <fieldset disabled={busy}>
      <legend>{pl ? 'Wejścia' : 'Inputs'}</legend>
      <div className="silhouette-actions">
        <button type="button" onClick={() => { replace(examples('render')); setFrames([]) }}>{pl ? 'Użyj renderów' : 'Use renders'}</button>
        <button type="button" onClick={() => { replace(examples('sketch')); setFrames([]) }}>{pl ? 'Użyj szkiców' : 'Use sketches'}</button>
        <button type="button" onClick={() => void readVideo()}>{pl ? 'Użyj filmu z dwoma ujęciami' : 'Use two-shot video'}</button>
      </div>
      <div className="silhouette-views">{views.map(view => <div key={view}>
        <strong>{label(view)}</strong><img alt={label(view) + ' · ' + pair[view].name} src={pair[view].dataUrl} />
        <label>{pl ? 'Wybierz obraz' : 'Choose image'}<input aria-label={label(view)} type="file" accept="image/png,image/webp,image/jpeg"
          onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; if (file) void changeInput(async () => {
            const photo = await prepareImage(file); if (mounted.current) replace({ ...pair, [view]: photo })
          }) }} /></label>
        <button type="button" onClick={() => setOutline(view)}>{pl ? 'Zaznacz obiekt' : 'Outline subject'}</button>
      </div>)}</div>
      <label>{pl ? 'Wczytaj własny film (do 40 MB)' : 'Import your video (up to 40 MB)'}<input type="file" accept="video/mp4,video/webm"
        onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; if (file) void readVideo(file) }} /></label>
      {frames.length > 0 && <div className="silhouette-frames">{frames.map((frame, i) => <div key={i}>
        <img src={frame.dataUrl} alt={frame.name} /><small>{frame.name}</small>
        {views.map(v => <button key={v} type="button" aria-label={label(v) + ' · ' + frame.name}
          onClick={() => replace({ ...pair, [v]: frame })}>{label(v)}</button>)}
      </div>)}</div>}
      <button className="silhouette-build" type="button" onClick={() => void generate()}>{pl ? 'Generuj model GLB' : 'Generate GLB'}</button>
    </fieldset>
    {outline && <Outline photo={pair[outline]} pl={pl} onDone={photo => { if (photo) replace({ ...pair, [outline]: photo }); setOutline(null) }} />}
    {busy && <p role="status">{pl ? 'Przetwarzanie lokalne…' : 'Processing locally…'}</p>}
    {error && <p role="alert">{error}</p>}
    {result && <div className="silhouette-result"><p>{result.triangles.toLocaleString(language)} {pl ? 'trójkątów' : 'triangles'} · 1024 × 1024 px</p>
      <a href={result.url} download="worldifact-visual-hull.glb">{pl ? 'Pobierz wygenerowany GLB' : 'Download generated GLB'}</a>
      <Suspense fallback={null}><ModelPreview url={result.url} label={pl ? 'Model z obrysów' : 'Silhouette model'} language={language} customerMode /></Suspense>
    </div>}
  </section>
}
