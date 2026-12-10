const assert = require('node:assert/strict')
const { createHash } = require('node:crypto')
const { mkdir, readFile } = require('node:fs/promises')
const { join } = require('node:path')
const { chromium } = require('playwright')

const prompt = 'Latarnia morska na małej bazaltowej wyspie, czerwony dach, domek latarnika i pięć kryształów.'

// Read the actual rendered colors. The test discovers visible collectibles without
// reading the game's private variables or depending on its placement algorithm.
function locatePixels(canvas) {
  const { width, height } = canvas
  const pixels = canvas.getContext('2d').getImageData(0, 0, width, height).data
  const gems = new Uint8Array(width * height)
  let playerX = 0, playerY = 0, playerPixels = 0, stripes = 0, meadow = 0
  for (let i = 0; i < gems.length; i++) {
    const color = (pixels[i*4] << 16) | (pixels[i*4+1] << 8) | pixels[i*4+2]
    if (color === 0x64f5d3) gems[i] = 1
    if (color === 0xb43a35) stripes++
    if (color === 0x9baf78) meadow++
    if (color === 0xf3fffc) { playerX += i % width; playerY += Math.floor(i / width); playerPixels++ }
  }
  const targets = []
  for (let i = 0; i < gems.length; i++) {
    if (!gems[i]) continue
    let x = 0, y = 0, minX = width, maxX = 0
    const queue = [i]
    gems[i] = 0
    for (let n = 0; n < queue.length; n++) {
      const p = queue[n], px = p % width
      x += px; y += Math.floor(p / width)
      minX = Math.min(minX, px); maxX = Math.max(maxX, px)
      for (const k of [p-1, p+1, p-width, p+width]) {
        if (gems[k]) { gems[k] = 0; queue.push(k) }
      }
    }
    // A filled rotating crystal is smaller than the colored ring around the player.
    if (queue.length >= 70 && maxX - minX < 18) targets.push([x / queue.length, y / queue.length])
  }
  return { targets, player:[playerX / playerPixels, playerY / playerPixels], stripes, meadow }
}

async function play(page, root, count, label, directory) {
  const canvas = root.locator('canvas'), progress = root.locator('output')
  const mode = root.locator('select'), restart = root.getByRole('button', {name:'Zagraj ponownie'})
  await canvas.scrollIntoViewIfNeeded()
  await page.waitForTimeout(100)
  assert.equal(await progress.textContent(), '0 / ' + count)
  const first = await canvas.evaluate(locatePixels)
  assert.equal(first.targets.length, count)
  if (label === 'corrected') { assert.ok(first.stripes > 900); assert.ok(first.meadow > 9000) }
  else { assert.equal(first.stripes, 0); assert.equal(first.meadow, 0) }
  await root.locator('body').screenshot({path:join(directory,label+'-start.png')})
  await mode.selectOption('keys')
  for (let step = 0; step < count * 2; step++) {
    const { targets, player } = await canvas.evaluate(locatePixels)
    if (!targets.length) break
    const [targetX,targetY] = targets[0]
    if (targets.length === 1) {
      await mode.selectOption('touch')
      const box = await canvas.boundingBox()
      await page.mouse.click(box.x + targetX/800*box.width, box.y + targetY/450*box.height)
      await root.getByText('Misja ukończona · ' + count + '/' + count, {exact:true}).waitFor({timeout:15_000})
    } else {
      await canvas.scrollIntoViewIfNeeded()
      await canvas.focus()
      for (const [delta, speed, minus, plus] of [
        [targetX-player[0],800*.37,'ArrowLeft','ArrowRight'],
        [targetY-player[1],450*.53,'ArrowUp','ArrowDown'],
      ]) {
        const key = delta < 0 ? minus : plus
        await page.keyboard.down(key)
        await page.waitForTimeout(Math.round(Math.abs(delta) / speed * 1000))
        await page.keyboard.up(key)
      }
    }
  }
  assert.equal(await progress.textContent(), 'Misja ukończona · ' + count + '/' + count)
  await restart.click()
  assert.equal(await progress.textContent(), '0 / ' + count)
  console.log(label + ':', count, 'visible targets, keyboard/touch, finish and restart passed;', first.stripes, 'red tower-band pixels')
}

async function main() {
  const [base, directory] = process.argv.slice(2)
  if (!base || !directory) throw Error('Pass the local build URL and an output directory.')
  assert.ok(['127.0.0.1','localhost','[::1]'].includes(new URL(base).hostname), 'Use the local compiled build')
  await mkdir(directory,{recursive:true})
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH})
  try {
    const ctx = await browser.newContext({acceptDownloads:true, viewport:{width:1100,height:850}})
    const external = [], errors = [], gameConsole = []
    const origin = new URL(base).origin
    await ctx.route('**/*', route => {
      const u = new URL(route.request().url())
      if ((u.protocol === 'http:' || u.protocol === 'https:') && (u.origin !== origin || !['HEAD','GET'].includes(route.request().method()))) {
        external.push(u.origin); return route.abort()
      }
      return route.continue()
    })
    await ctx.routeWebSocket('**/*', ws => ws.close())
    const p = await ctx.newPage()
    p.on('pageerror',err=>errors.push(err.message))
    p.on('console', message => {
      const source = message.location().url
      if (['error','warning'].includes(message.type()) &&
          (source === 'about:srcdoc' || source.endsWith('/public-world-crystals.html'))) {
        gameConsole.push(message.text())
      }
    })
    await p.goto(base+'/experiments/lighthouse?lang=pl')
    const form=p.getByTestId('html-game-generator')
    await form.getByRole('textbox').fill(prompt)
    await form.getByRole('button',{name:'Utwórz grę',exact:true}).click()
    const transfer=p.waitForEvent('download')
    await form.getByRole('link',{name:'Pobierz grę z kryształami · HTML'}).click()
    const file=await transfer
    assert.equal(file.suggestedFilename(),'worldifact-gra.html')
    const target=join(directory,'lighthouse-crystals-fixed.html')
    await file.saveAs(target)
    const bytes=await readFile(target)
    const frame=form.frameLocator('iframe')
    assert.equal(await frame.locator('html').getAttribute('lang'),'pl')
    await play(p,frame,5,'corrected',directory)
    await p.goto(base+'/experiments/lighthouse/public-world-crystals.html')
    await play(p,p,8,'archived',directory)
    assert.deepEqual(errors,[]); assert.deepEqual(external,[]); assert.deepEqual(gameConsole,[])
    assert.equal(ctx.serviceWorkers().length,0)
    console.log('Corrected download:',bytes.length,createHash('sha256').update(bytes).digest('hex'))
  } finally { await browser.close() }
}
main().catch(e=>{console.error(e);process.exitCode=1})
