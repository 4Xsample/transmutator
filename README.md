# Transmutator — Processament local de biblioteques multimèdia

Si vols normalitzar pel·lícules, sèries i música per a la biblioteca sense modificar els fitxers que encara comparteixes, Transmutator separa la còpia original dels fitxers de treball. Pots triar quines categories importes, converteixes o envies i revisar el resultat de cada lot.

![Pantalla inicial de la interfície web Pip-Boy en repòs, amb els controls d’importació, conversió i enviament per categoria](docs/screenshots/01-web-home.png)

La interfície web Pip-Boy és el punt d’entrada principal; la TUI en terminal continua disponible. El projecte està orientat a Linux: el client s’ha construït i la pantalla inicial s’ha comprovat en una instància aïllada amb dades sintètiques. Aquestes comprovacions no certifiquen la integració amb serveis de viu.

## Estat del projecte

- **Maduresa:** projecte mantingut.
- **Versió interna:** `0.9.2`.
- **Funciona:** flux d’importació, conversió i enviament; previsualització web amb selecció de pistes, controls d’execució i informes. Radarr i Sonarr es poden usar per consultar l’idioma original; el canvi de categoria a qBittorrent és opcional.
- **Pendent:** redisseny de credencials i migració dels informes a XDG. L’API és per a ús local de confiança; no l’exposis a la LAN ni a Internet.

## Instal·lació i execució ràpida

Cal Linux, Python 3.14 amb `venv`, Node.js (20.19 o 22.12 com a mínim en les seves branques, o una branca posterior compatible amb Vite) i npm. Per al pipeline calen `HandBrakeCLI`, `ffmpeg` i `ffprobe`; es recomana `rsync` per a les transferències.

Des de l’arrel del repositori:

```bash
./setup_venv.sh
(cd Pipboy-Transfer && npm ci && npm run build)
config_dir="${XDG_CONFIG_HOME:-$HOME/.config}/transmutator"
install -d -m 700 "$config_dir"
test -e "$config_dir/config.yaml" || install -m 600 config.example.yaml "$config_dir/config.yaml"
./venv/bin/python -m src.main doctor
```

Ajusta les rutes i els presets del `config.yaml` local abans de processar fitxers. Arrenca el servidor només en loopback amb `./venv/bin/python -m uvicorn src.web_server:app --host 127.0.0.1 --port 1312` i obre `http://127.0.0.1:1312/`. Consulta la [guia d’instal·lació](docs/guides/install-and-run.md) per al diagnòstic i la TUI.

## Documentació

1. [Context del projecte](docs/PROJECT_CONTEXT.md) — estat, pendents i proper increment.
2. [Arquitectura](docs/architecture.md) — components, flux de dades i límits de confiança.
3. [Registre de decisions](docs/decision-log.md) — les decisions que expliquen el disseny actual.
4. [Fonts](docs/SOURCES.md) — especificacions i eines externes amb traçabilitat.
5. [Instal·lació i arrencada local](docs/guides/install-and-run.md) — preparació, diagnòstic i arrencada web o TUI.
6. [Processament d’un lot](docs/guides/process-media.md) — preparació, revisió del pla i comprovació del resultat.
7. [API local](docs/reference/api.md) — rutes, entrades, respostes i límits d’ús.
8. [Configuració](docs/reference/configuration.md) — paràmetres, ubicació i integracions opcionals.
9. [Orígens](docs/history/origins.md) — disseny i flux operatiu del pipeline de scripts v1.
10. [Visió inicial](docs/history/v2-vision.md) — requisits originals de la reescriptura en Python.
11. [Notes del tema Pip-Boy](docs/history/pipboy-theme-notes.md) — paleta i referències de la TUI.
12. [Fites](docs/history/milestones.md) — evolució de la TUI a la web.
13. [Notes de la versió 0.8.0](docs/history/release-notes-v0.8.0.md) — informe final, efectes CRT i progrés de conversió.

## Estructura del repositori

```text
.
├── docs/                 # Context, arquitectura, guies, referència i historial
├── Pipboy-Transfer/       # Client web i eines de build
├── src/                  # Pipeline, API i TUI en Python
└── tests/                # Proves automatitzades
```

## Llicència

Consulta la [llicència](LICENSE) i el [registre de canvis](CHANGELOG.md).
