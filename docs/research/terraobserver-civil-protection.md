# TerraObserver: od obserwacji Ziemi do ochrony ludności cywilnej

**Raport badawczy, nie komunikat alarmowy.** Priorytet WORLDIFACT: transgraniczna ochrona ludności cywilnej przez wcześniejsze rozpoznanie zagrożeń naturalnych. System ma wspierać analizę uprawnionych służb. Nie zarządza ewakuacją ani nie wysyła automatycznych alarmów.

## Czego dowiedzieliśmy się z Nepalu

26 sierpnia 2026 r. na Langtang Lirung nastąpiło obrywanie mas skalno-lodowych i powódź w dolinach poniżej. Udokumentowany zamiar zbadania tego rodzaju zagrożenia nie oznacza, że wcześniejszy TEST 015 je wykrył. Nasz test działał 16 sierpnia, ale obejmował inny kadr, około 323 km od miejsca zdarzenia. W jego indeksie ostatnią dopuszczoną sceną był Landsat z 20 maja 2026 r. Nie mamy dowodu na alert TerraObserver ani na ukryte ostrzeżenie w tym teście.

ICIMOD podało retrospektywny ruch do ok. 40 cm w osi obserwacji radaru między 7 lipca a 24 sierpnia, nie w ostatnich 48 godzinach. Ruch nie jest pomiarem „nacisku Tybetu na Nepal” ani zegarem odliczającym do zawalenia. W jednej badanej ścieżce Sentinel-1 ostatnia użyteczna akwizycja nastąpiła ok. 50,57 godz. przed zdarzeniem. Nie potwierdziliśmy, kiedy dane i odpowiedni produkt były dostępne dla systemu. ESA pokazuje obraz Sentinel-2 z 24 sierpnia przed zdarzeniem oraz Landsat po nim. Sygnał sejsmiczny rejestruje początek obrywu, a obrazowanie skutków i materiały z kamer służą rekonstrukcji, nie prognozie. To nie wyklucza możliwości ostrzeżenia dalej w dolinie już po wykryciu zdarzenia u źródła, ale wymaga odrębnego testu.

W odtworzeniu historii stosujemy trzy punkty decyzyjne w UTC: 19, 24 i 25 sierpnia o 02:52:10. Każda obserwacja musi mieć czas akwizycji i potwierdzoną dostępność do danego punktu. Dane późniejsze służą weryfikacji. W przejrzanym zestawie źródeł żaden kandydat nie spełnił kompletu wymagań dla odtworzenia sygnału przed zdarzeniem. To wynik wstępnej kontroli źródeł, nie teza, że więcej danych nie istnieje.

## Panieńskie Bagno i skala archiwum

Badanie stawu rozpoczęło się od obserwacji terenowych Sebastiana Laskowskiego, według relacji autora. Panieńskie Bagno i Jezioro Kuchnia to dwa różne miejsca. Dla Panieńskiego Bagna używamy poprawionego kadru TEST 001 (środek 53.594595°N, 19.000140°E, około 500 m). Historyczny wynik około 1,77 ha opisuje obszar wody widoczny w zestawie obrazów. Nie jest dokładną powierzchnią utraconą do 2026 r. ani dowodem przyczyny. W niezależnym indeksie GUGiK znaleźliśmy arkusze dla 13 lat przecinające kadr, w tym wiosenne ortofotomapy RGB z 7 kwietnia 2020 i 21 maja 2023 (0,25 m). Nie są to te same dni sezonu; drzewa, cień i niepełny widok brzegu wymagają odrębnego oznaczenia. Brak indeksowanego trafienia z lat 2025–2026 nie dowodzi braku wody ani braku zdjęć poza tym katalogiem.

Sprawdziliśmy zgodność obu kopii rejestru TEST 001–016 oraz 17 istniejących testów kodu, w tym pomiaru wody, zagrożeń i streamingu. To nie powtórzenie 16 analiz naukowych. Raport L4 podaje 200 016 okien w 75 regionach, 156 863 unikalnych treści i 43 153 okna o powtórzonej treści. To dowód skali potoku, nie trafności alarmów. Raport ma też rozbieżność: identyfikator przebiegu wskazuje sierpień 2026, a pole najpóźniejszej obserwacji grudzień 2026. Potrzebne są oryginalne logi akwizycji, by zweryfikować chronologię.

## Co musi zadziałać dalej

1. **30 lat dla kontekstu, rok dla trendu, 7 dni / 48 h / 24 h dla decyzji.** Zbudować katalog właściwego zbocza i doliny z Landsat, Sentinel-1/2, modelem wysokości, danymi pogodowymi i metadanymi oficjalnych czujników. Wysokość, kierunek obserwacji i wiarygodność pikseli dokumentować osobno. Chmury, cień radarowy i braki obserwacji to „brak danych”, nie „bezpiecznie”.
2. **Dwa osobne cele.** Przed osuwiskiem: sygnał wymagający sprawdzenia przez specjalistę. Po rozpoczęciu: wykrycie zdarzenia u źródła i ocena, czy uprawnione służby uzyskałyby czas na działanie w dolinie. Żadnego automatycznego alarmu z wersji badawczej.
3. **Test bez podglądania przyszłości.** Langtang wyłączyć z uczenia i strojenia; dodać inne zdarzenia i okresy bez zdarzeń. Porównać proste reguły z modelem. Mierzyć przeoczenia, fałszywe sygnały, czas od akwizycji do analizy, realne wyprzedzenie i odsetek okresów bez danych.
4. **10 minut H100 tylko jako test techniczny na zatwierdzonym zbiorze.** Najpierw zablokować podział danych i zapisać manifest; później logować konfigurację, czas GPU, wyniki na odłożonym zbiorze i potwierdzenie zatrzymania poda. GPU nie zastępuje walidacji. Nowy trening H100 nie został uruchomiony.

Źródła: [USGS](https://www.usgs.gov/programs/landslide-hazards/science/2026-nepal-debris-avalanche-and-flash-flood), [ICIMOD](https://www.icimod.org/latest/news/second-major-himalayan-flood-in-seven-weeks-raises-new-questions-about-mountain-risk/), [analiza sygnału Sentinel-1](https://eartharxiv.org/repository/view/14902/), [historia TEST 015](https://github.com/Terraforming-Planet/Polar-Sun-Moon-Analysis/actions/runs/31920053852), [korekta TEST 001](https://github.com/Terraforming-Planet/Polar-Sun-Moon-Analysis/pull/264), [GUGiK](https://www.geoportal.gov.pl/pl/dane/ortofotomapa-orto/), [raport L4](https://terraforming-planet.github.io/Polar-Sun-Moon-Analysis/published/training-runs/stream_gibs_20260820T013036Z/).


[Reanaliza szeregów, kontrola czasu dostępności, śnieg i testy na okresach kontrolnych](terraobserver-reanaliza/README.md)
