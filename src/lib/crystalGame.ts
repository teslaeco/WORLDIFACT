import { demoBlueprint, validateBlueprint, type WorldBlueprint } from './blueprint.ts'

export const PUBLIC_CRYSTAL_PROMPT = 'Latarnia morska na małej bazaltowej wyspie, czerwony dach, domek latarnika i pięć kryształów.'
const countWords: Record<string, number> = {
  zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10,
  eleven: 11, twelve: 12, thirteen: 13, fourteen: 14, fifteen: 15, sixteen: 16, seventeen: 17, eighteen: 18, nineteen: 19,
  jedenascie: 11, dwanascie: 12, trzynascie: 13, czternascie: 14, pietnascie: 15, szesnascie: 16, siedemnascie: 17, osiemnascie: 18, dziewietnascie: 19,
  jeden: 1, dwa: 2, trzy: 3, cztery: 4, piec: 5, piecioma: 5, szesc: 6, siedem: 7, osiem: 8, dziewiec: 9, dziesiec: 10,
}
const tens: Record<string, number> = {
  twenty: 20, thirty: 30, forty: 40, fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90,
  dwadziescia: 20, trzydziesci: 30, czterdziesci: 40, piecdziesiat: 50, szescdziesiat: 60,
  siedemdziesiat: 70, osiemdziesiat: 80, dziewiecdziesiat: 90,
}
function normalize(text: string) {
  return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replaceAll('ł', 'l')
}

const lighthouse = /\b(?:lighthouse|latarn[a-z]*)\b/

export function localCrystalBlueprint(prompt: string): WorldBlueprint {
  const draft = demoBlueprint(prompt)
  return lighthouse.test(normalize(prompt)) ? { ...draft, title: 'Lighthouse Island', biome: 'ocean' } : draft
}

export function crystalGameConfig(prompt: string, value: WorldBlueprint, language: 'pl' | 'en' = 'en') {
  const blueprint = validateBlueprint(value)
  const title = prompt.trim() || blueprint.title
  const description = normalize(title).replace(/(?<=[a-z])-(?=[a-z])/g, ' ')
  const match = /(?:^|[\s,:;(])(-?\d+(?:[.,]\d+)?|[a-z]+)\s+(?:crystals?|gems?|krysztal(?:y|ow|ami)?)(?:\b|$)/.exec(description)
  let count = 8
  if (match) {
    const token = match[1]
    if (/^-?\d/.test(token)) count = Number(token.replace(',', '.'))
    else if (Object.hasOwn(tens, token)) count = tens[token]
    else if (Object.hasOwn(countWords, token)) {
      count = countWords[token]
      const preceding = /([a-z]+)$/.exec(description.slice(0, match.index))?.[1]
      if (count < 10 && preceding && Object.hasOwn(tens, preceding)) count += tens[preceding]
    }
  }
  if (!Number.isInteger(count) || count < 1 || count > 64) {
    throw new RangeError(language === 'pl' ? 'Wybierz od 1 do 64 kryształów.' : 'Choose between 1 and 64 crystals.')
  }
  let seed = 2166136261
  for (const ch of title) seed = Math.imul(seed ^ ch.codePointAt(0)!, 16777619) >>> 0
  return {
    title: title.slice(0, 100), seed, count,
    scene: lighthouse.test(description + ' ' + normalize(blueprint.title)) ? 'lighthouse' : 'plain',
    language, back: '#102334', accent: '#64f5d3', refs: [],
  }
}

export function crystalGameHtml(template: string, prompt: string, blueprint: WorldBlueprint, language: 'pl' | 'en') {
  const config = crystalGameConfig(prompt, blueprint, language)
  // JSON is inserted as script data. A prompt must never close the script element.
  const json = JSON.stringify(config).replaceAll('<', '\\u003c').replaceAll('>', '\\u003e').replaceAll('&', '\\u0026')
  return template.replace('__WORLDIFACT_GAME_CONFIG__', () => json)
}
