# Treballar amb Transmutator

- Llegeix el [context del projecte](docs/PROJECT_CONTEXT.md) i el [registre de decisions](docs/decision-log.md) abans de canviar el comportament. Si canvia el contracte, actualitza també la guia o la referència afectada.
- Per aplicar els estàndards 4Xlabs, consulta l’índex local `~/Documents/standards/README.md` i segueix els enllaços a Desenvolupament i Documentació. Si el canvi afecta un desplegament o la xarxa, consulta també l’estàndard corresponent. No incorporis dades de l’operador ni topologia interna al repo.
- Executa les proves en una còpia amb configuració sintètica i sense serveis reals: `./setup_venv.sh --dev` i `./venv/bin/python -m pytest -q`. Per a canvis web, executa a `Pipboy-Transfer/` `npm ci`, `npm run check` i `npm run build`. Consulta la [guia de verificació](docs/guides/install-and-run.md#verificació-per-a-desenvolupament).
- No posis credencials, informes d’execució ni configuració real en commits o exemples. No provis el pipeline sobre fitxers reals quan n’hi hagi prou amb fitxers sintètics.
