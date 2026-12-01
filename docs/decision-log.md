# Registre de decisions

## D001 — Separar l’origen del treball de conversió

- **Data:** 2026-01-25 (documentació del pipeline v1).
- **Estat:** adoptada; verificada al [disseny actual](architecture.md).
- **Context i opcions:** convertir sobre l’origen, o copiar a un staging local abans de convertir.
- **Decisió:** preservar l’original i fer la feina intensiva al disc local.
- **Conseqüències:** el client de torrents pot continuar compartint l’original, però cal espai per a les còpies i revisar el resultat d’execucions parcials.

## D002 — Servir el client web i l’API des de Python

- **Data:** 2026-04-27 (integració documentada per l’historial del repositori).
- **Estat:** adoptada per al web. La proposta d’accés remot no és una recomanació d’ús.
- **Context i opcions:** mantenir un servidor Node davant del pipeline Python o servir el client construït des de FastAPI.
- **Decisió:** servir el client i l’API al mateix origen amb el servidor Python; mantenir la TUI com a alternativa.
- **Conseqüències:** el build necessita Node.js, però l’execució web habitual no. No es requereix WebView ni un desplegament Express separat.

## D003 — Resoldre la versió original amb evidència

- **Data:** 2026-11-29 (canvi de la versió `0.9.2`).
- **Estat:** adoptada; substitueix la inferència de VO per descart.
- **Context i opcions:** inferir l’idioma a partir de les pistes restants, o fer servir metadades de l’obra i marques explícites del fitxer.
- **Decisió:** consultar Radarr o Sonarr quan estiguin configurats, o fer servir una marca explícita del contenidor. Si no hi ha evidència, deixar la VO sense resoldre i permetre la revisió manual.
- **Conseqüències:** es redueixen les assignacions falses, però la tria automàtica pot ser incompleta.

## D004 — Separar la configuració local del repositori

- **Data:** 2026-12-01.
- **Estat:** adoptada; l’aplicació i el diagnòstic comparteixen el mateix criteri de cerca.
- **Context i opcions:** mantenir `config.yaml` ignorat a l’arrel lligava la configuració al clon i al directori de treball; XDG permet separar-la del codi.
- **Decisió:** cercar el YAML a XDG per defecte i acceptar `TRANSMUTATOR_CONFIG` com a ruta explícita amb prioritat. No consultar l’antic fitxer de l’arrel.
- **Conseqüències:** instal·lacions anteriors han de seguir la [guia de migració](guides/install-and-run.md#migrar-una-configuració-existent). Els informes i la gestió de credencials tenen un abast separat.
