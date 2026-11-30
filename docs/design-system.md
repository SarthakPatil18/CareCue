# CareCue visual notes

The interface follows the supplied Cosmos-inspired system: a paper canvas, black type, and generous space. It is not a copy of the Cosmos logo or homepage, and it does not add the reference’s comparison row, shop, or dark product shell.

The live cosmos.so page fetched during this work returned a member directory, not the paper-and-tile marketing composition. The supplied design notes and the reference screenshot are the visual source.

## Type

Favorit and Cosmos Oracle are not included. They are commercial families and no licensed files were supplied.

| Role | Family | License | Use |
| --- | --- | --- | --- |
| Interface and reading text | Outfit | SIL Open Font License | Headlines, body, pills, labels |
| Landing wordmark | Syne | SIL Open Font License | The large CareCue mark only |
| Hindi and Marathi | Noto Sans Devanagari | SIL Open Font License | Devanagari text, and the fallback after Outfit |

Files are bundled with Fontsource. Tight tracking (`-0.04em` on display type, `-0.05em` on the wordmark) applies only to those Latin display styles. Anything marked `text-indic`, including Hindi or Marathi input, uses `letter-spacing: 0`.

## Colour and shape

Chrome stays on the supplied tokens: canvas `#F7F4ED`, surface `#FFFFFF`, ink `#000000`, muted ink `#6E6962`, border `#DDD6CB`. Primary actions are black pills with paper-coloured text. Secondary actions are white pills with a hairline border. Panels use a 1.5rem radius. The landing sequence uses the same tokens, with a soft shadow only on its illustrative cards. The one extra colour is olive `#7D8A58`. It marks the landing steps and sections, and it fills the profile button on the desk.

## Motion

Landing type rises in about 280ms. The hero then plays one illustrative handover, about 7.5 seconds, and holds the confirmed card. Replay starts that sequence again. It does not record audio. `prefers-reduced-motion: reduce` shows the confirmed illustration without playback. A hidden tab or an offscreen sequence pauses the clock. Route changes fade in about 220ms. A listening button on the desk shows a steady outline, not a fake volume meter.

Between the hero and the wordmark, three cards name the real handover steps. The CareCue mark is large and left-aligned with that column, and the desk preview sits directly under it. Below the wordmark, a still screenshot shows the handover desk, followed by the six sections a spoken note can fill. Under that, an isometric cube grid is the bottom entry. The cube shaders, geometry, wave timings and easing are the supplied renderer. The section is `isolation: isolate` and `overflow: hidden`, so the canvas stays inside it. Tailwind utilities are loaded without the preflight reset, and only the cube files are scanned, so the existing stylesheet is unchanged.

The cube grid turns idle ripples off when `prefers-reduced-motion: reduce` is set. Pointer ripples still run. The cube canvas pauses its frames when the section is offscreen or the tab is hidden. On unmount it disconnects observers and listeners and disposes the geometries, materials, textures and renderer. Forcing the WebGL context to be lost was not kept: React’s development remount reuses the same canvas, and a lost context cannot be created again. If WebGL cannot start, the cube section keeps its flat background colour.

## Voice in the interface

Caregiver choice is a label on the desk, not a login. Speech recognition is push-to-talk, one language at a time (`en-IN`, `hi-IN`, `mr-IN`), with a typed fallback always available while recording. The UI does not invent a confidence score and does not claim accent or code-switching support.
