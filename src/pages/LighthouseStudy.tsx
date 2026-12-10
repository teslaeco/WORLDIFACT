import { lazy, Suspense, useEffect, useState } from 'react'
import LighthouseGameExport from '../components/LighthouseGameExport'
import LighthouseHtmlGame from '../components/LighthouseHtmlGame'
import StaticModel from '../components/LighthouseModelPreview'
import './LighthouseStudy.css'

const LighthouseNeuralGenerator = lazy(() => import('../components/LighthouseNeuralGenerator'))
const SilhouetteGenerator = lazy(() => import('../components/SilhouetteGenerator'))
const base = '/experiments/lighthouse'
const inputs = base + '/inputs/'
type Language = 'pl' | 'en'
type View = 'still' | 'sketch' | 'film' | 'model' | 'texture'

function modelLabel(pl: boolean) { return pl ? 'Latarnia na bazaltowej wyspie' : 'Lighthouse on a basalt island' }


const views: { id: View; pl: string; en: string }[] = [
  { id: 'still', pl: 'Render', en: 'Still' }, { id: 'sketch', pl: 'Szkic', en: 'Sketch' },
  { id: 'film', pl: 'Film', en: 'Video' }, { id: 'model', pl: 'Model 3D', en: '3D model' },
  { id: 'texture', pl: 'Tekstura', en: 'Texture' }
]
const caption = {
  still: ['Render autorskiej sceny w Blenderze. Kamera obejmuje wieżę, domek i brzeg wyspy.', 'A Blender render of the authored reference scene, showing the tower, cottage and shoreline.'],
  sketch: ['Szkic tej samej latarni wykonany z osobno narysowanych linii dachu, galerii, okien i skał.', 'A line study of the same lighthouse with individually authored strokes for the roof, gallery, windows and rocks.'],
  film: ['Pełny obrót kamery wokół sceny. 32 renderowane klatki w 4 sekundy.', 'One full camera orbit around the scene. 32 rendered frames in 4 seconds.'],
  model: ['Model referencyjny zawiera materiały i teksturę muru. Obracaj go lub wybierz widok.', 'The authored reference model includes materials and a masonry texture. Rotate it or select a view.'],
  texture: ['Mapa koloru tynku 256 × 256 px, zapisana także wewnątrz referencyjnego pliku GLB.', 'The 256 × 256 plaster base-color map is also embedded in the reference GLB.']
}
const files = [
  ['prompt.txt', 'Opis obiektu', 'Object description', 'TXT'], ['reference.png', 'Render wejściowy', 'Still reference', 'PNG'],
  ['orbit.mp4', 'Obrót kamery', 'Camera orbit', 'MP4'], ['sketch.png', 'Szkic liniowy', 'Line study', 'PNG'],
  ['front-side.mp4', 'Film z przodu i z boku', 'Front and side clip', 'MP4'],
  ['reference.glb', 'Model referencyjny', 'Reference model', 'GLB'], ['plaster.png', 'Tekstura tynku', 'Plaster texture', 'PNG']
]

