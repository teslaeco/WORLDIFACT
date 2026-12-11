# Grand Mesa — kontrola pomiarów SnowExSQL, 11 grudnia 2026

Publiczny interfejs autorów odpowiedział na anonimowe zapytanie test_connection (HTTP 200, connected=true). Mała próba obejmuje cztery pierwsze odkrywki posortowane po czasie i ID z DOI 10.5067/DUD2VZEVBJ7S w okresie kampanii. Pokrycie próby to 4/154 odkrywek z katalogu CMR. Wszystkie cztery pochodzą z 28 stycznia. Identyfikator, nazwa i wartość pola sites.total_depth:

| ID | Odkrywka | total_depth |
|---|---|---:|
|172|COGM6N18_20200128|92|
|175|COGM4N2_20200128|76|
|179|COGM9N59_20200128|113|
|177|COGM8N58_20200128|94|

Wynik zapytania dla pola total_depth nie zawiera jednostki. Słownik pomiarów punktowych wymienia głębokości zarówno w cm, jak i w metrach. Dla czterech odkrywek potwierdzono łącznie 105 rekordów gęstości warstw z jednostką kg/m3; powtórzenia w warstwach nie zwiększają liczby odkrywek.

W całym sprawdzonym okresie kampanii (27 stycznia – 12 lutego włącznie) zapytanie po dacie pomiaru punktowego zwróciło SWE w mm z trzech produktów radarowych GPR (DOI 10.5067/Q2LFK0QSVGS2, 10.5067/S5EGFLCIAB18, 10.5067/WE9GI1GVMQF6). Tabela points ma klucz observation_id, ale brak w niej site_id. Nazwy czterech odpowiadających obserwacji identyfikują zestaw i instrument radarowy. Brak w nich identyfikatora odkrywki. Wśród warstw czterech odkrywek nie wystąpił typ swe. Zapytanie po DOI odkrywek i dacie obserwacji nie zwróciło wpisów campaign_observations.

**Pary głębokość–odrębnie opublikowane SWE potwierdzone po identyfikatorze: 0/4.** Nie znaleziono podstaw do przypisania punktów GPR do tych odkrywek. Integracja ich profili gęstości wytworzyłaby nowy cel obliczeniowy. Rozmiar zbioru uczącego i testowego wyniósł 0; MAE w mm SWE jest nieokreślony. Nie oceniono zdjęć, zdolności rozpoznawania puchu ani lodu. Koszt płatnych zasobów użytkownika: 0 USD.

## Odtworzenie

[Dokumentacja autorów](https://projectpythia.org/snow-observations-cookbook/notebooks/snowexsql-database/) i [implementacja klienta](https://github.com/SnowEx/snowexsql/blob/master/snowexsql/lambda_client.py). Każde poniższe zapytanie wykonano jako osobny anonimowy POST JSON do domyślnego adresu SnowExLambdaClient: https://izwsawyfkxss5vawq5v64mruqy0ahxek.lambda-url.us-west-2.on.aws. Treść ma postać `{"action":"query","sql":"SELECT ..."}`; jest to protokół udokumentowanej metody klienta `client.query(sql)`. Oryginalne pliki Earthdata nie były potrzebne do odczytu bazy.

```sql
SELECT s.id,s.name,s.datetime::text,s.total_depth,d.doi,c.name AS campaign FROM sites s JOIN dois d ON d.id=s.doi_id JOIN campaigns c ON c.id=s.campaign_id WHERE d.doi ILIKE '%DUD2VZEVBJ7S%' AND s.datetime BETWEEN '2020-01-27' AND '2020-02-13' ORDER BY s.datetime,s.id LIMIT 4
```

```sql
SELECT o.name,o.description,o.type,o.date::text,d.doi,i.name AS instrument FROM campaign_observations o JOIN dois d ON d.id=o.doi_id LEFT JOIN instruments i ON i.id=o.instrument_id WHERE d.doi ILIKE '%DUD2VZEVBJ7S%' AND o.date BETWEEN '2020-01-27' AND '2020-02-12' ORDER BY o.date,o.id LIMIT 10
```

```sql
SELECT name,units,derived FROM measurement_type WHERE name IN ('density','swe','depth') LIMIT 30
```

```sql
SELECT o.name,o.description,o.date::text,d.doi,i.name AS instrument FROM campaign_observations o JOIN campaigns c ON c.id=o.campaign_id LEFT JOIN dois d ON d.id=o.doi_id LEFT JOIN instruments i ON i.id=o.instrument_id WHERE c.name='Grand Mesa' AND o.date BETWEEN '2020-01-27' AND '2020-02-12' ORDER BY o.date,o.id LIMIT 8
```

```sql
SELECT m.name,m.units,count(*) AS n FROM layers l JOIN measurement_type m ON m.id=l.measurement_type_id WHERE l.site_id IN (172,175,179,177) GROUP BY m.name,m.units ORDER BY m.name
```

```sql
SELECT DISTINCT m.name,m.units,d.doi,i.name AS instrument FROM campaign_observations o JOIN campaigns c ON c.id=o.campaign_id JOIN points p ON p.observation_id=o.id JOIN measurement_type m ON m.id=p.measurement_type_id LEFT JOIN dois d ON d.id=o.doi_id LEFT JOIN instruments i ON i.id=o.instrument_id WHERE c.name='Grand Mesa' AND p.datetime >= '2020-01-27' AND p.datetime < '2020-02-13' AND m.name='swe' LIMIT 8
```

```sql
SELECT DISTINCT o.name,d.doi FROM points p JOIN campaign_observations o ON p.observation_id=o.id JOIN campaigns c ON c.id=o.campaign_id JOIN measurement_type m ON m.id=p.measurement_type_id LEFT JOIN dois d ON d.id=o.doi_id WHERE c.name='Grand Mesa' AND p.datetime >= '2020-01-27' AND p.datetime < '2020-02-13' AND m.name='swe' ORDER BY d.doi,o.name LIMIT 12
```
