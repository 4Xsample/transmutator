# Notes històriques del tema Pip-Boy

La paleta de referència de la TUI prové de [Fallout4TerminalTheme](https://github.com/B4T3S/Fallout4TerminalTheme), de Bates. Són notes de disseny, no una especificació del tema que renderitza cada interfície. El CSS de la TUI és a [`src/tui_theme.css`](../../src/tui_theme.css).

- Text i accents: `#4AEF98` (74, 239, 152).
- Fons: `#000900` (0, 9, 0).
- Èxit: `#39FF14` (57, 255, 20).
- Avís o espera: `#FFFF33` (255, 255, 51).
- Error o aturada: `#D41227` (212, 18, 39), amb `#FF0000` (255, 0, 0) com a alternativa.
- Accent opcional: `#BC13FE` (188, 19, 254).

La font feia servir una transició de `0.3s` i un efecte CRT. Les primeres notes proposaven línies horitzontals o una capa semitransparent per evocar el CRT sense sobrecarregar el terminal, i una capçalera verda amb el nom del projecte. La [fita 0.8.0](release-notes-v0.8.0.md) documenta els primers efectes CRT a la TUI.
