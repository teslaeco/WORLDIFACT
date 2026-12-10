import { lazy, Suspense, useEffect, useState } from 'react'

const ModelPreview = lazy(() => import('./OracleModelPreview'))

export default function LighthouseModelPreview({ path, label, lang }: {path: string; label: string; lang: 'pl' | 'en'}) {
  const [url, setUrl] = useState('')
  const [failed, setFailed] = useState(false)
  const pl = lang === 'pl'
  useEffect(() => {
    const abort = new AbortController()
    let objectURL = ''
    async function read() {
      try {
        const response = await fetch(path, { credentials: 'omit', signal: abort.signal, redirect: 'error' })
        if (!response.ok) throw new Error('Artifact unavailable')
        const blob = await response.blob()
        if (abort.signal.aborted) return
        objectURL = URL.createObjectURL(blob)
        setUrl(objectURL)
      } catch {
        if (!abort.signal.aborted) setFailed(true)
      }
    }
    void read()
    return () => { abort.abort(); if (objectURL) URL.revokeObjectURL(objectURL) }
  }, [path])
  if (failed) return <p role="alert">{pl ? 'Nie udało się otworzyć modelu.' : 'The model could not be opened.'}</p>
  const loading = <p role="status">{pl ? 'Wczytywanie modelu…' : 'Loading the model…'}</p>
  return url ? <Suspense fallback={loading}><ModelPreview url={url} label={label} language={lang} customerMode /></Suspense> : loading
}
