# Visió inicial de la reescriptura en Python

Nota històrica basada en la proposta del 25 de gener de 2026. No defineix requisits vigents; la [descripció actual](../architecture.md) separa les funcionalitats implementades de les propostes.

- **Reproducció i espai:** fer fitxers previsibles per a clients amb capacitat limitada, prioritzant la facilitat de descodificació i una resolució objectiu de 1080p per davant de conservar equivalents 2K o 4K. Això podia augmentar el temps de codificació.
- **Interfície:** substituir els scripts Bash per una aplicació Python amb TUI verda o ambre inspirada en el Pip-Boy de Fallout 4. El disseny demanava la fase actual, comptadors, una llista desplaçable d’elements, un percentatge, una ETA i controls de pausa i aturada.
- **Configuració i integracions:** configurar les carpetes d’origen, staging i destí, i poder recategoritzar torrents al final del lot. Les notes originals sobre com autenticar-s’hi no són guia operativa.
- **Informe:** mostrar èxits i errors per separat i permetre exportar el resum amb nom, mida original, mida final i temps de conversió.

El [registre de canvis](../../CHANGELOG.md) recull la fita de la TUI a la versió 0.8.0. Posteriorment es va afegir la interfície web, que va passar a ser la prioritària sense retirar la TUI. El llançador WebView era una idea opcional posterior, no un component lliurat.
