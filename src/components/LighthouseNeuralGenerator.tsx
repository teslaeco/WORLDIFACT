import { useEffect, useRef, useState } from 'react'
import LighthouseModelPreview from './LighthouseModelPreview'

type Mode = 'text' | 'image'
type State = 'idle' | 'queued' | 'running' | 'completed' | 'error'
type Job = {mode: Mode; state: State; id?: string}
type Jobs = Record<Mode, Job>
const modes: Mode[] = ['text', 'image']
const idle: Jobs = {text: {mode: 'text', state: 'idle'}, image: {mode: 'image', state: 'idle'}}
const study = '/experiments/lighthouse'
const queueUrl = study + '/_local-shape/'
const artifacts = (mode: Mode) => study + '/shap-e/' + mode + '/'

function parse(value: unknown, mode: Mode): Job {
  const job = value as Job | undefined
  if (job?.mode !== mode || !['idle', 'queued', 'running', 'completed', 'error'].includes(job.state) ||
      (job.state !== 'idle' && (typeof job.id !== 'string' || !new RegExp('^shap-e-' + mode + '-[0-9a-f]{32}$').test(job.id))))
    throw new Error('Unrecognized study job')
  return {mode, state: job.state, id: job.id}
}

const sessionKey = 'worldifact-lighthouse-cpu-queue-v1'
const isPending = (jobs: Jobs) => modes.some(mode => ['running', 'queued'].includes(jobs[mode].state))

const confirmationKey = sessionKey + '-unconfirmed'
function needsConfirmation() {
  try { return import.meta.env.DEV && sessionStorage.getItem(confirmationKey) === '1' } catch { return false }
}
function confirmPending(value: boolean) {
  try {
    if (value) sessionStorage.setItem(confirmationKey, '1')
    else sessionStorage.removeItem(confirmationKey)
  } catch { /* The same-origin queue also deduplicates a repeated request. */ }
}

function previousJobs(): Jobs {
  if (import.meta.env.DEV) {
    try {
      const session = JSON.parse(sessionStorage.getItem(sessionKey) || 'null')
      if (session) return {text: parse(session.text, 'text'), image: parse(session.image, 'image')}
    } catch { /* An empty or expired session is recovered from the worker. */ }
  }
  return idle
}

function remember(jobs: Jobs) {
  try { sessionStorage.setItem(sessionKey, JSON.stringify(jobs)) } catch { /* The server retains the jobs. */ }
}

async function savedJob(mode: Mode, signal: AbortSignal) {
  try {
    const response = await fetch(artifacts(mode) + 'job.json', {signal, credentials: 'omit'})
    if (!response.ok) return idle[mode]
    const job = parse(await response.json(), mode)
    return job.state === 'completed' ? job : idle[mode]
  } catch { return idle[mode] }
}

function ConditioningText({pl}: {pl: boolean}) {
  const [text, setText] = useState<string | null>(null)
  useEffect(() => {
    const abort = new AbortController()
    async function read() {
      try {
        const response = await fetch(artifacts('text') + 'receipt.json', {signal: abort.signal, credentials: 'omit'})
        if (!response.ok) throw new Error('Missing receipt')
        const receipt = await response.json()
        if (typeof receipt.conditioning_text !== 'string' || !receipt.conditioning_text) throw new Error('Missing conditioning text')
        if (!abort.signal.aborted) setText(receipt.conditioning_text)
      } catch {
        if (!abort.signal.aborted) setText('')
      }
    }
    void read()
    return () => abort.abort()
  }, [])
  if (text) return <blockquote lang="en">{text}</blockquote>
  return <p role="status">{text === null ? (pl ? 'Wczytywanie opisu…' : 'Loading prompt…') :
    (pl ? 'Nie udało się odczytać opisu z metadanych.' : 'The conditioning prompt could not be read from the receipt.')}</p>
}

