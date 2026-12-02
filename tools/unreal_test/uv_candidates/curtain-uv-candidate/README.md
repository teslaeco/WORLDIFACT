# Zasłona WORLDIFACT — kandydat naprawy UV

**Status: `candidate_pending_visual_and_engine_review`.** To osobna kopia do przeglądu. Opublikowane GLB i Blender nie zostały zastąpione. Nie wykonano testu importu w Unreal ani publikacji kandydata.

## Diagnoza i zakres

12 264 niezerowe geometrycznie trójkąty miały zerowe pole UV. Wszystkie należą do bocznych ścianek grubości tkaniny wygenerowanych przez Solidify: główny panel 4200, dolne podwinięcie 1536, taśma nagłówka 2592 oraz dwa boczne podwinięcia po 1968. Elementy metalowe nie były dotknięte tym problemem.

Dodano po jednym modyfikatorze Geometry Nodes za istniejącym Solidify na pięciu częściach tkaniny. Modyfikator zapisuje wyłącznie UV narożników bocznych ścianek. Nie stosuje istniejących modyfikatorów, nie przemieszcza punktów i nie zmienia siatki źródłowej. Zachowuje kierunek natywnego U/V splotu; rzeczywista grubość 1,4 mm otrzymuje wąski pas UV w osi poprzecznej, według istniejącej skali powtórzeń mapy. Poprawne UV obu dużych powierzchni są identyczne.

## Dowody

| Właściwość | Wynik |
|---|---:|
| Trójkąty | 999 884 → 999 884 |
| Wadliwe trójkąty UV | 12 264 → 0 |
| Zmienione trójkąty UV | dokładnie 12 264 |
| Wierzchołki atrybutów GLB | 519 504 → 526 176 |
| Wzrost przy szwach UV | 6672; bez nowej geometrii |
| Rozwinięte narożniki POSITION/NORMAL/material | identyczne, w tej samej kolejności |
| Transformacje i hierarchia | identyczne |
| Źródłowe punkty, indeksy, UV i materiały Blender | identyczne |
| Ewaluowana geometria i normalki Blender | identyczne |
| Obrazy w GLB | te same bajty, dwie mapy 1024 × 1024 |

Źródłowy GLB SHA256: `31bd5257d3a62d5db0069c600684a533e3a38dda98c522efdec67301360ca844`.

Kandydat GLB SHA256: `67d8fcda8fc9f569ccccfd2756b6b255b76646a14ed90a0d3616a8c99ac58ab3`.

GLB rozdziela wierzchołki atrybutów tam, gdzie jeden punkt geometryczny potrzebuje różnych UV po obu stronach szwu. To nie jest remesh ani zagęszczanie modelu. Pełne porównania znajdują się w `blender-proof.json` i `glb-proof.json`; dodatkowo dołączono niezależny audyt.

Ani źródło, ani kandydat nie zawierają kanału `TANGENT`. Importer docelowy musi wyznaczyć bazę styczną z naprawionych UV. Zgodność shaderów i normal map w silniku pozostaje do sprawdzenia.

## Porównanie renderów

`detail_before.png` i `detail_after.png` są rzeczywistymi renderami Cycles tego samego detalu bocznej krawędzi, z identyczną kamerą, światłem, ziarnem losowym i 96 próbkami. Używają oryginalnych map normal/roughness; nie podmieniono ich na wzór kontrolny i nie retuszowano obrazów. Zmiana dotyczy wąskich ścianek o grubości 1,4 mm, więc różnica wizualna może być subtelna. Porównanie pikseli wykazało zmianę 30 989 z 1 210 000 pikseli (2,561%), wyłącznie w wąskim pasie krawędzi x=508–590. Średnia różnica RGB wynosi 0,017236 w skali 0–255. Sylwetka i sąsiednie ściegi nie zmieniły się widocznie; ta jedna para nie stanowi akceptacji całego modelu. Metryki UV stanowią niezależny dowód naprawy i nie zastępują przeglądu wyglądu w silniku. Pełne dane są w `render-review.json`.

## Odtworzenie

Skrypty używają Blender 4.3.2, NumPy i Pillow. Domyślne źródła są w sąsiednim katalogu `textile-products/linen-curtain`; zapisy odbywają się tylko w katalogu kandydata.

```bash
flock /tmp/worldifact-uv-render.lock blender --background --threads 2 --python build_uv_candidate.py
python3 verify_glb_uv_only.py
flock /tmp/worldifact-uv-render.lock blender --background --threads 2 --python render_comparison.py
```

Ten pakiet nie zatwierdza pełnego fotorealizmu tkaniny, dynamiki materiału, kolizji ani gotowości do publikacji. Nie użyto RunPod, płatnych API ani przeglądarki.
