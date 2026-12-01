# Referència de l’API local

API interna que consumeix Pipboy-Transfer. El contracte el defineixen [`src/web_server.py`](../../src/web_server.py) i [`client/src/lib/api.ts`](../../Pipboy-Transfer/client/src/lib/api.ts). El servidor serveix també el client estàtic al mateix origen. Per arrencar-lo només a loopback, segueix la [guia local](../guides/install-and-run.md).

## Configuració, escaneig i pla

- `GET /api/config`: retorna `paths`, `qbittorrent`, `radarr`, `sonarr`, `audio_priority` i `pipeline_selection`. La resposta pot contenir credencials: no en copiïs sortides, traces ni captures.
- `PUT /api/config`: rep un objecte JSON parcial amb aquests blocs. Escriu canvis a la configuració local i respon `200` amb `{"status":"ok"}`; un error de persistència retorna `500`.
- `POST /api/scan`: escaneja el staging i les fonts de torrents; retorna `files` (llista) i `count` (enter). Després d’escanejar, `pending` indica un element pendent d’importar i `done`, un element que ja és al staging.
- `POST /api/plan`: accepta `pipeline_selection` opcional i retorna `selection`, `audio_priority`, `services`, `video_items`, `music_summary` i `transfer_summary`. Pot llegir fitxers amb `ffprobe` i consultar Radarr/Sonarr si estan habilitats; no inicia la conversió.
- `POST /api/arr/test`: comprova Radarr o Sonarr. `service` ha de ser `radarr` o `sonarr`; en cas contrari, `400`. Es poden passar paràmetres de connexió o reutilitzar els desats.
- `POST /api/qbittorrent/test`: comprova el qBittorrent configurat o la configuració de connexió rebuda en un objecte JSON opcional.

`pipeline_selection` associa les categories `lidarr`, `tv-sonarr` i `radarr` a les claus booleanes `importar`, `convertir` i `enviar`.

## Execució i estat

- `POST /api/pipeline/start`: inicia una execució en segon pla. Admet `pipeline_selection`, `excluded_ids` (llista d’identificadors de títols que no es volen convertir) i `audio_plan` (mapa d’identificador a llista ordenada d’índexs enters de pista de HandBrake, des d’1). Reutilitza els identificadors retornats pel pla (`categoria:ruta_relativa` quan el fitxer és sota l’arrel configurada de la categoria). Respon amb l’estat o amb `409` si ja hi ha una execució activa.
- `POST /api/pipeline/stop`, `POST /api/pipeline/pause` i `POST /api/pipeline/resume`: sol·liciten aturada, pausa i represa. Retornen l’estat actual, o `409` si no s’hi pot aplicar la transició.
- `POST /api/pipeline/reorder`: rep `ordered_ids`, una llista de cadenes amb identificadors dels elements de conversió pendents, i retorna l’estat actualitzat.
- `GET /api/status`: retorna l’estat compartit amb la interfície web, amb `files`, `files_count`, `current_file`, `current_progress` (percentatge), `current_eta`, `last_error` i `results`. `pipeline` és `idle`, `running`, `paused`, `stopping`, `completed`, `stopped` o `error`; `phase` és `null`, `extract`, `transform` o `load`.

## Informes

- `GET /api/report/latest`: últim informe disponible; `404` si no n’hi ha.
- `GET /api/report/history?limit=20`: retorna `reports`, amb les metadades dels informes. `limit` és enter, per defecte 20, limitat a l’interval 1–100.
- `GET /api/report/{report_id}`: informe per identificador retornat a l’historial; `404` si no existeix.

## Notes d’ús

L’API no és una interfície pública versionada. No té el model d’autenticació necessari per exposar-la a la LAN o a Internet. Treballa només en loopback i en un entorn local de confiança; no facis servir les rutes d’escriptura o de comprovació d’integracions contra configuracions reals durant les proves de documentació.
