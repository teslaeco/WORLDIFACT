const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const {mkdir,readFile} = require('node:fs/promises')
const {join,resolve} = require('node:path')
const {createHash} = require('node:crypto')
;(async()=>{
 const [base, output] = process.argv.slice(2)
 if (!base || !output) throw Error('Pass the locally served site URL and an output directory.')
 const directory = resolve(output)
 await mkdir(directory, {recursive:true})
 const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true})
 const ctx=await browser.newContext({acceptDownloads:true,isMobile:true,viewport:{width:390,height:844},deviceScaleFactor:1})
 const p=await ctx.newPage(), errors=[], gameConsole=[]
 p.on('pageerror',err=>errors.push(err.message))
 p.on('console',entry=>{if(p.url().endsWith('/five-checkpoints.html') && ['error','warning'].includes(entry.type())) gameConsole.push({text:entry.text(),location:entry.location().url})})
 try {
  await p.goto(base+'/experiments/lighthouse?lang=en')
  await p.getByRole('button',{name:'Generate Roblox game locally'}).click()
  const download=p.waitForEvent('download')
  await p.getByRole('link',{name:'Download playable lighthouse course · Roblox Studio (.rbxlx)'}).click()
  const file=await download
  assert.equal(file.suggestedFilename(),'WORLDIFACT-Lighthouse-Island.rbxlx')
  await file.saveAs(join(directory,'WORLDIFACT-Lighthouse-Island.rbxlx'))
  const bytes=await readFile(join(directory,'WORLDIFACT-Lighthouse-Island.rbxlx'))
  console.log('Generate button → actual Chromium download:',bytes.length,createHash('sha256').update(bytes).digest('hex'))
  for (const [name, expected] of [
    ['five-checkpoints.html', '28210595dc2971a246a82a382691b5e82989a140fb06dc0135202280597c295a'],
    ['lighthouse-crystals-fixed.html', 'c61b09cebfc4771308fa4c462e8b51eef8b01f9d1a1027082637de3f5f2999d8'],
    ['public-world-crystals.html', '022ab09bf6f1407b5ff28b78bf5172a3511d4342180e60f1d3cfe5f61501fe2f'],
  ]) {
    const sampleLink=p.locator('a[href$="' + name + '"][download]')
    assert.equal(await sampleLink.count(), 1)
    const transfer=p.waitForEvent('download')
    await sampleLink.click()
    const html=await transfer
    await html.saveAs(join(directory,name))
    const hash=createHash('sha256').update(await readFile(join(directory,name))).digest('hex')
    assert.equal(hash,expected)
    console.log('HTML shelf actual Chromium download:',name,hash)
  }
  await p.goto(base+'/experiments/lighthouse/five-checkpoints.html')
  assert.equal(await p.locator('#status').innerText(),'Punkt 1 z 5')
  await p.locator('[data-d="2,0"]').click()
  assert.equal(await p.locator('#player').getAttribute('cx'),'10')
  await p.keyboard.press('ArrowRight')
  assert.equal(await p.locator('#player').getAttribute('cx'),'12')
  for(let i=0;i<5;i++){
   const gate=p.locator('#gates circle').nth(i)
   const pos=await gate.boundingBox()
   await p.mouse.click(pos.x+pos.width/2,pos.y+pos.height/2)
  }
  assert.equal(await p.locator('#status').innerText(),'Meta: 5/5')
  await p.locator('#restart').click();assert.equal(await p.locator('#status').innerText(),'Punkt 1 z 5')
  assert.equal(await p.locator('#player').getAttribute('cx'),'8')
  assert.deepEqual(errors,[])
  // Chromium may request an implicit root site icon, which the sample does not reference.
  const siteIcon404 = entry => entry.location === new URL('/favicon.ico', base).href && entry.text.includes('404')
  assert.deepEqual(gameConsole.filter(entry => !siteIcon404(entry)),[])
  for (const entry of gameConsole.filter(siteIcon404)) console.log('Site console:', entry.text, entry.location)
  console.log('HTML game: D-pad click, ArrowRight, pointer to five checkpoints, finish, restart; no game-script warnings/errors.')
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1})
