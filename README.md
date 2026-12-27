# TCG Chase Tracker

Prototype tracker for Pokémon TCG Mega-era chase cards, with CAD/USD views, set filtering, value charts, and an Instagram 1080px post generator.

## Run locally

From a local HTTP server (required by browser `fetch`):

```bash
python3 -m http.server 8000
```

Open `http://localhost:8000`.

Generate the prototype Instagram image:

```bash
python3 generate_post.py
```

The output is `out/tcg-chase-post.png`.

## Data status

`data.json` contains clearly labeled illustrative seed data. Card identities, set assignments, prices, and card images must be verified against a selected live source before publication. The app is not financial or investment advice.

## GitHub rename

The repository is configured locally for `tcg-chase-tracker`, but GitHub CLI authentication is required to rename the remote repository. The owner can run:

```bash
gh auth login
gh repo rename tcg-chase-tracker --repo cptSparrow9/pokemon_tcg
git remote set-url origin https://github.com/cptSparrow9/tcg-chase-tracker.git
```
