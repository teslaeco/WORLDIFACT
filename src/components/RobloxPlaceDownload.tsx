import { useEffect, useState } from 'react'
import type { WorldBlueprint } from '../lib/blueprint'
import { exportRobloxPlace, LIGHTHOUSE_PLACE } from '../lib/robloxPlace'

export default function RobloxPlaceDownload({ blueprint, language = 'en' }: { blueprint: WorldBlueprint; language?: 'pl' | 'en' }) {
  const [result, setResult] = useState<{ blueprint: WorldBlueprint; url?: string }>()
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    let url: string | undefined
    async function prepare() {
      try {
        const response = await fetch(LIGHTHOUSE_PLACE, { signal: controller.signal })
        if (!response.ok) throw new Error('Could not load the course.')
        const file = exportRobloxPlace(await response.text(), blueprint)
        if (!controller.signal.aborted) {
          url = URL.createObjectURL(file)
          setResult({ blueprint, url })
        }
      } catch {
        if (!controller.signal.aborted) setResult({ blueprint })
      }
    }
    void prepare()
    return () => {
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [blueprint, attempt])

  if (!result || result.blueprint !== blueprint) return <span role="status">{language === 'pl' ? 'Przygotowywanie miejsca Roblox…' : 'Preparing Roblox place…'}</span>
  if (!result.url) return <button type="button" onClick={() => { setResult(undefined); setAttempt(n => n + 1) }}>{language === 'pl' ? 'Ponów przygotowanie pobrania' : 'Retry Roblox place download'}</button>
  return <a href={result.url} download="WORLDIFACT-Lighthouse-Island.rbxlx">{language === 'pl' ? 'Pobierz grę z latarnią · Roblox Studio (.rbxlx)' : 'Download playable lighthouse course · Roblox Studio (.rbxlx)'}</a>
}
