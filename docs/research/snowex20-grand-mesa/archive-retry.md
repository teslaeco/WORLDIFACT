# Grand Mesa — wznowienie próby z archiwum, 11 grudnia 2026

W środowisku wykonawczym nie wykryto ustanowionej sesji Earthdata. Sprawdzono obecność konfiguracji środowiskowej, netrc i standardowych plików cookies NASA bez odczytywania sekretów. Biblioteka earthaccess nie była zainstalowana. Nie ponawiano chronionych żądań ani zapytań SQL. Liczba par obejrzanych w tej próbie: 0. MAE i skuteczność rozpoznawania pokrywy pozostają nieokreślone.

Archiwum NSIDC, kolekcja **SNEX20_GM_SP**, wersja 1, DOI **10.5067/DUD2VZEVBJ7S**, ma osobną granulę **SnowEx20_SnowPits_GMIOP_Summary_SWE_2020_v01.csv**. Tę nazwę zwrócił wcześniej CMR i tę samą pobiera notebook. W przewodniku występuje również krótsza nazwa. W masterze głębokość jest w cm, SWE w mm. Zdjęcia kodują lokalny dzień i ID odkrywki w nazwie. Publiczna baza SnowExSQL udostępniła profile gęstości i pole głębokości, lecz w poprzednim odczycie uzyskane punktowe SWE pochodziło z GPR i nie zawierało klucza odkrywki. Wyniki tego odczytu opisuje [raport bazy](snowexsql.md). Notebook wskazuje plik i schemat; jego wizualizacje są przykładem autorów. [Notebook](https://snowex-2024.hackweek.io/tutorials/snowex-core/03_snowex_data_preview.html#map-imagery-data) · [Przewodnik NSIDC](https://nsidc.org/sites/default/files/snex20_gm_sp-v001-userguide_1.pdf#page=6)

## Jedna para po uzyskaniu dostępu

W już uwierzytelnionej sesji pobrać z kolekcji wskazany master oraz jeden plik ściany odkrywki opisany w przewodniku: **SnowEx20_SnowPits_GMIOP_20200205_9C16_pit1_v01.jpg**. W katalogu zawierającym te pliki i [skrypt](check_master_pair.py) uruchomić:

```sh
python3 check_master_pair.py SnowEx20_SnowPits_GMIOP_Summary_SWE_2020_v01.csv SnowEx20_SnowPits_GMIOP_20200205_9C16_pit1_v01.jpg
```

Skrypt wymaga zgodności ID i dnia oraz dokładnie jednego wiersza, zapisuje sumy SHA-256 w wyniku JSON i akceptuje wyłącznie nazwę zdjęcia ściany. Po dopasowaniu trzeba obejrzeć obraz i przed użyciem wykluczyć arkusze oraz czytelne etykiety. Sprawdzono uruchomienie pomocy CLI na CPU. Rzeczywisty format wiersza i treść zdjęcia wymagają autoryzowanego pobrania.

## Źródła zachowane dla odrębnego pilota powodziowego

Biuletyn EFAS na stronie 17 odnotowuje formalne zawiadomienie dla Nysy Kłodzkiej 12 września 2024 r., z przebiegu prognozy 11 września o 12 UTC. Czas dotarcia ostrzeżeń do mieszkańców pozostaje nieustalony. [Biuletyn EFAS](https://european-flood.emergency.copernicus.eu/media/files/EFAS_Bimonthly_Bulletin_Aug_Sep2024.pdf#page=17)

Przy ewentualnym porównaniu dla Wisły wykluczyć prognozy EFAS v5 dla obszaru Polski od 1 lipca do 30 września 2025 r. włącznie. ECMWF dokumentuje zaniżone opady w danych użytych do wyznaczenia warunków początkowych. Adnotacja dotyczy przyszłego porównania EFAS; zakres i wynik GEOGLOWS/IMGW pozostają odrębne. [Rejestr błędów EFAS](https://confluence.ecmwf.int/spaces/CEMS/pages/265028278/EFAS%2B-%2BKnown%2BIssues)
