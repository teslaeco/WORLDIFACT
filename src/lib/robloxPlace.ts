import { validateBlueprint, type WorldBlueprint } from './blueprint.ts'

export const LIGHTHOUSE_PLACE = '/experiments/lighthouse/lighthouse-island.rbxlx'
const emptyValue = '<string name="Value">null</string>'

/** Fill the place's inert StringValue. User-supplied names never become Luau source. */
export function exportRobloxPlace(template: string, value: WorldBlueprint): Blob {
  const blueprint = validateBlueprint(value)
  if (!template.startsWith('<roblox version="4">') || template.split(emptyValue).length !== 2) {
    throw new Error('The Lighthouse Island place template is unavailable.')
  }
  const data = JSON.stringify(blueprint)
    .replace(/[\u007f-\uffff]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'))
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
  const xml = template.replace(emptyValue, () => '<string name="Value">' + data + '</string>')
  return new Blob([xml], { type: 'application/octet-stream' })
}
