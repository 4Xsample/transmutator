# Processar i revisar un lot de mèdia

Fes el primer recorregut amb fitxers sintètics o còpies descartables i amb les integracions desactivades. La conversió pot eliminar còpies del staging i l’enviament retira fitxers de sortida que ja s’han transferit.

![Pantalla inicial en repòs amb els selectors Importar, Convertir i Enviar per a música, sèries i pel·lícules](../screenshots/01-web-home.png)

## Passos

1. Segueix la [guia d’arrencada](install-and-run.md). Comprova les rutes de l’origen, staging, sortida i biblioteca; usa directoris separats, confirmant que els volums necessaris siguin muntats i tinguin espai i permisos. Posa una còpia de prova a la subcarpeta de la categoria que vulguis processar.
2. A `HOME`, activa les fases per categoria. **Importar** copia l’origen al staging; **Convertir** processa el staging; **Enviar** transfereix la sortida. Pots fer només una fase si ja tens els fitxers al directori corresponent. Prepara un primer lot amb **Enviar** desactivat.
3. Prem `NEXT` i revisa el pla: títols, resolució i pistes d’àudio per als vídeos. Si cal, ajusta l’ordre de les pistes, exclou títols de la conversió o torna enrere abans de confirmar. Si no es resol la `VO`, revisa les etiquetes manualment en comptes de confiar en una inferència.
4. Confirma el lot i vigila el progrés. Pots pausar, reprendre o aturar el procés; aturar-lo no desfà les operacions acabades. Comprova que la còpia original continuï intacta. Reprodueix el resultat de prova i verifica l’ordre de les pistes abans d’activar **Enviar** per transferir-lo a la destinació prevista.
5. Revisa l’informe final: fitxers completats, errors i, si escau, canvis de categoria a qBittorrent. La web desa l’historial a `reports/`. Valida la destinació abans d’importar el material a la biblioteca que hi correspongui. No comparteixis informes que continguin noms de fitxers o rutes reals.

## Resolució d’incidències

- **El pla és buit:** revisa les fases, les rutes i la subcarpeta associada a la categoria. Fes una nova previsualització abans d’arrencar.
- **Falla la conversió:** revisa l’informe, l’espai, els permisos i els presets abans de repetir la fase amb els fitxers pendents.
- **Enviament parcial a la web:** revisa els fitxers pendents i comprova que la destinació correcta estigui muntada i tingui espai i permisos. Repeteix només **Enviar** per a les categories afectades; no tornis a importar ni convertir els fitxers que ja són a la sortida. Verifica la destinació i l’informe final. Aquest reintent no recategoritza automàticament torrents del lot anterior.
- **Falta la VO o no es troben metadades a Radarr o Sonarr:** revisa les etiquetes de les pistes del contenidor. L’absència d’aquests serveis no impedeix el flux bàsic; no activis la integració sense haver-ne comprovat la configuració.
