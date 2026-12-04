# Drew in the Morning — OBS collateral

On-screen text and logos for the Monday 8:00 AM CT livestream. **`obs-data.json` is the only source of show copy.** A build script turns it into one text file per line. A switcher copies the active block into `current/` so OBS can refresh.

The show is an **open menu of story blocks**, not a rigid clock. Suggested start times add up to about an hour. During the show, jump to any block by letter or order number.

New to OBS? Follow **[OBS-setup.md](OBS-setup.md)** from the top.

The live studio page is **[docs/index.html](docs/index.html)**, a copy of the latest packet studio file. Older packets are listed at [docs/packets/index.html](docs/packets/index.html). GitHub Pages, if this private repo is allowed to serve `main` `/docs`, is `https://drew-codergv.github.io/Drew-In-The-Morning-OBS/`. The owner login is Drew-CodeRGV, so `https://drew-coderGV.github.io/...` is not this repository. Enabling Pages from this environment returned HTTP 403 `Resource not accessible by integration`. The repo stays private. `.github/workflows/pages.yml` is a manual deploy for when Pages is permitted.

## Layout

| Path | Role |
|---|---|
| `obs-data.json` | Edit this, or regenerate it with `python tools/show_plan.py`. Schema v3. |
| `scripts/build.py` | Regenerates the text files. Run it after every edit. |
| `scripts/live.py` | `next`, `prev`, `goto`, `skip`, chyron and headline changes. |
| `companion/` | Stream Deck via Bitfocus Companion. See [companion/README.md](companion/README.md). |
| `current/` | What is on screen right now. Point OBS here. |
| `chyrons/`, `headlines/`, `segment-titles/` | One `.txt` per on-screen item, for the whole episode. |
| `ticker/ticker.txt` | The scrolling ticker, one line. |
| `scenes/` | Show title, date, BRB card, account list, call-in promo lines. |
| `images/logo/` | Official logos. See OBS-setup for which file goes on which scene. |
| `overlay/` | Browser-source lower third, headline card, pre-show, outro, and BRB. |
| `run-of-show-monday.md` | Spoken 60-minute menu with time ranges. **CONFIRM BEFORE AIR** flags stay in this file. |
| `show-principles.md` | Format, tone, and flex rules. |
| `segues.md` | Spoken bridges. Also stored on `obs-data.json`. |
| `sources.md` | Community pages to monitor. Read only. |
| `call-ins.md` | How listeners reach the show. Draft until a route is confirmed. |
| `social-calendar.md` | Weekly post calendar. **Draft. Nothing here is posted.** |
| `research.md` | Background. Not a script. |
| `tools/show_plan.py` | Rewrites the run of show, segues, principles, and `obs-data.json`. |
| `packet/` | Monday packet generator and the Nov 23 sample outputs. |
| `show-notes/segment-index.md` | Generated cue sheet, including every CONFIRM BEFORE AIR line. Do not edit. |
| `playlist.json` | Generated map the switcher reads. Do not edit. |

Chyron files are two lines: the name (primary), then the subtitle (secondary). `current/chyron.txt` keeps both. `current/chyron-primary.txt` and `current/chyron-secondary.txt` split them so OBS can style each line.

Block letters come from the segment id (`A-…`, `B-…`). The scripts do not contain this week's titles. When the lineup changes, replace the JSON (and the run of show, if the spoken script changed) and rebuild.

## Commands

Python 3.9 or newer. Standard library only. No install step.

```bash
python scripts/build.py
python scripts/live.py list
python scripts/live.py reset
python scripts/live.py repl
```

In the repl, during the show:

```text
next                 next block, including ones marked skippable
prev
goto A               jump to a block letter
goto <order|id>      order number or id from obs-data.json
skip                 jump forward to the next block that is not skippable
chyron next          next lower-third on this block
headline next        next headline on this block
chyron call          cycle the call-in promo plates
chyron host          show-level host plate (also jess, socials, comment)
status
quit
```

`skip` will not jump over a block whose `skippable` flag is false. That includes the signature block. `goto` can still open any block, in any order. Suggested times are labels, not cues you have to hit.

`chyron call` rotates the plates in `callIns.chyrons`. The longer read-out lines are `scenes/call-promo-01.txt` and the following files, or all of them in `scenes/call-promos.txt`.

`python scripts/live.py serve` is only needed for the browser overlays. Text sources and image sources do not need it.

`build.py` stops if any chyron line is longer than `chyronMaxChars` (60 in the current file). It does not trim a line to make it fit.

## Weekly refresh

News has to be re-verified **Sunday night before the Monday show**. The last check is `show.disclaimer` in `obs-data.json` (copied to `show-notes/disclaimer.txt`). Read the **CONFIRM BEFORE AIR** lines in `run-of-show-monday.md` and in the generated `show-notes/segment-index.md` before anything goes on screen.

1. Re-check `run-of-show-monday.md`, `show-notes/segment-index.md`, and `call-ins.md`. Change `obs-data.json` (or `tools/show_plan.py`, then run it). Do not add a line you have not re-verified, and do not hand-edit the generated `.txt` files.
2. If the spoken script changed, edit `run-of-show-monday.md`. Segues live in `segues.md` and in `obs-data.json`.
3. `python scripts/build.py`
4. `python scripts/live.py list`, then `python scripts/live.py reset` so the open is the first block.

