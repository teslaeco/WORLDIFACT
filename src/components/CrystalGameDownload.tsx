import { useMemo } from 'react'
import type { WorldBlueprint } from '../lib/blueprint'
import { crystalGameHtml } from '../lib/crystalGame'
import template from '../lib/crystal-game.html?raw'

type Props = { blueprint: WorldBlueprint; prompt: string; language?: 'pl' | 'en'; preview?: boolean }

export default function CrystalGameDownload({ blueprint, prompt, language = 'en', preview = false }: Props) {
  const file = useMemo(() => {
    try {
      const html = crystalGameHtml(template, prompt, blueprint, language)
      return { html, url: 'data:text/html;charset=utf-8,' + encodeURIComponent(html) }
    } catch (reason) {
      return { error: reason instanceof Error ? reason.message : 'Invalid game.' }
    }
  }, [blueprint, prompt, language])
  if (file.error) return <p role="alert">{file.error}</p>
  return <div>
    <a download="worldifact-gra.html" href={file.url}>{language === 'pl' ? 'Pobierz grę z kryształami · HTML' : 'Download crystal game · HTML'}</a>
    {preview && <iframe srcDoc={file.html} title={language === 'pl' ? 'Gra z kryształami' : 'Crystal game'} sandbox="allow-scripts"
      style={{ display: 'block', marginTop: '0.8rem', width: '100%', height: 'clamp(350px, 67vw, 695px)', border: 0 }} />}
  </div>
}
