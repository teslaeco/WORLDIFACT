import { useState } from 'react'
import { demoBlueprint, type WorldBlueprint } from '../lib/blueprint'
import RobloxPlaceDownload from './RobloxPlaceDownload'

export default function LighthouseGameExport({ language }: { language: 'pl' | 'en' }) {
  const [blueprint, setBlueprint] = useState<WorldBlueprint | null>(null)
  if (blueprint) return <RobloxPlaceDownload blueprint={blueprint} language={language} />
  return <button type="button" onClick={() => setBlueprint({ ...demoBlueprint('ocean village'), title: 'Lighthouse Island' })}>
    {language === 'pl' ? 'Generuj grę Roblox lokalnie' : 'Generate Roblox game locally'}
  </button>
}