`social-calendar.md` is a draft calendar. Do not post from it until it is approved. `research.md` stays as context. It is not loaded on screen.

Schema v3 blocks are **flex** (trim or stretch), not a skippable/core split. `goto A` still jumps by letter. `skip` only jumps a block when `obs-data.json` still marks it `skippable`.

## Waves program

Waves is the daily tech briefing for **Waves with Wireless Nerd** (The Wireless Podcast). It covers three areas: wireless and Wi-Fi, networking, and overall tech. Its studio page runs on the same site as Drew in the Morning: https://ros.drewinthemorning.com/waves/. A program selector pill under the logo on both pages switches between `/` (Drew in the Morning) and `/waves/` (Waves).

`packet/waves.py` sits beside `packet/build_packet.py` and imports it, reusing the studio CSS/JS and story helpers. It never sends email. It never writes the morning-show chyron page, `docs/breaking.json`, `state/seen.json`, `docs/CNAME`, or `companion/ditm-showblocks.companionconfig`.

**Inputs**
- `packet/data/waves-YYYY-MM-DD.json` is the day's packet: `meta.date`, `lead` (a story id), and `sections.wireless`, `sections.networking`, `sections.tech`, `sections.community` (optional, for listener mail or the latest episode). Optional extras: `rundown` (segment clock; the default is about 25 minutes, A–F) and `gaps`. Each story has `id`, `title`, `source`, `published` (ISO date), `url`, `tldr` (2–3 sentences, from the article), `riff`, `hook` (120 characters or fewer), `energy` (1–5), and an optional `confirm` (shows **CONFIRM BEFORE AIR**). A story with no link gets flagged automatically.
- `waves-sources.md` is the source list. `waves-feeds.yml` holds the feeds that `tools/tech_wires.py` can list.
- `packet/assets/WAVES_logo.png` is the logo, cropped from the official cover art at wirelessnerd.net.

**Commands**

```bash
python3 tools/tech_wires.py --feeds waves-feeds.yml --hours 72 --limit 80 --text   # list candidates (read-only)
python3 packet/waves.py packet/data/waves-YYYY-MM-DD.json --check-links            # build into packet/out/
python3 packet/waves.py packet/data/waves-YYYY-MM-DD.json --check-links --publish  # build, sync docs/waves/, refresh the Waves Companion page
python3 scripts/live.py --show waves reset                                        # local plates in current/waves/
python3 -m unittest discover -s tests -p "test_*.py"
node tools/ui_test_waves.js docs/waves/index.html docs/index.html                  # headless UI check (puppeteer-core + Chrome)
node tools/ui_test_waves_chyron.js docs/waves/chyron.html docs/waves/index.html docs/waves/chyron-items.json
```

**Outputs**
- `packet/out/WAVES-briefing-<date>.{json,txt,-sources.txt,-email.html,-email-preview.html,-studio.html,-link-check.json}`
- `docs/waves/index.html` (studio), `chyron.html`, `chyron.json`, `chyron-items.json`, `assets/waves-bug.png`, `latest.json`, `latest.txt`, `packets/index.html`, and `packets/<date>/`
- `companion/waves-showblocks.companionconfig` (page 1 only), plus `waves-blocks.json`, `waves-button-table.md`, and `waves-obs-websocket-requests.json`

**Studio.** The studio is the same as DITM's:
- the last 7 days of `waves-*.json` merged, deduped with the newest copy winning
- red-X remove and restore
- search
- Show's done (aired/expired)
- used toggles
- collapsed full-width section bars
- phone and iPad layouts

Device state lives in `waves-*` localStorage keys, kept separate from DITM's `ditm-*`. Logging used stories to the repo uses the `waves-used-on-show` issue label.

**Chyron.** The on-air page is `https://ros.drewinthemorning.com/waves/chyron.html?topic=<secret>`. On the studio page, **Take control** asks for the studio password and unlocks that device. **Release control** forgets it. A `?wctl=` link still works. The password and the topic are not in this repo. OBS scene collection is `waves`; the Companion file is a page import onto page 1, named `Waves`, and it leaves every other Companion page alone. Local overlays are under `overlay/waves/` and read `current/waves/`. Setup, the Stream Deck import, and what still needs a pass on the real OBS PC are in [OBS-setup.md](OBS-setup.md) section 11.

**Email.** The email goes to `drew@drewlentz.com` only, never Jess. The subject is `Waves: Daily tech briefing, <Weekday, Month D, YYYY>`. The builder only writes `-email.html` (logo as `cid:waves-logo`) and a preview, and someone else sends it.

**Publish steps**
1. Pull the latest `main`.
2. Write `packet/data/waves-<date>.json` from fresh stories you have actually read. Run the build with `--check-links --publish`.
3. Commit `packet/waves.py` changes (if any), `packet/data/waves-<date>.json`, and `docs/waves/`. Open a PR and merge it to `main`.
4. Never commit `docs/breaking.json`, `state/seen.json`, `docs/CNAME`, or secrets.
5. Pages serves the result at `/waves/`.

To add the selector to an older, already-published DITM page without rebuilding it, run `python3 tools/add_progsel.py docs/index.html`. New DITM builds include the selector automatically.
