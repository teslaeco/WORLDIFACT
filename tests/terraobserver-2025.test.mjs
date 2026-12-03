import { execFileSync } from 'node:child_process'
import test from 'node:test'

test('TerraObserver scientific records, reach lookup, timing and units', () => {
  execFileSync('python3', ['-B', '-m', 'unittest', 'discover', '-s', 'earth2025/tests', '-v'], { stdio: 'pipe' })
})
