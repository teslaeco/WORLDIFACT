# Pulpit Unreal na żądanie

W repozytorium WORLDIFACT otwórz **Actions → WORLDIFACT Unreal Engine • owner console → Run workflow** na gałęzi `main`. Wybierz operację `status`, `start` albo `stop`. Start wymaga konta właściciela i chronionego środowiska Production. Każde płatne uruchomienie wymaga osobnego naciśnięcia **Run workflow**.

`start` przydziela istniejący pod `rivlq09il68ufe` z jednym A40 i procesorami w tej samej maszynie. Jeśli GPU na fizycznym hoście jest zajęte, RunPod może odrzucić żądanie. Dla zimnego startu projektu wybierz 180 minut. Czas obejmuje odtworzenie około 40 GB z Oracle i zależy od przepustowości. Projekt `coast` lub `microphone` jest weryfikowany przez sumy SHA-256. Przy stanie `RUNNING` ponowne naciśnięcie startu zachowuje obecną sesję i jej termin. Gdy `status` zwróci `ready: true`, projekt jest otwarty w prywatnym pulpicie oznaczonym przez operatora.

`stop` zatrzymuje sesję utworzoną w tym workflow. Następne `status` pokazuje `EXITED`. Gdy maszyna pracuje w sesji uruchomionej bezpośrednio w RunPod, zatrzymaj ją w oryginalnej konsoli po zapisaniu projektu na Oracle. Projekt powinien być zachowany na Oracle przed zakończeniem pracy na dysku efemerycznym.

## Koszt i dostęp

Kontroler akceptuje dokładnie jeden A40, dysk 240 GB i stawkę GPU do 0,80 USD/h. Zachowawcza rezerwacja liczy 0,84 USD/h razem z dyskiem i dolicza 10 minut na zatrzymanie. Współdzielony budżet RunPod wynosi 10 USD. W rachunku kontrolera 3,25 USD zarezerwowano na wcześniejsze testy. Każda kolejna rezerwacja jest odejmowana w całości, również po wcześniejszym zatrzymaniu. Rozliczenie operatora pozostaje w panelu RunPod.

Przeglądarka i publiczna strona obsługują prywatny podgląd. Płatny start jest dostępny z konta właściciela w **GitHub Actions**. Utrwalone materiały są na istniejącym Oracle CPU. GitHub uruchamia niezależny licznik końca sesji po udanym starcie. Ten licznik zajmuje czas runner'a przez okres rezerwacji i podlega taryfie Actions repozytorium. Drugi licznik w kontenerze działa lokalnie poprzez `runpodctl stop pod`.

## Wymagania istniejącego wdrożenia

Chronione **Production** używa zdefiniowanych w projekcie sekretów `RUNPOD_API_KEY`, `ORACLE_MAINTENANCE_HOST`, `ORACLE_MAINTENANCE_KNOWN_HOSTS` i `ORACLE_MAINTENANCE_SSH_KEY`. Dostęp RunPod musi obejmować odczyt docelowego poda oraz `pods:write` do operacji START, STOP i uruchomienia procedury startowej. Workflow przyjmuje wyłącznie identyfikator i konfigurację tej jednej maszyny. Jeżeli uprawnienia, klucz hosta Oracle lub kompletność archiwum są niezgodne, sprawdź komunikat z przebiegu właściciela. Prywatny klucz Oracle→RunPod pozostaje na Oracle. Świeży klucz publiczny hosta RunPod jest potwierdzany przez własny interfejs API dostawcy.

Prywatne archiwum na Oracle znajduje się w `~/worldifact-12w1/oracle-archive/epic-linux-preview-20261202`. Mechanizm wykorzystuje istniejące procedury `cbg4qqz83e85rw/resume-epic-linux.sh` i `engines/5.8.4/restore-engine.sh`. Oracle chroni plik rezerwacji blokadą systemową. Szukając przyczyny zatrzymania odtwarzania, sprawdź `runtime-leases-10usd/<id-przebiegu>/restore.log` w tym katalogu. Szczegóły połączenia oraz dane sesji przeglądarki pozostają prywatne.

[Akcje na podzie](https://docs.runpod.io/api-reference-v2/pods/trigger-a-pod-state-transition) · [Polecenie wewnątrz poda](https://docs.runpod.io/api-reference-v2/pods/run-a-command-in-a-pod) · [Dostępność GPU przy wznowieniu](https://docs.runpod.io/pods/troubleshooting/zero-gpus)

## Ręczne wznowienie z konsoli RunPod

Na zaufanej maszynie Oracle w katalogu tego zestawu uruchom `python3 console_restore.py prepare --minutes 180 --project coast` przed płatnym startem. Polecenie sprawdza pliki i zapisuje rezerwację do tego samego licznika budżetu co Actions. Wyświetli dokładny identyfikator, termin, jawne polecenie rejestracji i instrukcję odtworzenia. Kliknij **Start** w panelu tego poda po sprawdzeniu stawki. Uruchom wyświetlony tekst w jego **Web Terminal**. Wynikiem jest wyłącznie publiczny klucz hosta SSH. W poleceniu `console_restore.py restore` na Oracle podaj ten klucz i adres z **Connect → Direct TCP**. Sprawdzaj `python3 console_restore.py status`. Przy ręcznym uruchomieniu działają lokalny timer poda i przycisk **Stop** w RunPod. Przed zatrzymaniem zachowaj bieżące zmiany projektu na Oracle.
