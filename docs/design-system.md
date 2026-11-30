# SaathNote visual notes

The interface follows the supplied Cosmos-inspired system: a paper canvas, black type, generous space, and colour only in small abstract tiles. It is not a copy of the Cosmos logo or homepage, and it does not add the reference’s comparison row, shop, or dark product shell.

The live cosmos.so page fetched during this work returned a member directory, not the paper-and-tile marketing composition. The supplied design notes and the reference screenshot are the visual source.

## Type

Favorit and Cosmos Oracle are not included. They are commercial families and no licensed files were supplied.

| Role | Family | License | Use |
| --- | --- | --- | --- |
| Interface and reading text | Outfit | SIL Open Font License | Headlines, body, pills, labels |
| Landing wordmark | Syne | SIL Open Font License | The large SaathNote mark only |
| Hindi and Marathi | Noto Sans Devanagari | SIL Open Font License | Devanagari text, and the fallback after Outfit |

Files are bundled with Fontsource. Tight tracking (`-0.04em` on display type, `-0.05em` on the wordmark) applies only to those Latin display styles. Anything marked `text-indic`, including Hindi or Marathi input, uses `letter-spacing: 0`.

## Colour and shape

Chrome stays on the supplied tokens: canvas `#F7F4ED`, surface `#FFFFFF`, ink `#000000`, muted ink `#6E6962`, border `#DDD6CB`. Primary actions are black pills with paper-coloured text. Secondary actions are white pills with a hairline border. Panels use a 1.5rem radius and no drop shadow. Blue, lilac, rose, and olive appear only inside the decorative landing tiles.

The tiles are original abstract drawings. They are not photographs, not patient images, and not controls.

## Motion

Landing type rises in about 280ms. Tiles drift a few pixels. Route changes fade in about 220ms. A listening button shows a steady outline, not a fake volume meter. `prefers-reduced-motion: reduce` removes animation. Hidden tabs pause the tile drift.

## Voice in the interface

Caregiver choice is a demo label, not a login. The screen says so. Speech recognition is push-to-talk, one language at a time (`en-IN`, `hi-IN`, `mr-IN`), with a typed fallback always available while recording. The UI does not invent a confidence score and does not claim accent or code-switching support.
