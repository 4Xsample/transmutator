# Pipboy-Transfer — Client web de Transmutator

Interfície React i TypeScript amb estètica Pip-Boy. El client consumeix l’[API local](../docs/reference/api.md) del servidor Python al mateix origen. El servidor Express inclòs en aquest directori no executa el pipeline ni substitueix FastAPI.

Des d’aquest directori, amb Node.js i npm:

```bash
npm ci && npm run build
```

El client queda a `dist/public/`. L’[arrencada local](../docs/guides/install-and-run.md) es fa des de l’arrel del repositori; Node.js no és necessari per servir el client un cop construït. No exposis el servidor de desenvolupament ni l’API a la xarxa.

- [`client/src/`](client/src/) — pàgines i components del client.
- [`client/src/lib/api.ts`](client/src/lib/api.ts) — tipus i peticions de l’API.
- [`script/build.ts`](script/build.ts) — procés de build del client i del servidor Node auxiliar.
