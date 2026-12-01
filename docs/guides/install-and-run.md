# Instal·lar i obrir Transmutator en local

Aquesta guia és per a Linux i no necessita cap servei extern de mèdia per comprovar l’arrencada.

![Pantalla inicial de la web després d’arrencar en local, amb el pipeline en repòs](../screenshots/01-web-home.png)

## Preparació i arrencada

1. Instal·la Python **3.14** amb `venv`, Node.js compatible amb Vite 7 (20.19+ o 22.12+ en les seves branques), npm i les eines de mèdia (`HandBrakeCLI`, `ffmpeg`, `ffprobe`; `rsync` recomanat). Des de l’arrel del repositori:

   ```bash
   ./setup_venv.sh
   (cd Pipboy-Transfer && npm ci && npm run build)
   test -s Pipboy-Transfer/dist/public/index.html
   ```

   `setup_venv.sh` instal·la les dependències Python d’execució des de `requirements.lock.txt`, amb verificació de hashes. Per instal·lar també les dependències de prova de `requirements-dev.lock.txt`, executa `./setup_venv.sh --dev`.

2. Crea la configuració local sense sobreescriure'n cap d’existent:

   ```bash
   config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/transmutator"
   install -d -m 700 "$config_dir"
   test -e "$config_dir/config.yaml" || install -m 600 config.example.yaml "$config_dir/config.yaml"
   ./venv/bin/python -m src.main doctor
   ```

   Revisa el [significat dels paràmetres](../reference/configuration.md). Per a una primera prova, apunta les rutes a quatre directoris de prova separats, mantén les integracions desactivades i ajusta el preset de vídeo abans de convertir. Comprova que els mòduls necessaris i el build constin com a disponibles. Aquest fragment de `doctor`, obtingut en una còpia aïllada, omet les rutes:

   ```text
   Frontend build:  OK
   ```

3. Per obrir la web, arrenca FastAPI amb una adreça local explícita. El llançador `./run_web.sh` encara escolta a totes les interfícies i no s’utilitza en aquest procediment:

   ```bash
   ./venv/bin/python -m uvicorn src.web_server:app --host 127.0.0.1 --port 1312
   ```

   Obre `http://127.0.0.1:1312/` al mateix ordinador i comprova que apareix la pantalla inicial. Atura el servidor amb `Ctrl+C`. No publiquis el port, no facis servir un proxy públic ni obris l’API a la LAN: el mateix origen i CORS no són controls d’accés.

4. Si vols la TUI en lloc del web, executa `./venv/bin/python -m src.main --tui`. Hauries de veure la pantalla principal del terminal. Surt-ne amb `q`.

## Migrar una configuració existent

1. Acaba el lot i atura Transmutator. Si hi ha un `config.yaml` a l’arrel antiga, **no** creïs una configuració nova a partir de la plantilla.
2. Fes una còpia de seguretat privada i copia el YAML antic a `${XDG_CONFIG_HOME:-$HOME/.config}/transmutator/config.yaml` amb permisos `0600`. Si la destinació ja existeix, no la sobreescriguis: fes una còpia de totes dues versions i decideix quina és l’activa. Si uses `TRANSMUTATOR_CONFIG`, fes la migració a la ruta absoluta que hi hagis indicat.
3. Executa `./venv/bin/python -m src.main doctor` i comprova que indica la nova ruta. Arrenca Transmutator, comprova que conserva les preferències i retira el fitxer de l’arrel només quan la verificació hagi passat. Conserva la còpia privada fora del repo.
4. Per recuperar el YAML, atura l’aplicació i restaura la còpia privada a la ruta activa amb permisos `0600`. Si també cal tornar al codi anterior a XDG, aquella versió espera `config.yaml` al seu directori de treball; no l’afegeixis a Git.

## Resolució d’incidències

- **Entorn Python incompatible:** per a una instal·lació nova amb diversos intèrprets, usa `PYTHON_BIN=python3.14 ./setup_venv.sh`. Si el `venv` ja existeix amb una altra versió, aparta’l abans de recrear-lo; no instal·lis dependències al Python global.
- **No hi ha pantalla web:** comprova `Pipboy-Transfer/dist/public/index.html`, refés el build des de `Pipboy-Transfer/` i verifica que no hi hagi cap altre procés al port. Amb l’arrencada explícita d’Uvicorn, pots canviar `--port` i usar el mateix port al navegador.
- **Es detecten fitxers però no es poden convertir:** comprova que les eines siguin al `PATH` i que els presets de HandBrake existeixin. `doctor` diagnostica l’entorn, però no valida una conversió completa ni els fitxers de la biblioteca.

## Verificació per a desenvolupament

1. En una còpia aïllada sense configuració de l’operador ni serveis de viu, instal·la les dependències de prova i executa la suite:

   ```bash
   ./setup_venv.sh --dev
   ./venv/bin/python -m pytest -q
   ```

2. Comprova que la suite acaba sense errors. Per provar la conversió real d’àudio de vídeo, calen `HandBrakeCLI`, `ffmpeg` i `ffprobe`: la prova crea un fitxer sintètic i exporta un preset de la CLI des de `Fast 1080p30`; no necessita presets de la interfície gràfica.
3. Per a canvis web, comprova també el build del pas 1 de preparació i obre la pantalla inicial en loopback amb directoris sintètics.
