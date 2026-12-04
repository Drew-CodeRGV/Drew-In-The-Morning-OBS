#!/usr/bin/env python3
"""Add the DITM/Waves program selector to already-published DITM studio pages
without rebuilding them (so scores, weather and timestamps stay as published).

    python3 tools/add_progsel.py docs/index.html docs/packets/2026-12-03/index.html

Idempotent: pages that already have the selector are left alone. New daily
builds get the selector from packet/build_packet.py directly.
"""
import re, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "packet"))
import build_packet as bp  # noqa: E402

def inject(html: str) -> str:
    if 'class="progsel"' in html:
        return html
    if '<div class="mc-id">' not in html or "</style>" not in html:
        raise ValueError("not a DITM studio page (no mc-id / style)")
    html = html.replace("</style>", bp.PROGSEL_CSS + "</style>", 1)
    m = re.search(r'<div class="mc-id">.*?<div class="mc-brand">.*?</div>\s*</div>', html, re.S)
    if not m:
        raise ValueError("mc-id block not found")
    block = m.group(0)
    new = '<div class="mc-idw">' + block + bp.program_selector_html("ditm") + "</div>"
    return html[:m.start()] + new + html[m.end():]

def main(paths):
    for p in paths:
        f = pathlib.Path(p)
        old = f.read_text(encoding="utf-8")
        new = inject(old)
        if new != old:
            f.write_text(new, encoding="utf-8")
            print("selector added:", p)
        else:
            print("already has selector:", p)

if __name__ == "__main__":
    main(sys.argv[1:] or ["docs/index.html"])
