# Arquitectura de Transmutator

```mermaid
flowchart LR
    Browser[Navegador local] --> Web[FastAPI: SPA i API REST]
    Web --> Runner[PipelineRunner]
    TUI[TUI Textual] --> Core
    Runner --> Core[Detecció, transferència, conversió i informes]
    Core --> Media[Origen, staging, sortida i biblioteca]
    Runner --> Qbt[qBittorrent opcional]
    Web --> Arr[Metadades Radarr i Sonarr opcionals]
```

## Components

- [`src/web_server.py`](../src/web_server.py) serveix l’API i el build estàtic del client React, a `Pipboy-Transfer/dist/public`. Les rutes web del client retornen `index.html`; el client crida l’API del mateix origen.
- [`src/runtime_pipeline.py`](../src/runtime_pipeline.py) construeix el pla i coordina una execució web alhora per procés. Manté l’estat actiu en memòria i desa els informes del web al disc. El pla previ inspecciona el lot, però no reserva els fitxers: l’arrencada torna a escanejar.
- [`src/app.py`](../src/app.py) orquestra la TUI per separat; comparteix peces de detecció, còpia, conversió i informes, però no el mateix estat d’execució ni tot el contracte del web.
- [`src/pipeline.py`](../src/pipeline.py), [`src/converter.py`](../src/converter.py) i [`src/audio_tracks.py`](../src/audio_tracks.py) s’encarreguen de les transferències, els subprocessos de conversió i l’anàlisi de pistes. [`src/config.py`](../src/config.py) llegeix la configuració local.

## Flux i efectes sobre els fitxers

1. **Importar** copia l’origen al staging local. El fitxer d’origen es conserva per al *seeding*.
2. **Convertir** llegeix del staging i escriu a la sortida. El vídeo es processa amb HandBrake i presets; el perfil de l’exemple apunta a 1080p, però el preset determina la conversió efectiva. La música sense pèrdua compatible es converteix amb FFmpeg (MP3 a 320 kbit/s amb els valors de l’exemple); els formats classificats com a compressió amb pèrdua es copien. Es poden eliminar còpies del staging després d’una conversió reeixida.
3. **Enviar** transfereix el resultat a la biblioteca i retira la còpia de sortida transferida. S’utilitza `rsync` si està disponible; altrament, es fan servir les operacions de còpia o moviment de Python. El lot no és una transacció: una aturada o un error pot deixar parts completades.

Radarr i Sonarr poden aportar metadades de versió original (`VO`) al pla web. Sense una correspondència útil, es consideren marques explícites al contenidor; no s’endevina la VO per descart. qBittorrent es pot configurar perquè canviï la categoria de torrents processats; això modifica l’estat del client i no s’ha de confondre amb l’esborrament de torrents.

## Límits de confiança

La interfície i l’API són locals i per a entorns de confiança. La configuració i els informes poden contenir informació privada, i algunes operacions canvien fitxers o estat. El desplegament admès no requereix cap servidor Express addicional. No facis córrer dues interfícies o instàncies sobre el mateix staging alhora.
