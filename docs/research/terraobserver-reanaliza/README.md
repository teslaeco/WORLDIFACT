# TerraObserver — ile czasu rzeczywiście pozostawało przed obrywem Langtang Lirung?

**Nie potwierdzono zdolności ostrzegania z wyprzedzeniem 7 dni, 48 godzin ani 24 godzin.** W każdym z trzech punktów brakowało zwalidowanego wyniku o podwyższonym ryzyku dla zbocza. Nie przypisujemy systemowi czasu wyprzedzenia. Zdarzenie jest jednym przypadkiem odłożonym do testu. Trzy odczyty tego samego przypadku nie dają trzech niezależnych prób. Badanie kontynuuje [pierwszy zapis WORLDIFACT](../terraobserver-civil-protection.md) i [archiwum TerraObserver](https://github.com/Terraforming-Planet/Polar-Sun-Moon-Analysis).

## Zegar decyzji

Przyjęty znacznik referencyjny to 26 sierpnia 2026, 02:52:10 UTC. Gdyby początek fizycznej destabilizacji nastąpił wcześniej, rzeczywiste wyprzedzenie względem tego początku byłoby krótsze. Dla każdego wejścia liczy się najpóźniejsza publikacja potrzebnych składowych, następnie czas pobrania, obliczeń, kontroli jakości i zatwierdzenia. Wyprzedzenie to różnica między początkiem a gotowością wyniku. W dokumentacji brakuje historycznych znaczników zakończenia tych operacji.

| Granica UTC | Co rzeczywiście było dostępne | Co dało się rozstrzygnąć |
|---|---|---|
| 19 VIII 02:52:10, 7 dni | SLC z 19 VIII opublikowano o 02:33:29. Do granicy pozostawało 18 min 41 s. Dostępne były też wcześniejsze sceny. | Brak ukończonej analizy pary, kontroli geometrii i walidacji w tym czasie. |
| 24 VIII 02:52:10, 48 h | SLC z 24 VIII zarejestrowano o 00:18:44. Katalog podaje publikację o 04:25:33. | Plik dotarł ponad 93 min po granicy. Wcześniejsze sceny nie dały potwierdzonego wskazania. |
| 25 VIII 02:52:10, 24 h | Ta sama scena była już opublikowana. Do granicy od publikacji pozostawało 22 h 26 min 37 s. | Potencjalny czas na obliczenia. Nie znaleziono gotowej mapy i wskazania, które przeszły w tym czasie walidację. |

Dokładne identyfikatory czterech publicznych scen SLC, czasy akwizycji i publikacji są w [odpowiedzi katalogu](slc-wyniki.json). Opublikowany po zdarzeniu pomiar ICIMOD sięga ok. 40 cm w linii widzenia radaru w okresie 7 VII–24 VIII. Ruch ten dotyczy dłuższego przedziału niż dwa ostatnie dni. Sam przelot nie mierzy przyspieszenia ani czasu pozostałego do obrywu. [Synteza ICIMOD](https://lib.icimod.org/records/qdvc1-tc123)

Niezależnie sprawdzono opis produktu `shirzaei_langtang_los_20260108_20260819`. Wtórna adnotacja dla okresu 8 I–19 VIII wskazuje około −6 do −4 mm/miesiąc w linii widzenia. Udokumentowana mapa referencyjna jest obrazem JPEG z 2 IX. Autorzy skorygowali położenie kadru o ok. 14 km. Brakuje rastra źródłowego i danych o ukończeniu przetwarzania przed terminami badania. Pomiar ICIMOD z innym okresem, geometrią i skalą pozostaje osobnym wynikiem. [Metadane i ograniczenia produktu](https://github.com/petermingjing/gyirong-grl-open-research/blob/f57500a871f4fd24b10c6e5a5627e2c127011d6e/data/insar_aoi_validation.json)

## Hipoteza regionalna i mechanizmy miejscowe

**Tło tektoniczne.** Kolizja płyt i uskok Main Himalayan Thrust mają potwierdzenie w katalogach sejsmicznych i geodezji. W 2015 r. modele GPS i InSAR odtworzyły pęknięcie o wymiarach ok. 150 × 60 km. Tamto silne trzęsienie wywołało lawinę w rejonie Langtang. Mechanizm sejsmicznego wyzwolenia jest więc fizycznie uzasadnioną hipotezą. [Badanie USGS](https://pubs.usgs.gov/publication/70175400) · [rekonstrukcja USGS](https://www.usgs.gov/programs/landslide-hazards/science/2026-nepal-debris-avalanche-and-flash-flood)

**Test regionalny.** Prostokąt 27–31°N, 82–87°E obejmuje TEST 015 i zbocze. USGS zwrócił 664 rekordy przy progu M≥4 w okresie od 26 VIII 1996 do sekundy poprzedzającej znacznik odniesienia. W roku 2015 przypada 291 rekordów, a od początku 2026 r. sześć. W ostatnich 7 dniach, 48 h i 24 h było po zero rekordów spełniających ten filtr. ISC dla ostatniego tygodnia zwrócił HTTP 204. Przy żądanym progu 5 w długim zapytaniu ISC znalazło się 71 wierszy zdarzeń. Katalog może dobrać zdarzenie według jednej oceny magnitudy i wypisać inną ocenę preferowaną. Kompletność i opóźnienia zależą od sieci. Zapisu obu katalogów nie sumujemy. [USGS i identyfikatory 2026](comcat-wyniki.json) · [rekordy ISC](isc-rekordy.json)

Dodatkowo policzono zdarzenia wokół obu punktów w obrębie powyższego prostokąta. W promieniach 50, 100 i 200 km dla TEST 015 uzyskano kolejno 31, 123 i 173 rekordy w długim okresie, dla Langtang 53, 332 i 459. W 2026 r. do czasu odcięcia odpowiednio 0, 0 i 5 oraz 0, 0 i 1. Zewnętrzne koła częściowo wychodzą poza prostokąt, zatem wyniki 200 km obejmują jego część wspólną z kołem. [Wyniki dla wszystkich horyzontów](promienie.json)

**Kandydat na wyzwalacz.** Zdarzenie M4,3 z 18 VIII o 19:59 UTC leżało ok. 117,5 km od TEST 015 i 257,6 km od zbocza. Najwcześniejsza zachowana wersja produktu origin/phase-data odnaleziona przez zapytanie USGS pochodzi z 30 VIII. Wcześniejsza dystrybucja innym kanałem pozostaje nieudokumentowana w tym teście. Brakuje zgodnego czasowo zjawiska na zboczu i pomiaru amplitudy docierającej do niego z tego źródła. [Rekord us6000tn6q](https://earthquake.usgs.gov/earthquakes/eventpage/us6000tn6q)

**Transmisja.** Jako kontrolę historyczną przeliczono tygodniowe mediany GNSS 18–24 IV oraz 26 IV–2 V 2015 w układzie IGS20 (7+7 epok dla trzech stacji). Zmiany wschód/północ/góra wynoszą w metrach: CHLM −0,221/−1,396/−0,582, KKN4 −0,445/−1,832/+1,267, SYBC −0,004/−0,017/−0,010. Dla LMJG brak epok w obu oknach. Surowa różnica tygodniowa zawiera ruch współsejsmiczny, możliwą deformację późniejszą i błędy rozwiązania. Pokazuje także, jak różny może być ruch poszczególnych stacji podczas dużego zdarzenia. [Dane, wektory i skróty plików](gnss-porownanie.json). W czterech odczytanych publicznych szeregach GNSS ostatnie epoki przypadają na lata 2019–2021. Nie można z nich zestawić wektorów przemieszczeń z sierpnia 2026. InSAR na lokalnym zboczu nie odtwarza automatycznie przestrzennej drogi transmisji naprężeń między TEST 015 a Langtang. Nie ustalono ciągłego pola deformacji, jego kierunku ani opóźnienia. Hipoteza regionalna pozostaje nierozstrzygnięta po sprawdzeniu katalogów, geodezji i chronologii. [Cztery szeregi UNR](gnss.csv)

**Woda, topnienie i warunki skały.** Przeanalizowano regionalne dobowe pola NASA POWER/MERRA-2. Dla 7 dni kończących się 18 VIII średnia temperatura na wysokości modelowej 2 m wyniosła 6,55°C, suma opadów 45,59 mm. Mediany tych samych dni z 30 wcześniejszych lat wyniosły 6,10°C i 31,99 mm. Dla 22–23 VIII uzyskano 5,96°C i 18,44 mm wobec 5,50°C i 7,61 mm; dla 24 VIII 7,01°C i 1,39 mm wobec 5,60°C i 2,51 mm. Daty dób są w lokalnym czasie słonecznym produktu. To retrospektywne warunki komórki modelu. Brak historycznego potwierdzenia czasu publikacji tej wersji. Temperatura powietrza, ilość wody w szczelinach, stan zmarzliny i ciśnienie porowe to różne wielkości. Dla trzech ostatnich brak bezpośredniego pomiaru. W 236 dniach do 24 VIII regionalna średnia wyniosła −1,27°C, a suma opadów 559,48 mm, wobec median −2,23°C i 517,10 mm dla 29 poprzednich lat. [Podsumowanie roku](pogoda-rok.json). Dane dopuszczają mechanizm osłabienia spękanej skały przez wodę lub odmarzanie, lecz nie rozstrzygają przyczyny obrywu. [Zapytanie i wyniki](pogoda-wyniki.json)

## Czy przybyło ciężaru śniegu?

Z plików operacyjnych NOAA GFS pobrano warstwę WEASD w kg/m². Siatka 0,25°, środek komórki 28,25°N, 85,50°E. Analizy z 12, 18, 23, 24 i 25 VIII o 00 UTC miały po 0 kg/m² w tej komórce. Znaczniki obiektów archiwalnych wynoszą ok. 03:35 UTC. Dlatego w każdym z trzech punktów oceny użyto pliku z wcześniejszego dnia (18, 23 lub 24 VIII). W analizowanych próbkach przyrost wyniósł zero. W kontroli sezonowej rok wcześniej było odpowiednio 0,408, 0,408, 0,352, 0,368 i 0,304 kg/m². Ta sama komórka obejmuje duże różnice wysokości i ekspozycji. Model nie rozdziela ściany, nawisu ani lokalnego transportu śniegu przez wiatr. Wartość zerowa nie rozstrzyga, ile śniegu było na zboczu. Brak kwalifikującej się lokalnej pary równoczesnych pomiarów SWE i przemieszczenia, więc nie wyliczono korelacji. [Wyniki 2026](swe-wyniki.csv) · [kontrola 2025 i czasy archiwizacji](swe-kontrola-2025.json)

Dla warstwy grubości **1,00 m** każdy zakres gęstości w kg/m³ daje liczbowo taki sam zakres masy w kg/m². Przykładowe przedziały fizyczne poniżej nie są przedziałami ufności dla Langtang. Przy niepewnej grubości od h₁ do h₂ i dodatnich gęstościach skraje masy na jednostkę powierzchni wynoszą ρ₁h₁ oraz ρ₂h₂. [Zestawienie wartości referencyjnych](https://www.sciencedirect.com/topics/earth-and-planetary-sciences/snowpack)

| Materiał | Masa 1 m warstwy, kg/m² |
|---|---:|
| Świeży, suchy śnieg przy bezwietrznej pogodzie | 50–70 |
| Świeży wilgotny | 100–200 |
| Osiadły | 200–300 |
| Ubity wiatrem | 350–400 |
| Mokry | 350–500 |
| Firn | 500–830 |
| Lód lodowcowy | 850–917 |

Przy **100 mm SWE** każdy materiał zawiera 100 kg/m² w przeliczeniu na wodę, co odpowiada pionowemu obciążeniu ok. 0,981 kPa na poziomą powierzchnię. Zagęszczanie i ponowne zamarzanie w zamkniętym bilansie zmieniają grubość i rozkład materiału przy zachowanej masie. Dopływ, odpływ i transport przez wiatr mogą ten bilans zmienić. Działanie wody w szczelinach i zmiana wytrzymałości skały wymagają własnych pomiarów.

| Źródła klasyfikacji pokrywy | Ustalono | Klasa na konkretnym zboczu |
|---|---|---|
| Samo zobrazowanie | Zmiany odbicia i zasięgu widocznej pokrywy. Cień, chmury i geometria ograniczają interpretację. | Nieustalone gęstość, grubość i udział firnu. |
| Same pomiary i modele | Regionalny SWE i warunki meteorologiczne. Brak lokalnego profilu pokrywy. | Nieustalone. |
| Dane, obrazy i nagrania | Nie odnaleziono przed granicami nagrania zbocza z potwierdzoną datą, miejscem, kierunkiem i dostępnością. Filmy przepływu w dolinie mogą dokumentować przebieg po inicjacji. | Nieustalone. Brak niezależnych etykiet do porównania trafności trzech wariantów. |

## Próba obciążenia śniegiem w trzech horyzontach

Zdefiniowano prostą regułę porównawczą: dodatni przyrost regionalnego SWE w ciągu siedmiu dni. W każdym punkcie użyto dwóch wcześniej opublikowanych pól. Do późniejszego czasu archiwizacji dodano sumę rzeczywistych czasów pobrania i dekodowania obu próbek w tym odtworzeniu. To oszacowanie technicznej gotowości przy natychmiastowym rozpoczęciu pobierania, bez potwierdzenia, że historycznie wykonano obliczenie lub zatwierdzono sygnał. Nie używano danych z czasu samego obrywu.

| Próba | 7 dni | 48 h | 24 h |
|---|---:|---:|---:|
| Langtang 2026, zmiana SWE w kg/m² | 0 | 0 | 0 |
| Ten sam punkt i daty rok wcześniej, kg/m² | +0,064 | +0,064 | +0,024 |
| Blatten 2025, odłożony przypadek alpejski, kg/m² | +0,896 | −0,144 | −0,720 |
| Blatten, terminy kontrolne rok wcześniej, kg/m² | +0,944 | −0,624 | −0,984 |

W Langtang reguła przeoczyła zdarzenie w każdym horyzoncie, a w każdym odpowiadającym oknie kontrolnym dała wskazanie. W dwóch przypadkach rozwojowych (Marmolada 2022 i Fluchthorn 2023) nie wskazała żadnego zdarzenia. W Blatten wynik dodatni na 7 dni wystąpił zarówno w roku katastrofy, jak i w kontroli. Dla 48 i 24 h było po jednym przeoczeniu i po jednym prawidłowym odrzuceniu względem etykiety rocznej. Zmiana przykładowej granicy na +1 kg/m² usuwa wszystkie wskazania z powyższej tabeli. We wszystkich 24 wierszach z czterech miejsc i dwóch lat odczytano oba wejścia. Kontrole roczne dotyczą braku tego konkretnego dużego obrywu i nie poświadczają geotechnicznej stabilności. Trzy horyzonty dla tego samego obiektu są zależne. GFS opisuje komórki regionalne, a same małe różnice nie ustalają ani ciężaru pokrywy na ścianie, ani udziału topnienia. Dla Langtang oszacowany czas odczytu i dekodowania pojedynczej próbki wyniósł 5,9–7,4 s. Bez kwalifikowanego wskazania brak empirycznego czasu wyprzedzenia. [Próby alpejskie i okresy kontrolne](gfs-alpy.json) · [odłożony Langtang](gfs-langtang.json) · [Marmolada](https://doi.org/10.1029/2025GL121279) · [Fluchthorn](https://playgroundearth.de/pages/eseis_events.html) · [Blatten](https://www.nature.com/articles/s43247-025-02994-8)

Dla Marmolady naukowcy wykorzystali m.in. filmy ratowników z 25 VI oraz nagranie z 2 VII. Jest to przykład możliwego zestawienia zapisu wideo z informacjami o temperaturze i spękaniach. Czas rejestracji nie określa dostępności dla TerraObserver. Materiał z innego lodowca nie dostarcza etykiet śniegu na Langtang. [Badanie wraz z opisem nagrań](https://doi.org/10.1029/2025GL121279)

## Kontrole i uczenie

W publicznej tabeli Ming i Du pięć porównawczych lodowców nie było źródłem tej lawiny. Dla jawnej reguły demonstracyjnej „spadek albedo od 15 VI do 12 VIII co najmniej 0,15” wskazanie uzyskują **3 z 5** kontroli (60%) oraz poligon źródłowy. Przy 0,20 wskazanie uzyskuje **1 z 5** kontroli (20%), a poligon lodowca źródłowego o spadku 0,183 zostaje pominięty. Inny obrys, obejmujący miejsce oderwania, daje spadek 0,235. To pięć obiektów, wszystkie z dwiema wartościami, bez dowodu stałej stabilności geotechnicznej. Wybór obrysu i progu zmienia wynik. Retrospektywna tabela ukazała się we wrześniu, a progi służą ilustracji swoistości. Nie zaliczono żadnego trafienia do wyniku głównego. Inne badanie wykorzystało 80 pól o podobnej rzeźbie i kontrolę sezonu 2025. Zmiana amplitudy radaru miała wyjaśnienie sezonowe. [Tabela źródłowa i kod autorów](https://zenodo.org/records/22717809) · [dane kontrolne](kontrole-albedo.csv) · [analiza amplitudy](https://doi.org/10.31223/X59N5N)

Zbudowano pomocniczy zbiór **3287 rzeczywistych dni z Bhutanu** na podstawie NASA Global Landslide Catalog. Langtang i cały Nepal wyłączono z uczenia i strojenia. Dzień bez zgłoszenia jest słabą kontrolą, a nie potwierdzeniem stabilności zboczy. W latach 2007–2012 było 17 dni ze zgłoszeniem na 2192 dni. Reguła najwyższej częstości miesięcznej wybrała wrzesień, używając wyłącznie części uczącej. W latach 2013–2015 eksport katalogu nie zawierał zgłoszeń dla Bhutanu. Wśród 1095 dni kontrolnych reguła wskazała 90 (8,22%), bez wskazania pozostało 1005. Względem etykiet eksportu TP=0 i FN=0; przy zerowym mianowniku nie da się oszacować czułości ani empirycznego wyprzedzenia. Pokrycie etykiet terenowych dla dni ujemnych jest nieznane. Brakuje w tym zbiorze lokalnych wejść z historycznym czasem gotowości we wszystkich trzech horyzontach. To ograniczenie raportowania katastrof oraz skali krajowej uniemożliwia użycie tego testu do oceny czasowego ostrzegania poszczególnych zboczy. [Dni, podział i identyfikatory](bhutan-dni.csv) · [wynik i skrót eksportu](bhutan-zbior.json) · [NASA GLC](https://catalog.data.gov/dataset/global-landslide-catalog-export) · [Kirschbaum i in. 2010](https://doi.org/10.1007/s11069-009-9401-4) · [Kirschbaum i in. 2015](https://doi.org/10.1016/j.geomorph.2015.03.016)

Osobno utworzono 65 740 rekordów komórka–dzień dla zachodniej części Himalajów w Indiach (20 stałych komórek 1°, 29–33°N, 76–81°E). Część ucząca 2007–2012 liczyła 43 840 rekordów i 146 komórkodni ze zgłoszeniem. Wydzielony test 2013–2015 liczył 21 900 rekordów i 113 komórkodni ze zgłoszeniem. Prosta reguła uczona wyłącznie na kalendarzu wskazała sierpień. Wynik: 29 trafień, **84 przeoczenia z 113**, **1831 fałszywych wskazań na 21 787 komórkodni bez zgłoszenia** (8,40%) i 19 956 poprawnych odrzuceń. Wskazanie miesiąca jest dostępne dla każdej daty z dowolnym z trzech horyzontów, a liczby są identyczne. Brakuje godzin inicjacji i detekcji, więc nie ma obserwowanego wyprzedzenia. Metoda nie lokalizuje konkretnego zbocza. Zbiór jest zapisany bezstratnie jako wykaz komórek, pełny kalendarz i lista dodatnich dni z identyfikatorami. `python indie-kalendarz.py --csv` eksportuje wszystkie rekordy. [Zbiór i metryki](indie-zbior.json) · [kod](indie-kalendarz.py)

**H100.** Nie uruchomiono poda. W tej sesji brak aktywnego konektora RunPod, programu runpodctl, zmiennej RUNPOD_API_KEY i standardowego pliku konfiguracji użytkownika. Brakuje również kwalifikującego się zbioru cech zboczowych ze znacznikami dostępności. Nowy czas GPU 0 min, koszt zleconych operacji RunPod 0 USD.

## Wykrycie po inicjacji — osobny cel ochrony ludności

Sieć sejsmiczna może wykryć trzęsienie po rozpoczęciu pękania. Dla dalszej miejscowości ewentualny czas działania to różnica między nadejściem szkodliwego drżenia a doręczeniem i zatwierdzeniem informacji. Blisko źródła może zabraknąć czasu. Czujnik ciśnienia DART rejestruje przejście powstałej już fali tsunami; czas dla konkretnego wybrzeża zależy od jej propagacji, telemetrii i decyzji człowieka. W obu przypadkach potrzebne są niezależne pomiary opóźnień dla odbiorcy. Dla Gyirong istnieje opis kadru CCTV z 26 VIII, około 463 s po czasie źródłowym. Pokazuje dotarcie spływu do doliny. Nie potwierdzono kąta widzenia na ścianę źródłową. Oficjalny czas nadania SMS w rekonstrukcji to 09:16 czasu Nepalu. Czas odbioru przez mieszkańców pozostaje nieznany. [Chronologia i ograniczenia źródeł](https://www.mdpi.com/2076-3263/16/12/508). Sygnał sejsmiczny obrywu Langtang, fotografie szkód i zapisy fali w dolinie są wyłącznie materiałem weryfikacyjnym. Badanie nie dostarczyło pomiaru czasu ostrzeżenia w żadnej miejscowości. Każde przyszłe użycie operacyjne wymaga zatwierdzenia przez człowieka. [USGS ShakeAlert](https://www.usgs.gov/media/images/shakealert-steps) · [NOAA DART](https://www.ndbc.noaa.gov/dart/system.shtml)


W ocenie działającego systemu ShakeAlert w latach 2019–2023 autorzy znaleźli 95 rozwiązań z oszacowaną magnitudą co najmniej 4,5. Z tego 94 odpowiadały rzeczywistym trzęsieniom. Cztery katalogowe zdarzenia M≥4,5 na obrzeżach sieci nie uzyskały rozwiązania. Są to wyniki sieci amerykańskiej. [Ewaluacja USGS](https://pubs.usgs.gov/publication/70263400)

**Próba czujnika tsunami.** W danych NOAA z Tōhoku z 11 III 2011 przeanalizowano resztę poziomu wody po usunięciu modelu pływu na stacji DART 21418. W ciągu dwóch godzin po początku trzęsienia było 131 poprawnych znaczników. Trzy próbki minutowe o bezwzględnej reszcie co najmniej 0,5 m, począwszy od 06:17 UTC, potwierdzają przekroczenie o 06:19 UTC, czyli **32 min 37 s po początku trzęsienia**. Wartość o 06:19 wyniosła +1,853 m. To demonstracja na archiwalnym produkcie z dopasowanym pływem. Nie odtworzono czasu oryginalnego komunikatu DART ani dotarcia do odbiorcy. W analogicznym dwugodzinnym oknie poprzedniego dnia dostępnych było tylko osiem próbek z częstotliwością co 15 min. Wszystkie pozostawały poniżej 0,5 m, lecz nie można na nich ocenić reguły trzech kolejnych minut. Ograniczenie rozdzielczości czasu pozostaje oznaczone jako brak danych. [Archiwum NOAA](https://www.ngdc.noaa.gov/hazard/dart/2011honshu_dart.html) · [wyniki](dart-wyniki.json)

## Panieńskie Bagno, kadr 500 × 500 m

Badanie dotyczy środka 53,594595°N, 19,000140°E i 25 ha kadru. Dla historycznej rekonstrukcji odczytano **73 natywne obrazy** z archiwum TEST 001 w latach 1990–2026: 37 wiosen i 36 jesieni. Dla jesieni 2026 manifest tej wersji wpisuje brak sceny. Nie podstawiono obrazu z sierpnia. Daty spoza preferowanego miesiąca są rozpoznawalne po datach akwizycji. Wartość delta_DN opisuje różnicę median jasności RGB między kołem o promieniu 70 m i pierścieniem 120–200 m wokół poprawionego środka. Piksele mają rozdzielczość zależną od sensora, a obrazy własne rozciągnięcia barw. Ten wynik pozwala odtworzyć kontrast wewnątrz poszczególnych zdjęć. Nie przeliczamy go na wodę. Historyczny obrys widocznej wody ok. 1,77 ha pozostaje wynikiem wcześniejszej metody. [Chronologia z identyfikatorami i SHA-256](chronologia-obrazy.json) · [kod](obrazy.py)

Niezależny pomiar na arkuszach obejmuje **34 rastry GUGiK z 13 roczników** (2001–2023). Odczytano pasmo 1 osobno na każdym arkuszu i zarejestrowano liczby próbek oraz mediany dla centrum i pierścienia. Arkusze częściowo obejmują te same miejsca; RGB, CIR i obrazu czarno-białego nie uśredniano między sobą. W archiwalnym porównaniu z 7 IV 2020 i 21 V 2023 korony oraz cienie zasłaniają dno. Styczniowa data katalogowa dla starszych roczników nie potwierdza zimowego zdjęcia. Zakrytej powierzchni nie oznaczano jako ląd. [Identyfikatory i bezpośrednie pliki GUGiK](gugik-arkusze.json) · [wyniki dla arkuszy](gugik-wyniki.json) · [ortofotomapy GUGiK](https://www.geoportal.gov.pl/pl/dane/ortofotomapa-orto/)

Inwentarz Landsat Collection 2 Level-2 dla prostokąta obejmującego kadr zwrócił 2605 unikalnych scen z lat 1984–2026, na trzech stronach odpowiedzi. To szerszy zbiór niż opublikowany sezonowy wybór TEST 001. [Liczebność według lat i suma kontrolna identyfikatorów](landsat-inwentarz.json)


## Materiał do odtworzenia i jakość danych

Dla projektu zliczenia Landsat podstawową jednostką jest scena i dzień akwizycji. Używamy bitów QA_PIXEL 0–5 do wyłączenia braków, rozszerzonej maski chmur, chmur, cienia, śniegu i, tam gdzie dotyczy, cirrusów. Bit 7 oznacza wodę według klasyfikatora USGS. Przeliczenie pola na wspólnym kadrze EPSG:2180 wykorzystuje siatkę 50 × 50 po 10 m, z próbkowaniem najbliższego sąsiada. Dane Landsat zachowują natywną rozdzielczość około 30 m. Zduplikowane przeloty w danym dniu rozstrzyga największa powierzchnia ważna, dalej identyfikator. Tabele zawierają próg 90% i kontrolnie 75%, liczbę dostępnych dni, dni z wykryciem, medianę oraz maksimum powierzchni z flagą. Dla sezonów meteorologicznych grudzień przypada na zimę następnego roku. Krańce szeregu obejmują niepełne sezony. [Definicje QA USGS](https://www.usgs.gov/landsat-missions/landsat-collection-2-quality-assessment-bands) · [znane ograniczenia](https://www.usgs.gov/landsat-missions/landsat-collection-2-known-issues)

**Niepewność powierzchni.** W pojedynczej scenie z W hektarami flagi i U hektarami zamaskowanymi przez QA sama luka obserwacyjna daje zakres W do W+U dla powierzchni z potencjalną flagą. To zakres warunkowy względem klasyfikatora. Cień od drzew, korony, mieszane piksele i błąd geolokalizacji mogą ukrywać wodę również w części uznanej przez QA za ważną. Dla dokładnej fizycznej powierzchni stawu nie ustaliliśmy niezależnego przedziału ufności ani dla niej, ani dla różnicy między dekadami. W kolumnach liczbowych zero oznacza brak flagi na obserwowanej części, puste pole oznacza brak obserwacji spełniającej próg.

Na wszystkich 2605 odczytanych scenach Landsat 1016 miało przynajmniej część kadru wolną od wykluczeń QA. Po wyborze dnia i progu 90% pozostają **543 dni, w tym 89 z flagą wody**. W samym Tier 1 są to 493 dni, w tym 77 z flagą, przy maksimum 1,26 ha. Zmiana progu dla Tier 1 na 75% daje 538 dni i 84 dni z flagą. Rekord Tier 2 z 31 I 2000 (LT05_L2SP_189023_20000131_02_T2) wskazywał aż 15,32 ha w 25-hektarowym kadrze. Nie interpretujemy tego odstającego odczytu jako zalania stawu. Wiosną 1990 r. mediana flagi wynosiła 0,63 ha dla 5 dni, latem 0,27 ha dla 4 dni, jesienią 0,63 ha dla jednego dnia. Wiosną, latem i jesienią 2026 r. mediany flagi wyniosły zero przy 11, 6 i 6 dniach. Łącznie wiosną lat 1990–1999 flagę obserwowano w 18 z 35 dni, a wiosną lat 2020–2026 w jednym z 49. Zmieniły się sensor, pokrywa roślinna i dobór dni bez chmur. Taka chronologia dokumentuje zmianę częstości obserwowania wody w kadrze; nie wystarcza do wyliczenia, ile hektarów wody utracono pod koronami. [Wszystkie sceny Landsat](landsat.jsonl) · [chronologia sezonów](landsat-sezony.csv) · [tylko Tier 1](landsat-tier1-sezony.csv)

**Sprawdzenie innym sensorem.** Odczytano też wszystkie 3480 rekordów dostępnej dla kadru kolekcji Sentinel-2 L2A w Planetary Computer (2015–2026). W SCL dopuszczono klasy 4, 5 i 6; woda jest klasą 6. Produkty zachowują źródłową rozdzielczość SCL ok. 20 m. Po rozstrzygnięciu nakładających się kafli, wersji i przelotów według pokrycia pozostały 352 dni z ≥90% ważnego kadru, w tym 4 z klasą wody. Wiosną, latem i jesienią 2026 odnotowano odpowiednio 18, 13 i 14 takich dni, wszystkie bez klasy 6. To również dokumentuje, dlaczego brak jesieni 2026 w archiwum TEST 001 nie oznacza braku zdjęć w szerszym katalogu. Wyniki Sentinel-2 i Landsat zestawiamy oddzielnie ze względu na inne klasyfikatory i rozdzielczość. Roślinność w SCL jest obserwacją pokrycia, a stan wody pod nią pozostaje nieznany. [Wszystkie produkty Sentinel-2](sentinel2.jsonl) · [chronologia Sentinel-2](sentinel2-sezony.csv)

![Chronologia obserwacji sezonowych Landsat Tier 1](landsat-sezony.png)

Na wykresie turkus oznacza dni z flagą wody, szary wszystkie dni spełniające warunek pokrycia, a krzyżyk brak wystarczającej obserwacji. Pełne zestawienie liczb dla wszystkich lat jest w pliku CSV.

![Ortofotomapy tego samego kadru 500 m w kolejnych latach](gugik-montaz.jpg)

Dla 12 odrębnych dat nalotu z rozpoznawalnym dniem dobrano scenę Landsat Tier 1 z co najmniej 90% ważnego kadru, najbliższą w granicach ±7 dni. Dziewięć dat ma parę, cztery dokładnie z tego samego dnia (23 IX 2010, 17 V 2013, 29 IX 2018, 21 V 2023). Wszystkie dziewięć scen ma zero flagi wody pomimo zróżnicowanego obrazu powierzchni na niezależnych ortofotomapach. Zasłonięte dno uniemożliwia przypisanie etykiety terenowej na podstawie samej zgodności dat. [Pary scen i arkusze](gugik-landsat-pary.csv)

Każda miniatura obejmuje ten sam kadr. Czarne prostokąty przy krawędziach to brak pokrycia wykorzystanymi arkuszami RGB lub czarno-białymi. Różnice między kwietniem bez pełnego ulistnienia i środkiem sezonu wegetacyjnego są widoczne nawet w obrębie tego archiwum. Na zdjęciach z 2001 i 2007 r. widoczny jest ciemny obszar w środkowej części kadru. Sam podobny odcień cienia w nowszych ujęciach nie daje wiarygodnej granicy wody. [GUGiK, źródła arkuszy](gugik-arkusze.json) · [kod montażu](gugik-montaz.py)

### Odtworzenie

Skrypty wymagają Python 3. Pliki rasterowe korzystają z GDAL z obsługą GRIB i GeoTIFF, NumPy oraz Pillow dla montażu. Pobrania w skryptach wykonują odczyty publicznych archiwów. Identyfikatory w plikach JSONL pozostają dostępne także po zmianie wygasającego podpisu pobrania. W wierszu JSONL kolejno zapisano identyfikator STAC, datę UTC, liczbę ważnych próbek 10 m i liczbę ważnych próbek z flagą wody. Każda próbka odpowiada 0,01 ha powierzchni siatki. Brak odczytu zapisuje się jako null. [Log dwóch przebiegów Landsat](qa-log.json)

```sh
python3 sezony.py < landsat.jsonl > odtworzone-sezony.csv
python3 qa-landsat.py > przebieg1.jsonl
python3 qa-landsat.py --retry-jsonl przebieg1.jsonl > powtorka.jsonl
python3 scal-odczyty.py przebieg1.jsonl powtorka.jsonl > nowy-odczyt-landsat.jsonl
python3 gugik.py "$(cat gugik-arkusze.json)" > odtworzone-gugik.json
python3 obrazy.py > odtworzone-obrazy.json
python3 slc.py > odtworzony-katalog-slc.json
python3 gfs-langtang.py > odtworzone-okna-langtang.json
python3 indie-kalendarz.py --csv > indie-dni.csv
```

Czas dekodowania GFS zależy od łącza i maszyny. Aktualizacja katalogów przez dostawców może zmienić późniejsze eksporty. Należy porównywać identyfikatory, sumy SHA-256 i znaczniki wersji. [Artykuł w blogu WORLDIFACT](https://worldifact.com/blog/langtang-czas-przed-osuwiskiem/)
