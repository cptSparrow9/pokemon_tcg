# TCG Chase Tracker

Tracks the five most expensive single cards (the "chase cards") in each Pokémon TCG Mega-era set, and turns them into Instagram posts, Reels and captions plus a web dashboard. Prices are in CAD and USD.

Sets: Mega Evolution, Phantasmal Flames, Ascended Heroes, Perfect Order, Chaos Rising, Pitch Black, 30th Celebration (including its Classic Collection), Delta Reign, and Flowing Fists from its release on February 6, 2027.

## Setup

Needs Python 3.9+ and `ffmpeg` (`brew install ffmpeg`).

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Use

```bash
python3 update_prices.py                                # get today's prices (once a day is enough)
.venv/bin/python make_posts.py                          # posts and Reels for every set, plus weekly movers
.venv/bin/python make_posts.py ascended-heroes movers   # or only some
python3 -m http.server 8000 --bind 127.0.0.1                             # dashboard at http://localhost:8000
```

Each set gets a folder in `out/` with `post.jpg` (1080 × 1350), `reel.mp4` (1080 × 1920, no audio) and `caption.txt`.

## Automatic posting

`.github/workflows/post.yml` runs on GitHub every day around 5 pm Toronto time. It updates the prices, then:

| Day | Post |
|---|---|
| Monday | Biggest movers, image |
| Wednesday | Top 5 of the next set, image |
| Friday | The same set as a Reel |

New sets go to the front of the rotation; otherwise the set posted longest ago is next (`posted.json` keeps track).

- **Draft mode is the default:** each post arrives as a GitHub issue with the image, the Reel and the caption. Nothing is published.
- **To publish images automatically**, add the repository variable `DRAFT_MODE` = `false`. Reels still arrive as drafts, so you can add music in Instagram.
- **To publish Reels too** (without music), also add `AUTO_REELS` = `true` and turn on GitHub Pages: branch `post-images`, folder `/ (root)`.
- **To post by hand:** Actions > Prices and posts > Run workflow, and set the mode to `publish`.

A post is held as a draft if its prices are more than 2 days old or a card moved more than 40% in a week.

The workflow needs the repository secret `IG_ACCESS_TOKEN`. On your Mac, the same name goes in `.env` (git-ignored), and `python3 autopost.py check` shows which account it belongs to. Run the tests with `python3 -m unittest`.

The workflow commits new prices to `main`, so run `git pull` before working on the project locally.

## Where the numbers come from

- **Prices:** TCGplayer market price for ungraded cards, through the free daily mirror [TCGCSV](https://tcgcsv.com).
- **Exchange rate:** Bank of Canada daily USD/CAD rate. Past prices are converted at the current rate.
- **Ranking:** recalculated on every update, highest market price first. Sealed products are excluded.
- **Weekly change:** compared with the saved price closest to 7 days ago (5 to 9 days). If there isn't one, none is shown.
- **Movers:** the largest weekly percentage changes among the tracked top-five cards worth at least $20 USD.

`history.json` holds the saved prices, so keep it. To fill in missing past weeks, run `python3 update_prices.py --backfill 12`. TCGCSV limits archive downloads, so use that sparingly.

To add a set, add a line to `SETS` in `update_prices.py` with its group id from <https://tcgcsv.com/tcgplayer/3/groups>.

Card artwork and trademarks belong to their owners; check usage rights before publishing. Not financial advice.

The typeface is Montserrat (SIL Open Font License, see `assets/fonts/OFL.txt`).