export default function LighthouseStudy() {
  const [lang, setLang] = useState<Language>(() => {
    const query = new URLSearchParams(location.search).get('lang')
    return query === 'pl' || query === 'en' ? query : navigator.language.startsWith('pl') ? 'pl' : 'en'
  })
  const [view, setView] = useState<View>('still')
  const [terrain, setTerrain] = useState<'poster' | 'native' | 'adapted'>('poster')
  const [hull, setHull] = useState<'comparison'|'render'|'sketch'|'video'>('comparison')
  const pl = lang === 'pl', t = (polish: string, english: string) => pl ? polish : english
  const label = modelLabel(pl)
  useEffect(() => {
    const initialLang = document.documentElement.lang, initialTitle = document.title
    document.documentElement.lang = lang
    document.title = label + ' · WORLDIFACT Generator'
    return () => { document.documentElement.lang = initialLang; document.title = initialTitle }
  }, [lang, label])
  function chooseLanguage(value: Language) {
    setLang(value)
    const url = new URL(location.href)
    url.searchParams.set('lang', value)
    history.replaceState(history.state, '', url)
  }
  return <main className="lighthouse-study">
    <header className="lh-header"><span className="lh-brand">WORLDIFACT <span>Generator</span></span>
      <div className="lh-lang" aria-label={t('Język', 'Language')} role="group">
        {(['en','pl'] as const).map(value => <button key={value} lang={value} aria-label={value === 'pl' ? 'Polski' : 'English'}
          aria-pressed={lang === value} onClick={() => chooseLanguage(value)}>{value.toUpperCase()}</button>)}
      </div>
    </header>
    <nav className="lh-jumps" aria-label={t('Sekcje studium latarni','Lighthouse study sections')}>
      <a href="#local-generator">{t('Generuj z widoków','Generate from views')}</a>
      <a href="#lh-shape-title">Shap-E</a><a href="#terrain">{t('Teren 32B','32B terrain')}</a>
      <a href="#roblox">Roblox</a><a href="#html-game">{t('Gra HTML','HTML game')}</a><a href="#studio-tools">{t('Narzędzia ChatGPT','ChatGPT tools')}</a>
    </nav>
    <div className="lh-content">
      <div className="lh-intro"><h1>{label}</h1><p>{t('Porównaj opis, obraz, szkic i film tego samego obiektu. Poniżej znajdziesz też pomiary generatora terenu 32B oraz osobny eksport gry.', 'Explore a single object through text, image, sketch and video. Compare the archived 32B terrain results and download a separate game export below.')}</p></div>
      <section className="lh-workbench" aria-label={t('Materiały referencyjne', 'Reference materials')}>
        <div className="lh-object">
          <div className={'lh-stage lh-' + view}>
            {view === 'still' && <img src={inputs+'reference.png'} alt={label} width="900" height="720" />}
            {view === 'sketch' && <img src={inputs+'sketch.png'} alt={t('Rysunek latarni z galerią i domkiem na skale', 'Line drawing of the lighthouse, gallery and cottage on rock')} width="1000" height="800" />}
            {view === 'texture' && <img src={inputs+'plaster.png'} alt={t('Jasny mur z przesuniętymi spoinami', 'Ivory masonry with staggered mortar joints')} width="256" height="256" />}
            {view === 'film' && <video controls playsInline preload="metadata" poster={inputs+'reference.png'} aria-label={t('Niemy film z obrotu kamery wokół latarni', 'Silent camera orbit of the lighthouse')}><source src={inputs+'orbit.mp4'} type="video/mp4" /></video>}
            {view === 'model' && <StaticModel key="reference" path={inputs+'reference.glb'} label={label} lang={lang} />}
          </div>
          <div className="lh-tabs" role="group" aria-label={t('Wybierz materiał', 'Choose reference view')}>{views.map(item =>
            <button type="button" key={item.id} aria-pressed={view === item.id} onClick={() => setView(item.id)}>{item[lang]}</button>)}</div>
          <p aria-live="polite" className="lh-caption">{caption[view][pl ? 0 : 1]}</p>
        </div>
        <aside className="lh-notes"><h2>{t('Materiały wejściowe', 'Input materials')}</h2>
          <p>{t('Biała wieża z dwoma czerwonymi pasami strzeże małej skalistej wyspy. Obok stoi domek latarnika. Tynk, ciemny metal i bazalt mają odrębne powierzchnie.', 'An ivory tower with two vermilion bands overlooks a small rocky island. A keeper’s cottage stands beside it. Plaster, dark metal and basalt have distinct surfaces.')}</p>
          <p className="lh-source">{t('Zestaw referencyjny powstał w Blenderze i Pillow. Pochodzenie latarni jest proceduralne. Wykonanie nowego modelu latarni przez 32B pozostaje niepotwierdzone.', 'This controlled reference was authored in Blender and Pillow. The lighthouse is procedural. A new lighthouse inference by the 32B model remains unverified.')}</p>
          <div className="lh-files">{files.map(([path,p,e,format]) => <a key={path} download href={inputs+path}><span>{t(p,e)}</span><small>{format} ↓</small></a>)}</div>
          <a className="lh-standard" href="/shop">{t('Otwórz generator WORLDIFACT','Open the WORLDIFACT generator')} →</a>
        </aside>
      </section>
      <section className="lh-section" aria-labelledby="local-generator">
        <h2 id="local-generator">{t('Zbuduj model z dwóch widoków','Build a model from two views')}</h2>
        <p>{t('Generator lokalny przecina sylwetki z przodu i z boku oraz próbkuje kolory z obrazów. Użyj pary renderów lub osobno narysowanych rzutów tej samej latarni.', 'The local generator intersects front and side silhouettes and samples their colors. Use the paired renders or the separately drawn elevations of this lighthouse.')}</p>
        <Suspense fallback={<p role="status">{t('Wczytywanie generatora…','Loading generator…')}</p>}><SilhouetteGenerator language={lang} /></Suspense>
        <details className="lh-recording"><summary>{t('Obejrzyj demonstrację w Chromium','Watch the Chromium demonstration')}</summary>
          <video controls playsInline preload="none" aria-label={t('Generowanie z obrysów, pobranie GLB i obrót modelu','Silhouette generation, GLB download and model rotation')} src={base+'/qa/browser-demo.webm'} />
          <p>{t('Nagranie z lokalnego generatora. Dwa rzuty latarni tworzą model, który można pobrać i obrócić.', 'Recorded in the local generator. Two views of the lighthouse produce a model that can be downloaded and rotated.')} <a download href={base+'/qa/browser-demo.webm'}>{t('Pobierz nagranie (WebM)','Download recording (WebM)')} ↓</a></p>
        </details>
        <figure className="lh-comparison">
          {hull === 'comparison' ? <img loading="lazy" src={base+'/qa/blender-comparison.webp'} width="1344" height="506" alt={t('Trzy modele powstałe z renderów, rysunków i filmu po imporcie w Blenderze','Three models built from still renders, drawings and video, then imported in Blender')} /> : <StaticModel key={hull} path={base+'/exports/lighthouse-'+hull+'-hull.glb'} label={label} lang={lang} />}
          <div className="lh-tabs" role="group" aria-label={t('Porównaj gotowe modele z obrysów','Compare exported silhouette models')}>
            {(['comparison','render','sketch','video'] as const).map(key => <button key={key} aria-pressed={hull === key} onClick={() => setHull(key)}>
              {key === 'comparison' ? t('Porównanie eksportów','Export comparison') : key === 'render' ? t('Z renderów','From renders') : key === 'sketch' ? t('Ze szkiców','From sketches') : t('Z filmu','From video')}
            </button>)}
          </div>
          <figcaption>{t('Rzeczywiste eksporty po otwarciu w Blenderze. Wieża zachowuje dwa pasy. Linia brzegu ma ostre krawędzie, a domek łączy się z podstawą.', 'Actual exports opened in Blender. Both bands remain visible. The shoreline is angular and the cottage blends into the base.')} <a href={base+'/qa/blender-inspection.json'} download>{t('Pomiary (JSON)','Inspection data (JSON)')} ↓</a></figcaption>
        </figure>
        <p>{t('Kolory zapisano w wierzchołkach. Wszystkie trzy pliki używają tej samej mapy normalnych 1024 × 1024 px.', 'Color is stored on the vertices. All three files share the same 1024 × 1024 normal map.')}</p>
        <details className="lh-angle-sheet"><summary>{t('Porównaj przód, bok i widok pod kątem','Compare front, side and angled views')}</summary>
          <img loading="lazy" src={base+'/qa/blender-hull-views.webp'} width="975" height="1128" alt={t('Cztery wiersze z modelem referencyjnym oraz wynikami z renderów, rysunków i filmu. Trzy kolumny pokazują te same kąty w Blenderze.', 'Four rows show the authored reference and the render, sketch and video outputs. All three columns use matching Blender camera angles.')} />
          <a href={base+'/qa/blender-hull-views.webp'} download>{t('Pobierz pełne porównanie (WebP)','Download the full comparison (WebP)')} ↓</a>
        </details>
        <details className="lh-map"><summary>{t('Pokaż mapę normalnych','Inspect the normal map')}</summary>
          <img loading="lazy" src={base+'/exports/lighthouse-hull-normal.png'} width="1024" height="1024" alt={t('Mapa drobnych nierówności powierzchni modeli z obrysów','Surface normal map embedded in the exported silhouette meshes')} />
        </details>
        <div className="lh-downloads">
          {[['render',t('GLB z renderów','GLB from renders')],['sketch',t('GLB ze szkiców','GLB from sketches')],['video',t('GLB z filmu','GLB from video')]].map(([key,title]) =>
            <a key={key} href={base+'/exports/lighthouse-'+key+'-hull.glb'} download>{title} ↓</a>)}
          <a download href={base+'/exports/lighthouse-hull-normal.png'}>{t('Mapa normalnych (PNG)','Normal map (PNG)')} ↓</a>
        </div>
      </section>
      <Suspense fallback={<p role="status">{t('Wczytywanie sekcji Shap-E…','Loading Shap-E section…')}</p>}>
        <LighthouseNeuralGenerator language={lang} />
      </Suspense>
      <section className="lh-section" aria-labelledby="neural-comparison">
        <h2 id="neural-comparison">{t('Porównanie wyników Shap-E','Shap-E results compared')}</h2>
        <figure className="lh-comparison">
          <img loading="lazy" src={base+'/qa/shap-e-blender-comparison.webp'} width="1128" height="996" alt={t('Trzy rzędy pokazują wzorzec, wynik tekstowy i wynik obrazowy, każdy z przodu, boku, tyłu i pod kątem.', 'Three rows show the authored reference, text result and image result, each from the front, side, rear and an oblique angle.')} />
          <figcaption>{t('Rzeczywiste modele po otwarciu w Blenderze. Cztery kamery zachowują te same kąty. Wysokości obiektów wyrównano na potrzeby porównania.', 'The actual exported models opened in Blender. Four cameras retain the same angles. Objects are normalized to the same height for comparison.')}</figcaption>
        </figure>
        <p>{t('Z opisu powstał niski stożek z czerwonym czubkiem na szerokim dysku. W wyniku z obrazu widać wieżę, czerwony dach i pasy. Linia brzegu i przybudówka są uproszczone.', 'The text input produced a low cone with a red tip on a wide disk. The image result has a recognizable tower, red roof and bands. The shoreline and adjoining cottage are simplified.')}</p>
        <table><caption>{t('Pokrycie obrysu ze wzorcem (IoU) po wyrównaniu wysokości. Miara dotyczy wyłącznie sylwetki.', 'Silhouette overlap with the reference (IoU) after height normalization. This measures the object outline.')}</caption>
          <thead><tr><th>{t('Wejście','Input')}</th><th>{t('Trójkąty','Triangles')}</th><th>{t('Przód','Front')}</th><th>{t('Bok','Side')}</th></tr></thead>
          <tbody><tr><td>{t('Tekst','Text')}</td><td>15 960</td><td>{t('47,33%','47.33%')}</td><td>{t('49,10%','49.10%')}</td></tr>
          <tr><td>{t('Obraz','Image')}</td><td>36 380</td><td>{t('42,75%','42.75%')}</td><td>{t('33,19%','33.19%')}</td></tr></tbody></table>
        <div className="lh-downloads"><a download href={base+'/qa/shap-e-blender-comparison.webp'}>{t('Pobierz planszę porównawczą (WebP)','Download the comparison sheet (WebP)')} ↓</a>
          <a download href={base+'/qa/shap-e-blender-inspection.json'}>{t('Pobierz pomiary z Blendera (JSON)','Download Blender measurements (JSON)')} ↓</a></div>
      </section>
      <section className="lh-section" aria-labelledby="terrain"><h2 id="terrain">{t('Co odtworzono z wyników 32B', 'What the archived 32B results show')}</h2>
        <p>{t('Dwie siatki Andów odtwarzają archiwalne przewidywania wysokości dla tego samego kadru Sentinel-2. Każda zawiera 16 punktów i 18 trójkątów. Warianty można pobrać i obrócić.', 'Two Andes meshes reconstruct archived elevation predictions for the same Sentinel-2 scene. Each has 16 points and 18 triangles. Download either mesh or rotate it here.')}</p>
        <div className="lh-terrain"><div className="lh-terrain-stage">{terrain === 'poster' ? <img loading="lazy" src={base+'/terrain/comparison.png'} alt={t('Porównanie siatek terenu Andów', 'Comparison of the Andes elevation meshes')} /> :
            <StaticModel key={terrain} path={base+'/terrain/andes-'+terrain+'-32b.glb'} lang={lang} label={t('Teren Andów', 'Andes terrain')} />}</div>
          <div className="lh-tabs" role="group" aria-label={t('Widok terenu', 'Terrain view')}>
            {(['poster','native','adapted'] as const).map(key => <button key={key} aria-pressed={terrain === key} onClick={() => setTerrain(key)}>{key === 'poster' ? t('Porównanie','Comparison') : key === 'native' ? t('Model bazowy','Native model') : t('Po kalibracji','Calibrated')}</button>)}
          </div>
        </div>
        <p><a download href={base+'/terrain/texture.png'}>{t('Mapa koloru tego kadru Sentinel-2','Sentinel-2 scene color map')} ↓</a> · <a download href={base+'/terrain/evidence.json'}>{t('Pomiary i pochodzenie plików (JSON)','Measurements and file provenance (JSON)')} ↓</a></p>
        <table><caption>{t('Błąd wysokości RMSE dla 32 wydzielonych punktów z dwóch lokalizacji. Mniej metrów oznacza lepszy wynik.', 'Elevation RMSE across 32 held-out points from two sites. Fewer meters means lower error.')}</caption>
          <thead><tr><th>{t('Metoda','Method')}</th><th>RMSE</th></tr></thead>
          <tbody><tr><td>{t('Interpolacja dwuliniowa','Bilinear interpolation')}</td><td>15.89 m</td></tr><tr><td>32B</td><td>34.65 m</td></tr><tr><td>{t('32B po kalibracji','32B after calibration')}</td><td>42.43 m</td></tr></tbody></table>
        <p>{t('Osobny przykład historyczny: krzesło R10 z jednego obrazu. Blender odczytał 456 590 trójkątów. W archiwum brakuje identyfikatora zadania.', 'A separate historical example is the R10 chair from one image. Blender read 456,590 triangles. Its scheduler job ID is unavailable.')} <a href="https://worldifact.com/library/pilot-8b-r7/r10-single-meble/core.glb">{t('Oryginalny plik GLB krzesła 32B','Original 32B chair GLB')} ↗</a></p>
        <div className="lh-downloads"><a download href={base+'/terrain/andes-native-32b.glb'}>{t('Pobierz bazowy GLB','Download native GLB')} ↓</a><a download href={base+'/terrain/andes-adapted-32b.glb'}>{t('Pobierz skalibrowany GLB','Download calibrated GLB')} ↓</a></div>
      </section>
      <section className="lh-section lh-export"><div><h2 id="roblox">{t('Wyspa w Roblox Studio', 'Island in Roblox Studio')}</h2>
        <p>{t('Plik miejsca zawiera scenę gry z latarnią. Otwórz pobrany plik RBXLX w Roblox Studio. Strukturę eksportu sprawdzono w Lune. Import w aplikacji Roblox Studio pozostaje otwarty.', 'The place file contains a lighthouse game scene. Open the downloaded RBXLX file in Roblox Studio. The export was checked in Lune. Import in the desktop Roblox Studio application awaits verification.')}</p></div>
        <div className="lh-game-actions"><LighthouseGameExport language={lang} />
          <a download href={base+'/exports/WORLDIFACT-Lighthouse-Island.rbxlx'}>{t('Pobierz sprawdzony eksport gry','Download the verified game export')} · RBXLX ↓</a></div>
      </section>
      <section className="lh-section" aria-labelledby="html-game">
        <h2 id="html-game">{t('Publiczny generator gier HTML','Public HTML game generator')}</h2>
        <LighthouseHtmlGame language={lang} />
        <p><a download href={base+'/lighthouse-crystals-fixed.html'}>{t('Pobierz sprawdzoną grę z pięcioma kryształami (HTML)','Download the verified five-crystal game (HTML)')} ↓</a></p>
        <p>{t('Archiwalny wynik pochodzi z publicznego generatora /world. Polecenie dotyczyło pięciu kryształów, a wynik zawiera osiem.', 'The archived example comes from the public /world generator. The prompt requested five crystals and the result contains eight.')} <a download href={base+'/public-world-crystals.html'}>{t('Pobierz archiwalną grę z kryształami (HTML)','Download the archived crystal game (HTML)')} ↓</a></p>
      </section>
      <section className="lh-section"><h2 id="studio-tools">{t('Narzędzia pilota WORLDIFACT Studio','WORLDIFACT Studio pilot tools')}</h2>
        <p>{t('Zatwierdzony uczestnik pilota może zamawiać próbki proceduralne. Cztery narzędzia mają osobny zakres od archiwalnego modelu terenu 32B.', 'The pilot is designed for approved participants to request procedural samples. Its four tools run separately from the archived 32B terrain model.')}</p>
        <dl className="lh-tools">{[
          ['create_model', t('Bryła lub wieża GLB','GLB solid or tower')],
          ['create_world', t('Teren GLB z zadanym ziarnem','GLB terrain from a seed')],
          ['create_game', t('Gra HTML z pięcioma punktami','Five-checkpoint HTML game')],
          ['create_icon', t('Animowana ikona PNG','Animated PNG icon')]
        ].map(([name, desc]) => <div key={name}><dt><code>{name}</code></dt><dd>{desc}</dd></div>)}</dl>
        <a download href={base+'/five-checkpoints.html'}>{t('Pobierz proceduralną grę Studio z pięcioma punktami (HTML)','Download the five-checkpoint Studio game (HTML)')} ↓</a>
      </section>
    </div>
  </main>
}