export default function LighthouseNeuralGenerator({language}: {language: 'pl' | 'en'}) {
  const pl = language === 'pl'
  const [jobs, setJobs] = useState<Jobs>(previousJobs)
  const [disconnected, setDisconnected] = useState(false)
  const [enabled, setEnabled] = useState(false)
  const [showModel, setShowModel] = useState<Mode | null>(null)
  const [sending, setSending] = useState<Mode | null>(null)
  const [error, setError] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const inFlight = useRef(false)
  const latestJobs = useRef(jobs)
  const pending = useRef(isPending(jobs) || needsConfirmation())
  useEffect(() => {
    const abort = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function read() {
      if (import.meta.env.DEV) {
        try {
          const response = await fetch(queueUrl + 'status', {cache: 'no-store', signal: abort.signal})
          if (response.ok) {
            const status = await response.json()
            const latest = {text: parse(status.text, 'text'), image: parse(status.image, 'image')}
            if (abort.signal.aborted) return
            latestJobs.current = latest
            remember(latest)
            setJobs(latest)
            if (!inFlight.current) confirmPending(false)
            setDisconnected(false)
            setEnabled(true)
            pending.current = isPending(latest)
            if (pending.current)
              timer = setTimeout(() => { void read() }, 2000)
            return
          }
        } catch { /* The same study page also works with static artifacts alone. */ }
        if (pending.current && !abort.signal.aborted) {
          setDisconnected(true)
          setEnabled(false)
          timer = setTimeout(() => { void read() }, 3000)
          return
        }
      }
      const [text, image] = await Promise.all(modes.map(mode => savedJob(mode, abort.signal)))
      if (!abort.signal.aborted) {
        latestJobs.current = {text, image}
        setJobs(latestJobs.current)
        setEnabled(false)
      }
    }
    void read()
    return () => { abort.abort(); clearTimeout(timer) }
  }, [refresh])

  async function submit(mode: Mode) {
    if (inFlight.current) return
    inFlight.current = true
    confirmPending(true)
    pending.current = true
    setSending(mode)
    setError(false)
    try {
      const current = jobs[mode]
      const headers = {'X-Worldifact-Study': 'lighthouse', ...(current.state === 'error' && current.id ? {'If-Match': current.id} : {})}
      const response = await fetch(queueUrl + mode, {method: 'POST', headers, credentials: 'same-origin'})
      if (!response.ok) throw new Error('Could not enqueue')
      const job = parse(await response.json(), mode)
      if (job.state === 'running' || job.state === 'queued') pending.current = true
      const latest = {...latestJobs.current, [mode]: job}
      latestJobs.current = latest
      remember(latest)
      setJobs(latest)
    } catch { setError(true) }
    finally {
      inFlight.current = false
      setSending(null)
      setRefresh(count => count + 1)
    }
  }

  const labels = {
    idle: pl ? 'Gotowe do uruchomienia' : 'Ready to run', queued: pl ? 'W kolejce' : 'Queued',
    running: pl ? 'Model pracuje na CPU' : 'Model running on CPU',
    completed: pl ? 'Generacja zakończona' : 'Generation complete', error: pl ? 'Błąd generacji' : 'Generation failed',
  }
  return <section className="lh-section" aria-labelledby="lh-shape-title">
    <h2 id="lh-shape-title">Shap-E · CPU</h2>
    <p>{pl ? 'Dwie próby dla tej samej latarni wykorzystują opis tekstowy i render referencyjny.' :
      'Two runs use the prompt and the reference render of the same lighthouse.'}</p>
    {disconnected && <p role="status">{pl ?
      'Utracono połączenie z lokalnym procesem. Widoczny jest ostatni znany stan. Trwa ponawianie połączenia.' :
      'Local worker connection lost. Showing the last known job status while reconnecting.'}</p>}
    <div className="lh-neural-jobs">{modes.map(mode => {
      const job = jobs[mode]
      const input = mode === 'text' ? 'prompt.txt' : 'reference.png'
      const name = mode === 'text' ? (pl ? 'Tekst → model 3D' : 'Text → 3D model') :
        (pl ? 'Obraz → model 3D' : 'Image → 3D model')
      return <article key={mode}>
        <h3>{name}</h3>
        <a href={study + '/inputs/' + input}>{pl ? 'Wejście' : 'Input'} · {input}</a>
        <p role="status">{job.state === 'idle' && !enabled ?
          (pl ? 'Brak zapisanego wyniku' : 'No recorded output') : labels[job.state]}</p>
        {enabled && (job.state === 'idle' || job.state === 'error') &&
          <button type="button" disabled={sending !== null} onClick={() => void submit(mode)}>
            {job.state === 'error' ? (pl ? 'Ponów generację' : 'Retry generation') : (pl ? 'Uruchom' : 'Run')} · {mode}
          </button>}
        {job.id && <small>{pl ? 'Zadanie' : 'Job'} <code>{job.id}</code></small>}
        {job.state === 'completed' && <div className="lh-downloads">
          <button type="button" aria-expanded={showModel === mode} onClick={() => setShowModel(showModel === mode ? null : mode)}>
            {showModel === mode ? (pl ? 'Zamknij podgląd' : 'Close preview') : (pl ? 'Obejrzyj model' : 'View model')}
          </button>
          <a download href={artifacts(mode) + 'model.glb'}>{pl ? 'Pobierz model' : 'Download model'} · GLB ↓</a>
          <a download href={artifacts(mode) + 'texture.png'}>{pl ? 'Tekstura' : 'Texture'} · PNG ↓</a>
          <a download href={artifacts(mode) + 'receipt.json'}>{pl ? 'Metadane' : 'Run receipt'} · JSON ↓</a>
        </div>}
      </article>
    })}</div>
    {showModel && jobs[showModel].state === 'completed' && <div className="lh-shape-comparison">
      <section>
        <h3>{showModel === 'image' ? (pl ? 'Render wejściowy' : 'Input render') : (pl ? 'Dokładny opis wejściowy' : 'Exact input prompt')}</h3>
        {showModel === 'image' ? <img src={study + '/inputs/reference.png'} width="900" height="720"
          alt={pl ? 'Render latarni podany do modelu Shap-E' : 'Reference render of the lighthouse supplied to Shap-E'} /> : <ConditioningText pl={pl} />}
      </section>
      <section>
        <h3>{pl ? 'Wynik 3D' : '3D result'}</h3>
        <div className="lh-terrain-stage lh-shape-stage"><LighthouseModelPreview key={showModel} path={artifacts(showModel) + 'model.glb'} lang={language}
          label={showModel === 'text' ? (pl ? 'Model Shap-E z tekstu' : 'Shap-E text result') :
            (pl ? 'Model Shap-E z obrazu' : 'Shap-E image result')} /></div>
        <a download href={artifacts(showModel) + 'model.glb'}>{pl ? 'Pobierz wynik (GLB)' : 'Download result (GLB)'} ↓</a>
      </section>
      <section>
        <h3>{pl ? 'Tekstura modelu' : 'Baked texture'}</h3>
        <img src={artifacts(showModel) + 'texture.png'} alt={pl ? 'Atlas kolorów UV pobranego modelu' : 'UV color atlas baked into the downloadable model'} />
        <a download href={artifacts(showModel) + 'texture.png'}>{pl ? 'Pobierz atlas (PNG)' : 'Download atlas (PNG)'} ↓</a>
      </section>
    </div>}
    {error && <p role="alert">{pl ? 'Nie udało się potwierdzić przyjęcia zadania. Sprawdź jego stan.' :
      'The worker did not confirm the request. Check the job status.'}</p>}
  </section>
}
