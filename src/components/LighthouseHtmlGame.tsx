import { useState } from 'react'
import type { WorldBlueprint } from '../lib/blueprint'
import { localCrystalBlueprint, PUBLIC_CRYSTAL_PROMPT } from '../lib/crystalGame'
import CrystalGameDownload from './CrystalGameDownload'

export default function LighthouseHtmlGame({ language }: { language: 'pl' | 'en' }) {
  const polish = language === 'pl'
  const [prompt, setPrompt] = useState(PUBLIC_CRYSTAL_PROMPT)
  const [game, setGame] = useState<{ prompt: string; blueprint: WorldBlueprint }>()
  return <form data-testid="html-game-generator" onSubmit={event => {
    event.preventDefault()
    if (prompt.trim()) setGame({ prompt: prompt.trim(), blueprint: localCrystalBlueprint(prompt) })
  }}>
    <label>{polish ? 'Opis gry HTML' : 'HTML game prompt'}
      <textarea required maxLength={2000} rows={2} value={prompt} onChange={event => setPrompt(event.target.value)} />
    </label>
    <button type="submit" disabled={!prompt.trim()}>{polish ? 'Utwórz grę' : 'Create game'}</button>
    {game && <CrystalGameDownload {...game} language={language} preview />}
  </form>
}
