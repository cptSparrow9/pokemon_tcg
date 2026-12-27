# TCG Chase Tracker

Instagram-first prototype for Pokémon TCG Mega-era chase cards. The main deliverables are a 1080 × 1350 feed post, a 1080 × 1920 animated Reel, and an Instagram caption. CAD/USD tracking and the web dashboard are supporting tools.

## Run locally

From a local HTTP server (required by browser `fetch`):

```bash
python3 -m http.server 8000
```

Open `http://localhost:8000`.

Generate the prototype feed post, Reel, and caption:

```bash
python3 generate_post.py
```

Outputs:

- `out/tcg-chase-post.png`
- `out/tcg-chase-reel.mp4`
- `out/tcg-chase-caption.txt`

The Reel requires `ffmpeg`.

The Mega Lucario ex image is sourced from the Pokémon TCG API/Pokémon TCG Developers image CDN for card `me1-179` and is stored locally in `assets/`. Card artwork and trademarks belong to their respective owners. Verify usage rights and card identity before publishing.

## Data status

`data.json` contains clearly labeled illustrative seed data. Card identities, set assignments, prices, and card images must be verified against a selected live source before publication. The app is not financial or investment advice.

## GitHub rename

The repository is configured locally for `tcg-chase-tracker`, but GitHub CLI authentication is required to rename the remote repository. The owner can run:

```bash
gh auth login
gh repo rename tcg-chase-tracker --repo cptSparrow9/pokemon_tcg
git remote set-url origin https://github.com/cptSparrow9/tcg-chase-tracker.git
```
