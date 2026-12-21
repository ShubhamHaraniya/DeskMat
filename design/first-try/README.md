# DeskMat design directions

- `concepts.html`: the five directions (Felt, Console, Porcelain, Bento, Midnight Glass), each with a live phone and Windows preview.
- `prototype-felt.html`, `prototype-porcelain.html`: full working prototypes. Switch Phone / Windows and sideways / upright at the top.
  On a phone, open them directly: they fill the screen and follow its rotation.

Everything is self-contained (fonts and icons embedded) and works offline. Icons: Material Symbols Rounded (Apache 2.0).
Fonts: Figtree, IBM Plex Sans Condensed, Plus Jakarta Sans, Bricolage Grotesque, Geist (SIL Open Font License).

`source/` holds what the pages are built from: `python source/build.py` (needs the icon and font packages listed in it).
