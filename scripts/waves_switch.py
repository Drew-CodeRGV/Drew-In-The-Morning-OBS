#!/usr/bin/env python3
"""Waves local switcher. Writes waves-live/ plates and current/waves/ text.

Never writes current/chyron*.txt, current/headline.txt, or the other DITM live files.
Run through scripts/live.py so the flag is the only new entry point:

    python scripts/live.py --show waves list
    python scripts/live.py --show waves next
    python scripts/live.py --show waves chyron next
    python scripts/live.py --show waves serve
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import obsio

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "packet") not in sys.path:
    sys.path.insert(0, str(ROOT / "packet"))
import waves  # noqa: E402

SCENE = "waves"
SHOW_PLATES = (
    {"id": "host", "primary": "Drew Lentz", "secondary": "The Wireless Nerd"},
    {"id": "socials", "primary": "thewirelesspodcast.com", "secondary": "YouTube, Apple, Spotify"},
)
CALL_PLATES = (
    {"id": "call-topic", "primary": "Send a topic", "secondary": "thewirelesspodcast.com"},
    {"id": "call-mail", "primary": "Listener mail", "secondary": "The Wireless Podcast"},
)


def main(root: Path, args: list[str], port_arg: str | None = None) -> int:
    if not args or args[0] in {"-h", "--help", "help"}:
        print("Waves switcher. Same commands as scripts/live.py, writing current/waves/.")
        print("  python scripts/live.py --show waves list|status|next|prev|goto|reset|chyron|headline|serve")
        return 0 if args else 2
    command, rest = args[0], args[1:]
    try:
        if command == "serve":
            port = int(port_arg or (rest[0] if rest else "8765"))
            import live
            base = f"http://127.0.0.1:{port}"
            return live.serve(root, port, [
                f"Waves lower third: {base}/overlay/waves/lower-third.html",
                f"Waves headline card: {base}/overlay/waves/headline-card.html",
                f"Waves pre-show: {base}/overlay/waves/preshow.html",
                f"Waves outro: {base}/overlay/waves/outro.html",
                f"Waves BRB: {base}/overlay/waves/brb.html",
            ])
        if port_arg is not None and command != "serve":
            print("ERROR: --port is only used with serve", file=sys.stderr)
            return 2
        if command == "repl":
            return repl(root)
        return dispatch(root, command, rest)
    except obsio.DataError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except BrokenPipeError:
        return 0


def dispatch(root: Path, command: str, rest: list[str]) -> int:
    playlist = ensure(root)
    state = normalize(load_state(root, playlist), playlist)
    segments = playlist["segments"]
    if command == "list":
        print(format_list(playlist, state))
        return 0
    if command == "status":
        state = refresh(root, playlist, state)
        print(describe(root, playlist, state))
        return 0
    if command == "next":
        return move(root, playlist, state, neighbor(segments, state, 1), "No next segment.")
    if command == "prev":
        return move(root, playlist, state, neighbor(segments, state, -1), "No previous segment.")
    if command == "goto":
        if len(rest) != 1:
            print("ERROR: goto needs a block letter or an order number", file=sys.stderr)
            return 2
        found = find(segments, rest[0])
        if found is None:
            print(f"ERROR: no segment matches {rest[0]!r}", file=sys.stderr)
            print(format_list(playlist, state), file=sys.stderr)
            return 1
        return move(root, playlist, state, found, "")
    if command == "skip":
        later = [s for s in segments if s["order"] > state["segmentOrder"] and not s["skippable"]]
        if not later:
            print("ERROR: no later non-skippable segment. Staying put.", file=sys.stderr)
            print(describe(root, playlist, refresh(root, playlist, state)))
            return 1
        return move(root, playlist, state, later[0], "")
    if command == "reset":
        if not segments:
            print("ERROR: playlist has no segments", file=sys.stderr)
            return 1
        return move(root, playlist, state, segments[0], "")
    if command == "chyron":
        return chyron(root, playlist, state, rest)
    if command == "headline":
        return headline(root, playlist, state, rest)
    print(f"ERROR: unknown command {command!r}", file=sys.stderr)
    return 2


def repl(root: Path) -> int:
    print("Waves switcher. Type help, or quit to leave.")
    while True:
        playlist = ensure(root)
        state = normalize(load_state(root, playlist), playlist)
        segment = segment_by_order(playlist, state["segmentOrder"])
        label = segment["title"] if segment else "no segment"
        prompt = segment["letter"] if segment else "-"
        try:
            line = input(f"[{prompt}] {label} > ")
        except EOFError:
            print()
            return 0
        parts = line.strip().split()
        if not parts:
            continue
        if parts[0] in {"quit", "exit", "q"}:
            return 0
        if parts[0] == "help":
            print("list status next prev goto reset skip chyron headline serve quit")
            continue
        dispatch(root, parts[0], parts[1:])


def ensure(root: Path) -> dict:
    packet = latest_packet(root)
    data = waves.normalize(json.loads(packet.read_text(encoding="utf-8")))
    week = waves.merge_week(data, str(root))
    plates = waves.chyron_blocks(data, week)
    stories = week["stories"]
    lead = waves.pick_lead(data, week)
    if lead:
        lead["_lead"] = True
    live_root = root / "waves-live"
    segments = []
    for index, block in enumerate(plates):
        letter = block["letter"]
        rundown = next(r for r in data["rundown"] if r.get("letter") == letter)
        picks = waves.rundown_picks(stories, lead, rundown)
        order = f"{index:02d}"
        token = obsio.safe_token(letter.lower(), "block")
        title_rel = f"waves-live/segment-titles/{order}-{token}.txt"
        obsio.atomic_write(root / title_rel, f"{rundown.get('title') or letter}\n")
        headlines = []
        if picks:
            for n, it in enumerate(picks, start=1):
                rel = f"waves-live/headlines/{order}-{token}-{n:02d}.txt"
                obsio.atomic_write(root / rel, f"{waves.bp.chy_trim(it.get('title') or '', 120)}\n")
                headlines.append(rel)
        else:
            rel = f"waves-live/headlines/{order}-{token}-01.txt"
            obsio.atomic_write(root / rel, f"{block['headline']}\n")
            headlines.append(rel)
        chyrons = []
        plates_for_block = [{"id": "block", "primary": block["headline"], "secondary": block["sub"]}]
        for n, it in enumerate(picks, start=1):
            sec = "CONFIRM BEFORE AIR" if waves._conf(it) else (it.get("source") or "")
            plates_for_block.append({
                "id": f"s{n}",
                "primary": waves.bp.chy_trim(it.get("title") or "", 100),
                "secondary": waves.bp.chy_trim(sec, 100),
            })
        for item in plates_for_block:
            rel = f"waves-live/chyrons/{order}-{token}-{obsio.safe_token(item['id'], 'chyron')}.txt"
            obsio.atomic_write(root / rel, obsio.chyron_body(item["primary"], item["secondary"]))
            chyrons.append({"id": item["id"], "file": rel})
        segments.append({
            "order": index,
            "letter": letter,
            "id": f"waves-{letter.lower()}",
            "title": rundown.get("title") or letter,
            "titleFile": title_rel,
            "headlines": headlines,
            "chyrons": [c["file"] for c in chyrons],
            "chyronIds": [c["id"] for c in chyrons],
            "skippable": bool(rundown.get("skippable")),
            "durationMinutes": block["dur"],
            "jessDropIn": False,
        })
    show = []
    for item in SHOW_PLATES:
        rel = f"waves-live/chyrons/show-{item['id']}.txt"
        obsio.atomic_write(root / rel, obsio.chyron_body(item["primary"], item["secondary"]))
        show.append({"id": item["id"], "file": rel})
    calls = []
    for item in CALL_PLATES:
        rel = f"waves-live/chyrons/call-{item['id']}.txt"
        obsio.atomic_write(root / rel, obsio.chyron_body(item["primary"], item["secondary"]))
        calls.append({"id": item["id"], "file": rel})
    meta = data.get("meta") or {}
    scenes = {
        "waves-live/scenes/show-title.txt": "Waves with Wireless Nerd\n",
        "waves-live/scenes/show-subtitle.txt": "The Wireless Podcast\n",
        "waves-live/scenes/episode-line.txt": f"{meta.get('dateLabel') or meta.get('date') or ''}\n",
        "waves-live/scenes/starts-at.txt": "Starts when you hit Start\n",
        "waves-live/scenes/account-list.txt": "thewirelesspodcast.com\n",
        "waves-live/scenes/brb-primary.txt": "Be right back\n",
        "waves-live/scenes/brb-secondary.txt": "What's new? What's now? What's next?\n",
    }
    for rel, text in scenes.items():
        obsio.atomic_write(root / rel, text)
    ticker_bits = []
    for key in waves.SEC_KEYS:
        for it in (stories.get(key) or [])[:4]:
            title = (it.get("title") or "").strip()
            if title:
                ticker_bits.append(title)
    obsio.atomic_write(root / "waves-live" / "ticker.txt", ("  •  ".join(ticker_bits) + "  •  \n") if ticker_bits else "")
    playlist = {
        "show": {"title": "Waves", "chyrons": show, "callChyrons": calls},
        "segments": segments,
        "source": str(packet),
    }
    obsio.atomic_write(live_root / "playlist.json", json.dumps(playlist, indent=2) + "\n")
    kept = { (root / rel).resolve() for rel in _playlist_files(playlist) }
    kept.add((live_root / "playlist.json").resolve())
    kept.add((live_root / "ticker.txt").resolve())
    for rel in scenes:
        kept.add((root / rel).resolve())
    for folder in ("chyrons", "headlines", "segment-titles", "scenes"):
        obsio.prune(live_root / folder, {p for p in kept if (live_root / folder) in p.parents or p.parent == (live_root / folder)})
    return playlist


def _playlist_files(playlist: dict) -> list[str]:
    files = []
    for item in playlist["show"]["chyrons"] + playlist["show"]["callChyrons"]:
        files.append(item["file"])
    for segment in playlist["segments"]:
        files.append(segment["titleFile"])
        files.extend(segment["headlines"])
        files.extend(segment["chyrons"])
    return files


def latest_packet(root: Path) -> Path:
    folder = root / "packet" / "data"
    files = sorted(p for p in folder.glob("waves-*.json") if "SAMPLE" not in p.name) if folder.is_dir() else []
    if not files:
        raise obsio.DataError(f"No packet/data/waves-YYYY-MM-DD.json under {root}")
    return files[-1]


def load_state(root: Path, playlist: dict) -> dict:
    path = root / "current" / "waves" / "state.json"
    initial = {"segmentOrder": 0, "headlineIndex": 0, "chyronIndex": 0, "chyronMode": "segment", "showChyronId": None, "callChyronIndex": 0}
    if not path.exists():
        return initial
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return initial
    return raw if isinstance(raw, dict) else initial


def normalize(state: dict, playlist: dict) -> dict:
    segments = playlist["segments"]
    if not segments:
        return {"segmentOrder": 0, "headlineIndex": 0, "chyronIndex": 0, "chyronMode": "segment", "showChyronId": None, "callChyronIndex": 0}
    order = state.get("segmentOrder")
    if not isinstance(order, int) or segment_by_order(playlist, order) is None:
        order = segments[0]["order"]
    segment = segment_by_order(playlist, order)
    assert segment is not None
    show_ids = [item["id"] for item in playlist["show"]["chyrons"]]
    call_items = playlist["show"]["callChyrons"]
    mode = "segment"
    chosen = None
    if state.get("chyronMode") == "show" and state.get("showChyronId") in show_ids:
        mode = "show"
        chosen = state.get("showChyronId")
    elif state.get("chyronMode") == "call" and call_items:
        mode = "call"
    return {
        "segmentOrder": order,
        "headlineIndex": _clamp(state.get("headlineIndex"), len(segment["headlines"])),
        "chyronIndex": _clamp(state.get("chyronIndex"), len(segment["chyrons"])),
        "chyronMode": mode,
        "showChyronId": chosen,
        "callChyronIndex": _clamp(state.get("callChyronIndex"), len(call_items)),
    }


def refresh(root: Path, playlist: dict, state: dict) -> dict:
    state = normalize(state, playlist)
    write_current(root, playlist, state)
    return state


def write_current(root: Path, playlist: dict, state: dict) -> None:
    dest = root / "current" / "waves"
    dest.mkdir(parents=True, exist_ok=True)
    segment = segment_by_order(playlist, state["segmentOrder"])
    if segment is None:
        raise obsio.DataError("Waves state points at a missing segment.")
    title = obsio.read_text(root / segment["titleFile"]).strip()
    obsio.atomic_write(dest / "segment-title.txt", f"{title}\n" if title else "")
    headline_lines = [obsio.read_text(root / rel).strip() for rel in segment["headlines"]]
    obsio.atomic_write(dest / "headlines.txt", ("\n".join(x for x in headline_lines if x) + "\n") if headline_lines else "")
    active = headline_lines[state["headlineIndex"]] if segment["headlines"] else ""
    obsio.atomic_write(dest / "headline.txt", f"{active}\n" if active else "")
    chyron_file = active_chyron(root, playlist, segment, state)
    if chyron_file is None:
        primary, secondary, body = "", "", ""
    else:
        body = obsio.read_text(chyron_file)
        if not body.endswith("\n"):
            body += "\n"
        primary, secondary = obsio.split_chyron(body)
    obsio.atomic_write(dest / "chyron.txt", body)
    obsio.atomic_write(dest / "chyron-primary.txt", f"{primary}\n" if primary else "")
    obsio.atomic_write(dest / "chyron-secondary.txt", f"{secondary}\n" if secondary else "")
    obsio.atomic_write(dest / "scene-hint.txt", f"{SCENE}\n")
    obsio.atomic_write(dest / "segment-meta.txt", meta(segment, state, primary, secondary))
    obsio.atomic_write(dest / "show-title.txt", "Waves with Wireless Nerd\n")
    obsio.atomic_write(dest / "show-subtitle.txt", "The Wireless Podcast\n")
    episode = root / "waves-live" / "scenes" / "episode-line.txt"
    obsio.atomic_write(dest / "episode-line.txt", episode.read_text(encoding="utf-8") if episode.exists() else "")
    obsio.atomic_write(dest / "starts-at.txt", "Starts when you hit Start\n")
    obsio.atomic_write(dest / "account-list.txt", "thewirelesspodcast.com\n")
    obsio.atomic_write(dest / "brb-primary.txt", "Be right back\n")
    obsio.atomic_write(dest / "brb-secondary.txt", "What's new? What's now? What's next?\n")
    ticker = root / "waves-live" / "ticker.txt"
    obsio.atomic_write(dest / "ticker.txt", ticker.read_text(encoding="utf-8") if ticker.exists() else "")
    obsio.atomic_write(dest / "state.json", json.dumps(state, indent=2) + "\n")


def active_chyron(root: Path, playlist: dict, segment: dict, state: dict) -> Path | None:
    if state["chyronMode"] == "call":
        items = playlist["show"]["callChyrons"]
        if items:
            return root / items[state["callChyronIndex"]]["file"]
    if state["chyronMode"] == "show" and state.get("showChyronId"):
        for item in playlist["show"]["chyrons"]:
            if item["id"] == state["showChyronId"]:
                return root / item["file"]
    if segment["chyrons"]:
        return root / segment["chyrons"][state["chyronIndex"]]
    return None


def meta(segment: dict, state: dict, primary: str, secondary: str) -> str:
    lines = [
        f"Block: {segment['letter']}",
        f"Order: {segment['order']}",
        f"Id: {segment['id']}",
        f"Title: {segment['title']}",
        f"Minutes: {segment['durationMinutes']}",
        f"Chyron: {state['chyronMode']}",
        f"Chyron primary: {primary}",
        f"Chyron secondary: {secondary}",
        f"Scene hint: {SCENE}",
    ]
    return "\n".join(lines) + "\n"


def describe(root: Path, playlist: dict, state: dict) -> str:
    segment = segment_by_order(playlist, state["segmentOrder"])
    if segment is None:
        return "No Waves segments."
    primary = (root / "current" / "waves" / "chyron-primary.txt").read_text(encoding="utf-8").strip()
    secondary = (root / "current" / "waves" / "chyron-secondary.txt").read_text(encoding="utf-8").strip()
    headline = (root / "current" / "waves" / "headline.txt").read_text(encoding="utf-8").strip()
    text = primary if not secondary else f"{primary} — {secondary}"
    return "\n".join([
        f"On {segment['letter']} · order {segment['order']} · {segment['title']}",
        f"  {segment['durationMinutes']} min suggested",
        f"  Headline {state['headlineIndex'] + 1}/{max(1, len(segment['headlines']))}: {headline or '(blank)'}",
        f"  Chyron {state['chyronMode']}: {text or '(blank)'}",
    ])


def move(root: Path, playlist: dict, state: dict, segment: dict | None, empty: str) -> int:
    if segment is None:
        print(f"ERROR: {empty}", file=sys.stderr)
        print(describe(root, playlist, refresh(root, playlist, state)))
        return 1
    state["segmentOrder"] = segment["order"]
    state["headlineIndex"] = 0
    state["chyronIndex"] = 0
    state["chyronMode"] = "segment"
    state["showChyronId"] = None
    state = refresh(root, playlist, state)
    print(describe(root, playlist, state))
    return 0


def chyron(root: Path, playlist: dict, state: dict, rest: list[str]) -> int:
    segment = segment_by_order(playlist, state["segmentOrder"])
    if segment is None:
        print("ERROR: no current segment", file=sys.stderr)
        return 1
    if not rest:
        print("ERROR: chyron needs next, prev, a number, or a show chyron id", file=sys.stderr)
        return 2
    show_ids = [item["id"] for item in playlist["show"]["chyrons"]]
    head = rest[0]
    if head == "show":
        if len(rest) != 2:
            print("ERROR: chyron show <id>", file=sys.stderr)
            return 2
        return use_show(root, playlist, state, rest[1], show_ids)
    if head == "call":
        return cycle_call(root, playlist, state, False)
    if head in {"next", "prev"}:
        if state["chyronMode"] == "call":
            return cycle_call(root, playlist, state, head == "prev")
        count = len(segment["chyrons"])
        if count == 0:
            print("ERROR: this segment has no chyrons", file=sys.stderr)
            return 1
        if state["chyronMode"] == "show":
            state["chyronIndex"] = 0 if head == "next" else count - 1
        elif head == "next":
            state["chyronIndex"] = (state["chyronIndex"] + 1) % count
        else:
            state["chyronIndex"] = (state["chyronIndex"] - 1) % count
        state["chyronMode"] = "segment"
        state["showChyronId"] = None
    elif head.isdigit():
        count = len(segment["chyrons"])
        number = int(head)
        if number < 1 or number > count:
            print(f"ERROR: this segment has {count} chyrons", file=sys.stderr)
            return 1
        state["chyronMode"] = "segment"
        state["chyronIndex"] = number - 1
        state["showChyronId"] = None
    elif head in show_ids and len(rest) == 1:
        return use_show(root, playlist, state, head, show_ids)
    else:
        print(f"ERROR: unknown chyron {head!r}. Show chyrons: {', '.join(show_ids)}", file=sys.stderr)
        return 1
    state = refresh(root, playlist, state)
    print(describe(root, playlist, state))
    return 0


def cycle_call(root: Path, playlist: dict, state: dict, backward: bool) -> int:
    items = playlist["show"]["callChyrons"]
    if not items:
        print("ERROR: no Waves call-in plates", file=sys.stderr)
        return 1
    if state.get("chyronMode") == "call":
        step = -1 if backward else 1
        state["callChyronIndex"] = (int(state.get("callChyronIndex") or 0) + step) % len(items)
    else:
        state["callChyronIndex"] = len(items) - 1 if backward else 0
    state["chyronMode"] = "call"
    state["showChyronId"] = None
    state = refresh(root, playlist, state)
    print(describe(root, playlist, state))
    return 0


def use_show(root: Path, playlist: dict, state: dict, identifier: str, show_ids: list[str]) -> int:
    if identifier not in show_ids:
        print(f"ERROR: no show chyron {identifier!r}. Choices: {', '.join(show_ids)}", file=sys.stderr)
        return 1
    state["chyronMode"] = "show"
    state["showChyronId"] = identifier
    state = refresh(root, playlist, state)
    print(describe(root, playlist, state))
    return 0


def headline(root: Path, playlist: dict, state: dict, rest: list[str]) -> int:
    segment = segment_by_order(playlist, state["segmentOrder"])
    if segment is None:
        print("ERROR: no current segment", file=sys.stderr)
        return 1
    count = len(segment["headlines"])
    if not rest or count == 0:
        print("ERROR: headline needs next, prev, or a number", file=sys.stderr)
        return 2
    head = rest[0]
    if head == "next":
        state["headlineIndex"] = (state["headlineIndex"] + 1) % count
    elif head == "prev":
        state["headlineIndex"] = (state["headlineIndex"] - 1) % count
    elif head.isdigit():
        number = int(head)
        if number < 1 or number > count:
            print(f"ERROR: this segment has {count} headlines", file=sys.stderr)
            return 1
        state["headlineIndex"] = number - 1
    else:
        print(f"ERROR: unknown headline command {head!r}", file=sys.stderr)
        return 2
    state = refresh(root, playlist, state)
    print(describe(root, playlist, state))
    return 0


def segment_by_order(playlist: dict, order: int) -> dict | None:
    for segment in playlist["segments"]:
        if segment["order"] == order:
            return segment
    return None


def neighbor(segments: list[dict], state: dict, step: int) -> dict | None:
    orders = [s["order"] for s in segments]
    try:
        index = orders.index(state["segmentOrder"])
    except ValueError:
        return segments[0] if segments else None
    target = index + step
    if target < 0 or target >= len(segments):
        return None
    return segments[target]


def find(segments: list[dict], token: str) -> dict | None:
    if token.isdigit():
        order = int(token)
        for segment in segments:
            if segment["order"] == order:
                return segment
        return None
    if len(token) == 1 and token.isalpha():
        letter = token.upper()
        matches = [s for s in segments if s.get("letter") == letter]
        return matches[0] if len(matches) == 1 else None
    for segment in segments:
        if segment["id"] == token or segment["id"].lower() == token.lower():
            return segment
    return None


def format_list(playlist: dict, state: dict) -> str:
    lines = []
    for segment in playlist["segments"]:
        marker = ">" if segment["order"] == state["segmentOrder"] else " "
        lines.append(f"{marker} {segment['letter']:<2} {segment['order']:>2}  {segment['durationMinutes']:>2} min  {segment['title']}")
    return "\n".join(lines)


def _clamp(value: object, count: int) -> int:
    if count <= 0:
        return 0
    try:
        index = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        index = 0
    return max(0, min(index, count - 1))
