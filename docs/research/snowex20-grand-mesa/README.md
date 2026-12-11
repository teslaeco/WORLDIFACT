# Czy fotografia odkrywki pomaga oszacować zapas wody w śniegu?

Grand Mesa, Kolorado. Stan na 11 grudnia 2026 r. Katalog NASA udostępnił metadane 154 odkrywek i dwóch tabel zbiorczych. Liczba par zdjęcie–pomiar dostępnych do oceny w tej próbie wyniosła **0**. Liczba odkrywek rzeczywiście pozbawionych zdjęcia lub pomiaru pozostaje nieznana. Nie uzyskano wartości gęstości, głębokości ani referencyjnego SWE potrzebnych do obliczenia błędu.

## Źródło i dziennik wykonania

Badanie dotyczy wersji 1 kolekcji [SnowEx20 Grand Mesa Intensive Observation Period Snow Pit Measurements](https://nsidc.org/data/snex20_gm_sp/versions/1), DOI [10.5067/DUD2VZEVBJ7S](https://doi.org/10.5067/DUD2VZEVBJ7S). Metadane opisują kampanię 27 stycznia – 12 lutego 2020 r. [Publiczny materiał warsztatowy](https://snowex-2024.hackweek.io/tutorials/snowex-core/03_snowex_data_preview.html) prezentuje dane z tej kampanii. W samej wizualizacji nie uzyskano tabeli pomiarów przypisanych do odkrywek.

| Zasób | Wynik odczytu anonimowego |
|---|---|
| NASA CMR, SNEX20_GM_SP | 154 rekordy odkrywek, 1 tabela SWE, 1 tabela środowiskowa |
| SnowEx20_SnowPits_GMIOP_Summary_SWE_2020_v01.csv | HTTP 401 na urs.earthdata.nasa.gov |
| SnowEx20_SnowPits_GMIOP_Summary_Environment_2020_v01.csv | HTTP 401 na urs.earthdata.nasa.gov |
| SnowEx20_SnowPits_GMIOP_20200128_3N22_book1_v01.jpg | HTTP 401 na urs.earthdata.nasa.gov. Zdjęcie notatnika wyłączone z wejść |
| SnowEx20_SnowPits_GMIOP_20200128_3N22_east_v01.jpg | Osobna próba pobrania fotografii kierunkowej. Po przekierowaniu upłynął limit czasu; ponowna próba również zakończyła się przekroczeniem limitu. Treść i widoczne etykiety niezweryfikowane |

Zwykły punkt wejścia skryptu Python 3 uruchomiono na CPU. Polecenie odtwarzające trzy próby HTTP i zliczenie rekordów, wykonywane z katalogu tego raportu:

```sh
python3 probe.py
```

Skrypt wypisuje identyfikatory i adresy użytych plików. Kod zakończenia 0 potwierdza wykonanie sprawdzenia, a status HTTP w każdym wierszu opisuje dostępność zasobu. Nie wykryto konfiguracji Earthdata w netrc ani w sprawdzonych zmiennych środowiskowych. Koszt płatnych zasobów wyniósł 0 USD.

## Jak interpretować niewykonane porównanie

Jednostką oceny jest cała odkrywka. Wszystkie jej zdjęcia i warstwy należą do jednej części zbioru. Przy podziale trzeba także utrzymać razem powiązane grupy miejsca i daty. Linię bazową definiuje mediana gęstości całych profili w zbiorze uczącym w kg/m³ pomnożona przez odrębnie zmierzoną głębokość testowej odkrywki w metrach. Wynik w kg/m² odpowiada liczbowo mm SWE. Głębokość wyliczona z docelowego SWE byłaby przeciekiem informacji. Wariant zdjęciowy musi otrzymać tę samą dostępną głębokość. Obie metody ocenia się na tych samych odłożonych odkrywkach względem SWE profilu. Jeśli referencja pochodzi z integracji zmierzonej gęstości warstw, nie stanowi niezależnego drugiego pomiaru masy pokrywy.

Do wariantu zdjęciowego kwalifikują się wyłącznie fotografie powiązane z właściwą odkrywką, po kontroli treści i usunięciu widocznych etykiet. Zdjęcia arkuszy są wykluczone. Nie dokonano podziału ani uczenia. MAE linii bazowej i wariantu zdjęciowego w mm SWE pozostaje nieokreślony. Nie ustalono, czy fotografie pozwalają odróżnić puch od gęstszego śniegu. Wniosek dotyczy dostępności materiału dla tej próby w Kolorado.