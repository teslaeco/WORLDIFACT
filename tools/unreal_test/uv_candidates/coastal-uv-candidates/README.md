# Kandydaty poprawki UV — latarnia i lornetka

Status: **candidate_pending_visual_and_engine_review**. Pliki nie zastępują publikacji ani oryginalnych modeli. Nie były importowane do Unreal.

Naprawa dotyczy zapadniętych UV na płaskich powierzchniach napisów: 1966 trójkątów `Plaque inscription` latarni oraz 2054 trójkątów `Coin text`, `Time label` i `Operator panel` lornetki. Zastosowano wspólną projekcję lokalnego X/Z na frontach/tyłach każdej litery i tile 0,1 jednostki modelu. Jest to autorskie mapowanie mikrodetalu, bez deklarowania skanowanej lub certyfikowanej skali materiału.

Zdrowe narożniki UV zachowano dokładnie. Niezbędne szwy wymagają nowych indeksowanych wierzchołków atrybutów, lecz uporządkowane narożniki wszystkich pozostałych atrybutów (w tym POSITION/NORMAL) oraz materiałów są identyczne bajtowo. Nie zmieniono liczby trójkątów, ich kształtów, transformacji obiektów, materiałów, samplerów ani zakodowanych obrazów. Wszystkie źródłowe GLB i BLEND pozostały nietknięte. Dokładne dowody są w plikach `*-proof.json`.

Pozostało 22 trójkąty bevel w `Cube.139` latarni i 26 w `Cube.144` lornetki ze śladową powierzchnią: ich wysokości lokalne wynoszą odpowiednio około 4,66–5,59 × 10⁻⁹ i 9,31 × 10⁻¹⁰ jednostki. To matematycznie niezerowe resztki powierzchni. Zachowano je, aby nie zmieniać geometrii i zdrowych UV sąsiadów; nie są dowodem widocznego braku wzoru kamienia. Audyt nadal jawnie zgłasza te 48 przypadków. Nie usunięto żadnej ściany.

Źródła i kandydaci nie mają TANGENT. Importer ma wygenerować bazę styczną z nowych UV i zachowanych normalnych. Kod zatrzyma się, jeśli przyszłe źródło będzie miało tangenty, zamiast skopiować nieaktualne wartości.

Pliki BLEND kandydatów są edytowalnymi kopiami zaimportowanych GLB, z osadzonymi obrazami i zestawem do oświetlenia porównawczego. Nie są zastępstwem oryginalnej sceny proceduralnej. Osiem PNG obejmuje dwie pary przed/po na każdy model, z dokładnie tą samą kamerą, światłem, rozdzielczością 1200×800 i ziarnem renderera Cycles CPU. Raport obrazu wskazuje konkretne SHA użytego GLB.

Źródła publiczne:

- https://worldifact.com/test-unreal-worldifact/models/lighthouse/lighthouse.glb
- https://worldifact.com/test-unreal-worldifact/models/viewing-binoculars/viewing-binoculars.glb

Pochodzenie geometrii i materiałów: modele WORLDIFACT opracowane wcześniej z referencji wybrzeża; nowe UV opracowane w tej sesji. Bez nowych tekstur, materiałów, licencji zewnętrznych lub prywatnych kadrów w tej paczce. Nie ustanawia się nowej licencji na oryginalne materiały.

Odtworzenie wymaga `audit_glb_assets.py` (NumPy/Pillow), pierwotnych GLB zgodnych z hashami i `collapsed-uv-details.json` z audytu. `repair_coastal_uv.py` tworzy wyłącznie nowe pliki poza katalogiem publikacji; nigdy nie nadpisuje kandydata. `render_comparisons.py` wymaga Blender 4.3.2, CPU, uruchomienia przez wspólny `flock /tmp/worldifact-uv-render.lock` oraz dwóch wątków. Przed ponownym renderem należy wybrać nowy katalog wyników — poprzednie obrazy nie są nadpisywane.
