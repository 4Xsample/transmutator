# Orígens: el pipeline de scripts v1

Nota històrica a partir de la documentació original del 25 de gener de 2026. Els scripts es descriuen com a antecedents, no com a comandes disponibles en aquest repositori. Per al comportament vigent, consulta l’[arquitectura](../architecture.md) i la [guia de processament](../guides/process-media.md).

## Flux original

```text
Descàrregues compartides → Staging local → Sortida local convertida → Biblioteca
```

- **Extracció:** `copy_torrents_to_tmp.sh` copiava cada categoria amb `rsync -avh --progress`. Copiar en comptes de moure permetia preservar els fitxers originals durant el *seeding*.
- **Vídeo:** `movies_conversion_script.sh` i `series_conversion_script.sh` escanejaven el staging i cridaven `HandBrakeCLI` amb un preset per tipus de contingut (`4Xmovie` o `4Xseries`). Si la conversió acabava correctament, el fitxer de treball es retirava del staging.
- **Música:** `audio_conversion_script.sh` copiava directament els MP3 i convertia altres formats admesos a MP3 a 320 kbit/s amb FFmpeg. Ometia fitxers que no fossin d’àudio; el staging es netejava després de processar-los correctament.
- **Lliurament:** `move_movies_to_plex.sh`, `move_series_to_plex.sh` i `move_music_to_plex.sh` lliuraven els resultats amb `rsync --remove-source-files`, retirant la còpia local un cop transferida.
- **Orquestració:** `pipeline.sh` permetia fer el lot complet o acotar-lo per fase i categoria; si fallava el lliurament, es podia repetir sense tornar a convertir.

## Operació i motivació

El patró original començava amb una descàrrega gestionada per la suite ARR i un client torrent. Després dels scripts, l’operador revisava el resultat i feia la importació manual a la biblioteca; el recategoritzat dels torrents i la decisió de quan netejar-los també eren manuals. La conversió en disc local reduïa el trànsit sobre SMB/NFS, a canvi de més ús de disc, latència i revisió manual.

El principi que es va conservar és treballar sobre una còpia i lliurar resultats processats, no convertir sobre l’origen. L’objectiu no equival a una garantia transaccional sobre la biblioteca.
