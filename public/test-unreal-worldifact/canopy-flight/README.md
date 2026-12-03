# WORLDIFACT · Lot nad doliną

Otwórz `/test-unreal-worldifact/canopy-flight/` i wybierz **Wczytaj próbę 3D**. Lewa gałka pada lub strzałki sterują lotem. Prawa gałka obraca kamerę zewnętrzną, triggery regulują gaz, B rozpoczyna wspomagane lądowanie, Y zmienia kamerę, a Start przełącza pauzę.

Skrzydło ma 11,25 m rozpiętości, 42 komory, 43 wewnętrzne żebra ze 123 otworami oraz 96 punktów podwieszenia. Master zawiera 191 666 trójkątów, 15 materiałów i 4214 geometrycznych odcinków ściegu. Dwie wbudowane tekstury wyznaczają normalne i chropowatość nylonu. Cztery odgałęzienia linek na stronę różnią się kolorami i przebiegiem. Kaskady schodzą do taśm, maillonów i karabinków. Środki pętli sterowniczych wynikają z położenia stawów dłoni w istniejącym modelu siedzącego pilota.

Napęd ma czerwony podwójny kosz, silnik żebrowany, laminowane śmigło i siatkę ochronną. Śmigło obraca się wokół osi piasty, reaguje na gaz i zatrzymuje się podczas pauzy. W locie pilot, napęd i uprząż dziedziczą jeden transform. Sterowanie deformuje odpowiednią stronę krawędzi spływu i górne partie kaskad. Mechanika jest wizualną symulacją gry. Referencja chmur to sferyczna fotografia HDR 4096 × 2048. Silnik dobiera wersję obrazu do urządzenia. Źródłem światła kierunkowego jest kierunek wyprowadzony z najjaśniejszych fragmentów nieba.

## Pliki

- `models/ram-air-canopy/` zawiera edytowalny Blender, GLB oraz dwie mapy tekstur.
- `renders/ram-air-canopy/` obejmuje sześć rzutów głównych, cztery przekątne i dwa zbliżenia z finalnego GLB.
- `sky/` zawiera HDR fotografii, panoramy JPG, pochodzenie i sumy kontrolne. Za ekspozycję odpowiada AgX.
- `runtime/` zawiera klienta Three.js, mechanikę lotu i testy sterowania. Wspólne zależności pochodzą z istniejącej strony WORLDIFACT. `source/` zawiera reprodukowalne skrypty budowy, renderowania i kontroli.
- `evidence/` zawiera rzeczywiste pomiary geometrii, metadane renderów i wyniki wykonanych testów. `assets.json` opisuje wpis galerii.

## Pochodzenie i zakres

Model paralotni, mapy tkaniny i kod odkształceń wykonano dla WORLDIFACT. Modele pilota i napędu oraz roślinność i otoczenie są ładowane z istniejących publicznych ścieżek WORLDIFACT. Pilot MakeHuman / MPFB ma 53 stawy i stanowi rekonstrukcję ogólnych proporcji, a jego pozycja siedząca pochodzi z wcześniejszej pracy. Nie powstał nowy skan twarzy. Standaryzowane mapowanie kontrolera przechodzi testy programowe. Fizyczny pad, import do edytora Unreal, wolumetryczna pogoda i zgodność z rzeczywistą aerodynamiką pozostają do osobnego sprawdzenia.

Fotografia nieba **Kloppenheim 01 (Pure Sky)** pochodzi z Poly Haven (oryginał Greg Zaal, obróbka nieba Jarod Guest), CC0. [Fotografia](https://polyhaven.com/a/kloppenheim_01_puresky) · [Licencja](https://polyhaven.com/license).
