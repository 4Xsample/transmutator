# Referència de configuració

El punt de partida és [`config.example.yaml`](../../config.example.yaml). La configuració de la instal·lació és `$XDG_CONFIG_HOME/transmutator/config.yaml` o `~/.config/transmutator/config.yaml` si la variable no conté una ruta absoluta. `TRANSMUTATOR_CONFIG` permet indicar un fitxer absolut alternatiu i té prioritat. L’aplicació no llegeix el `config.yaml` de l’arrel del repo; consulta la [guia de migració](../guides/install-and-run.md#migrar-una-configuració-existent).

## Fitxers i categories

- `paths.torrent_base`, `paths.tmp_staging`, `paths.output_base`, `paths.plex_destination`: cadenes de ruta per a l’origen, el staging, la sortida convertida i la biblioteca. Les rutes admeten `~`. Usa directoris separats; prefereix el disc local per al staging i la sortida.
- `categories`: mapa de categoria interna a nom de directori d’origen. Les categories internes són `radarr` (pel·lícules), `tv-sonarr` (sèries) i `lidarr` (música).
- `pipeline_selection`: mapa opcional de les mateixes categories a les claus booleanes `importar`, `convertir` i `enviar`.
- Dins del staging, la subcarpeta és la categoria interna. Sota `output_base`, la sortida de pel·lícules és `radarr/` i la de sèries `sonarr/`; per a música, la sortida és `Music/` dins del **pare** d’`output_base`. El destí final de música és `Music/` sota `plex_destination`; el de vídeo és `plex_destination` mateix.

## Vídeo, àudio i eines

- `video.preset_movies`, `video.preset_series`: noms de presets de HandBrake; cal que els pugui trobar a la instal·lació o al fitxer de presets configurat. `video.target_resolution`: cadena de resolució objectiu (l’exemple fa servir `1080p`).
- `audio.target_bitrate`, `audio.target_format`: cadenes de taxa i format de conversió d’àudio; l’exemple configura `320k` (320 kbit/s) i `mp3`. `audio.priority`: llista ordenada per al pla web; els valors inicials són `cat`, `spa`, `vo`.
- `tools.handbrake_cli`, `tools.ffmpeg`, `tools.ffprobe`: noms d’executables al `PATH` o rutes. `tools.handbrake_presets_path`: ruta al fitxer JSON de presets de HandBrake.

## Integracions opcionals

- `qbittorrent.enabled` i `qbittorrent.modify_torrent_category`: booleans. L’exemple els deixa desactivats. Si `qbittorrent.host` és present, l’URL efectiva es forma amb `host` i `port` (enter); si `host` és buit, es pot deduir a partir d’`url`. `processed_category` és la categoria de destinació, no una ordre per eliminar torrents.
- `radarr.enabled`, `sonarr.enabled`: booleans. Cada bloc té una `url` i una `api_key`. Si el camp corresponent és buit, la càrrega pot consultar `RADARR_URL`/`RADARR_API_KEY` o `SONARR_URL`/`SONARR_API_KEY`. Això no evita que l’API local retorni la configuració efectiva. Els endpoints externs es recullen a [Fonts](../SOURCES.md) (consulta: 2026-12-01).

## Notes d’ús

Conserva el fitxer de configuració amb permisos `0600` i no el comparteixis. Evita credencials i connexions de viu en proves. La web encara desa informes Markdown i JSON a `reports/`; l’exportació Markdown de la TUI usa el directori personal. Tracta els informes com a dades privades.
