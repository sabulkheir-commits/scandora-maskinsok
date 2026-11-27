# Scandora Maskinsök – iPhone och iPad

Samma Maskinsök som på PC:n, men som app på hemskärmen. Annonserna hämtas av GitHub (gratis) två gånger per dygn,
ungefär klockan 05 och 13. Appen fungerar var du än är, även utan att datorn är på.

## Så fungerar det

- **Molnet (GitHub Actions)** kör samma hämtningskod som PC-versionen mot auktionssajterna och sparar resultatet i mappen `docs/data`.
- **Appen (GitHub Pages)** visar annonserna med samma filter, kalkyl, container, analys och konkursanbud som på PC:n.
- **Dina egna uppgifter** – stjärnor, anteckningar, säljpriser, bevakningar, köplogg, kassa och marginal – sparas bara på din
  iPhone/iPad, aldrig i GitHub.

## Installera (en gång, cirka 15 minuter – enklast från datorn)

1. **Skapa ett gratis konto** på <https://github.com/signup>.
2. **Skapa ett repo:** klicka på **+** → **New repository**.
   - Namn: `scandora-maskinsok`
   - Välj **Public** (krävs för gratis GitHub Pages, se "Bra att veta").
   - Kryssa inte i något annat. Klicka på **Create repository**.
3. **Ladda upp filerna:** klicka på länken **uploading an existing file**. Packa upp zip-filen på datorn och dra **allt innehåll**
   i mappen `scandora-maskinsok` (mapparna `.github`, `docs`, `maskinsok` och filen `README.md`) till sidan. Klicka på **Commit changes**.
   - Syns inte mappen `.github` i Utforskaren: välj **Visa → Dolda objekt**.
4. **Slå på appen:** gå till **Settings → Pages**. Under *Build and deployment* väljer du **Deploy from a branch**, grenen
   **main** och mappen **/docs**. Klicka på **Save**.
5. **Första hämtningen:** gå till fliken **Actions**. Klicka på **I understand my workflows…** om GitHub frågar.
   Välj **Hämta annonser** → **Run workflow** → **Run workflow**. Den tar ungefär 10–30 minuter.
6. **Valfritt – e-post för ortsuppslag:** **Settings → Secrets and variables → Actions → New repository secret**.
   Namn `NOMINATIM_EPOST`, värde din e-postadress. OpenStreetMap, som räknar avstånd från Varberg, vill ha en kontaktadress.
   Har du en Anthropic-nyckel kan du på samma sätt lägga in `ANTHROPIC_API_KEY`, så uppskattas årsmodellen när annonsen saknar årtal.

## Lägg appen på hemskärmen

1. Öppna **Safari** på iPhone eller iPad och gå till `https://DITT-ANVÄNDARNAMN.github.io/scandora-maskinsok/`
2. Tryck på **Dela** (fyrkanten med pil uppåt) → **Lägg till på hemskärmen** → **Lägg till**.
3. Öppna appen, gå till **Inställningar** och fyll i **kassa**, **marginal** och **säljpriser**. De sparas på enheten.

Det måste vara Safari. Andra webbläsare på iPhone kan inte alltid lägga appen på hemskärmen.

## Använda appen

- **Filter och sortering** finns under knappen högst upp i listan på iPhone.
- **Hämta nya annonser** öppnar GitHub, där du trycker på *Run workflow*. Vill du att knappen startar hämtningen direkt:
  skapa en nyckel på GitHub (**Settings → Developer settings → Fine-grained tokens → Generate new token**, välj bara repot
  `scandora-maskinsok` och behörigheten **Actions: Read and write**) och klistra in den under **Inställningar → Molnhämtning** i appen.
- **Säkerhetskopia:** under **Inställningar** kan du spara och läsa in dina data, till exempel för att flytta dem från iPhone till iPad.

## Bra att veta

- **Offentligt repo:** annonsdata och programkod syns för den som hittar repot. Dina personliga uppgifter ligger inte där.
  Vill du ha repot privat krävs GitHub Pro (cirka 4 USD/månad) för att Pages ska fungera.
- **Sajtstatus** visar hur många annonser varje sajt gav. GitHubs servrar står i USA, och en del sajter kan blockera eller visa
  annat innehåll för dem än för din dator. Ger en sajt 0 annonser i molnet, sök där manuellt eller använd PC-versionen.
- **Ingår inte på iPhone/iPad:** Windows-aviseringar och påminnelser före auktionsslut, samt AI-uppskattning av mått.
  Nya träffar på bevakningar syns i stället som en siffra på knappen **Bevakningar** när du öppnar appen.
- **PC och iPhone är separata:** stjärnor och köplogg på PC:n följer inte med till appen och tvärtom.
- **Vilka sajter som hämtas** styrs av `maskinsok/config.json` i repot (fältet `"aktiv"`).
- Programmet respekterar sajternas robots.txt och hämtar i lugn takt. Läs ändå varje sajts användarvillkor.
  Priser, årtal och orter tolkas automatiskt och kan bli fel. Kontrollera alltid annonsen innan du lägger bud.
- GitHub kan stänga av schemalagda körningar i repon som inte har haft någon aktivitet på 60 dagar. GitHub skickar då ett
  e-postmeddelande i förväg; klicka på länken i det för att hålla hämtningen igång, eller slå på arbetsflödet igen under **Actions**.
