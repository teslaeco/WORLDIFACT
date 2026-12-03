For a complete runtime, restore the verified Oracle viewer archive using the adjacent ops/ instructions. The repository contains source and provenance. The existing original WORLDIFACT mouse, its reference image and the pinned three.js dependencies remain in the viewer archive.

# WORLDIFACT · Prywatny pulpit RunPod

Paczka rozszerza pełny interfejs noVNC o ekranową klawiaturę i oryginalny model Creator Mouse / Edition Codex Micro. Na zdalnym pulpicie możesz dotknąć pola logowania myszką, rozwinąć panel i wybierać znaki palcem. Panel pojawia się po zestawieniu połączenia z pulpitem. Wpisane znaki trafiają przez obecną sesję VNC do aktywnej aplikacji. Panel nie zapamiętuje tekstu.

## Instalacja na serwerze prywatnego pulpitu

Potrzebujesz działającego pełnego noVNC z katalogami `app` i `core` oraz uwierzytelnionym dostępem do strony i WebSocket. Pakiet nie uruchamia serwera ani nie konfiguruje praw dostępu. Instalator uruchamiasz na serwerze z prawem zapisu do istniejącego katalogu noVNC.

1. Rozpakuj ZIP na hoście pulpitu.
2. Uruchom `python3 install.py /ścieżka/do/noVNC`. Katalog zawiera plik `vnc.html`.
3. W dotychczasowym prywatnym adresie pulpitu wybierz stronę `worldifact-vnc.html` obok `vnc.html`. Zachowaj ustawienia połączenia. Połącz się z pulpitem jak zwykle.
4. Rozwiń **WORLDIFACT · Mysz i klawiatura**. Sprawdź na pustym dokumencie kolejno lewy klik, literę, cyfrę i Backspace. Pole logowania wybierz na pulpicie dopiero po teście. Współdzielony ekran pokazuje klawisze, których dotykasz, tak jak inne czynności na ekranie.
5. Odinstalowanie polega na usunięciu dodanych `worldifact-input/` oraz `worldifact-vnc.html`.

## Sterowanie

Touchpad przesuwa wskaźnik. Lewy i prawy przycisk działają w miejscu jasnego celownika. Panel można zwinąć i dotykać pulpitu bezpośrednio. Klawiatura obejmuje cyfry, litery, polskie znaki, symbole, spację, Tab, Enter i Backspace. Shift dotyczy kolejnego znaku. Klawisze Enter i Tab są wysyłane do zdalnej aplikacji.

Przycisk **Mysz WORLDIFACT 3D** wczytuje lokalną kopię oryginalnego modelu 8K i elementy sterujące. Koło i pokrętło przewijają zdalne okno, joystick przesuwa wskaźnik, a sześć przycisków bocznych wywołuje kolejno Tab, Esc, Backspace, strzałkę w lewo, strzałkę w prawo i Enter. Przycisk na obudowie przełącza widoczność klawiatury. Przy braku WebGL dostępna jest fotografia referencyjna z aktywnymi elementami.

## Weryfikacja

Test z oryginalnym kodem noVNC 1.6.0, symulowanym DOM i przechwyceniem testowych pakietów RFB w pamięci potwierdził kodowanie liter ASCII i Unicode, Tab, ruchu, lewego/prawego kliku, kółka oraz blokadę wejścia w trybie odczytu. Test dotyczył sztucznych znaków i współrzędnych. Drugi test na RunPod przeszedł w Firefox 161 z rzeczywistym noVNC 1.6.0 i serwerem testowym RFB 3.8 na loopback. Dotyczył kliknięć klawiatury ASCII i PL, Tab, ruchu touchpada, lewego i prawego kliku, kółka oraz F1 myszy. Oddzielnie sprawdzono uwierzytelniony WebSocket prywatnego pulpitu i odrzucenie anonimowych klientów. Test na fizycznym ekranie Androida, logowanie do Epic i renderowanie samej siatki w WebGL pozostają do potwierdzenia.

Do powtórzenia testu użyj Firefoksa, geckodrivera oraz modułów Python selenium i aiohttp. Komenda `python3 verify_loopback.py /ścieżka/do/noVNC --geckodriver /ścieżka/do/geckodriver` uruchamia tymczasowy serwer tylko na loopback, z fikcyjną sesją i znanymi znakami wzorcowymi.

Dokumentacja publicznego interfejsu noVNC znajduje się na https://novnc.com/noVNC/docs/API.html . Klawiatura korzysta z RFB.sendKey, a touchpad ze zdarzeń myszy i kółka obsługiwanych przez płótno noVNC 1.6.0. Model pochodzi z projektu WORLDIFACT. Pochodzenie i licencje opisują pliki ATTRIBUTION.md, CREATOR_MODEL_PROVENANCE.json i LICENSE.
