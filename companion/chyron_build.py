#!/usr/bin/env python3
"""Build docs/chyron.html (+ chyron.json): the news-style lower third for the OBS browser source.

The 12 blocks come from obs-data.json (the same source blocks.json is built from, via companion/build_companion.load_blocks),
plus each block's offset and length in the 60-minute show. The template is companion/chyron.template.html. Run by
companion/build_companion.py and by packet/build_packet.py (publish), so the daily refresh regenerates it.

    python3 companion/chyron_build.py [out_dir]      # default: docs/
"""
from __future__ import annotations
import base64, io, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import build_companion as bc  # noqa: E402


def chyron_data(obs: dict, expected_minutes: int | None = 60) -> dict:
    """Block plates for the DITM chyron. expected_minutes defaults to 60 so the morning show stays a 60-minute clock.
    Pass None to accept whatever length the segments add up to (they still have to start at offset 0)."""
    blocks = bc.load_blocks(obs)
    seg = {s["id"]: s for s in obs["segments"]}
    out = []
    for b in blocks:
        s = seg[b["id"]]
        prim, _, sec = b["chyron"].partition("\n")
        out.append({"index": b["index"], "letter": b["letter"], "color": b["color"], "offset": s["offsetMinutes"], "dur": s["durationMinutes"],
                    "headline": b["headline"], "kicker": prim, "sub": sec})
    return _pack(out, obs.get("generated", ""), expected_minutes)


def chyron_from_blocks(blocks: list[dict], generated: str = "", expected_minutes: int | None = None) -> dict:
    """Build chyron.json data from an arbitrary rundown. Offsets are the running sum of each block's dur minutes.
    Used by Waves (about 25 minutes, segments A–F). DITM keeps using chyron_data()."""
    out = []
    off = 0
    for i, b in enumerate(blocks):
        dur = int(b["dur"])
        if dur < 0:
            raise ValueError(f"block {b.get('letter', i)} duration must be >= 0")
        out.append({"index": i, "letter": str(b["letter"]), "color": str(b["color"]), "offset": off, "dur": dur,
                    "headline": str(b.get("headline") or ""), "kicker": str(b.get("kicker") or ""), "sub": str(b.get("sub") or "")})
        off += dur
    return _pack(out, generated, expected_minutes)


def _pack(out: list[dict], generated: str, expected_minutes: int | None) -> dict:
    total = sum(x["dur"] for x in out)
    if not out or out[0]["offset"] != 0:
        raise AssertionError("show must start at offset 0")
    if expected_minutes is not None:
        assert total == expected_minutes and out[0]["offset"] == 0, f"show must be {expected_minutes} minutes from offset 0"
    return {"generated": generated, "total": total, "blocks": out}


def bug_png() -> bytes:
    """The small DITM sun logo (white) shown bottom-right by the 'logo' command: cropped to its pixels, 340px tall (shown at 170px)."""
    from PIL import Image
    im = Image.open(ROOT / "logo" / "DITM_SunLogo_White.png").convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    h = 340
    im = im.resize((round(im.width * h / im.height), h), Image.LANCZOS)
    buf = io.BytesIO(); im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def logo_data_uri() -> str:
    return "data:image/png;base64," + base64.b64encode(bug_png()).decode()


def render_html(data: dict, template: str, logo_uri: str) -> str:
    j = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return template.replace("__DATA__", j).replace("__LOGO__", logo_uri)


def render(data: dict) -> str:
    t = (HERE / "chyron.template.html").read_text(encoding="utf-8")
    return render_html(data, t, logo_data_uri())


# Waves uses the same command page as DITM. Only the brand, the storage keys, and the browser-event name change,
# so a Waves OBS source can never be driven by a DITM 'ditm' event or a ditm-* localStorage key.
_WAVES_COLORS = (
    ("#3a6ea5", "#B01010"),
    ("#0b1a36", "#15171A"),
    ("#10294f", "#3A1214"),
    ("#ffd23f", "#FFD0D0"),
    ("#d6e3f5", "#E8E9E3"),
    ("#2a7de1", "#17544F"),
    ("#e4572e", "#B01010"),
    ("#c1121f", "#B01010"),
    ("#3b5b8a", "#6C727A"),
    ("#0a1530", "#15171A"),
)


def brand_waves_template(template: str) -> str:
    t = template
    t = t.replace(
        "DITM Chyron (OBS browser source, 1920x1080, transparent)",
        "WAVES Chyron (OBS browser source, 1920x1080, transparent)",
    )
    t = t.replace('alt="Drew in the Morning"', 'alt="Waves, the Wireless Podcast"')
    t = t.replace("window.DITM", "window.WAVES")
    t = t.replace("addEventListener('ditm'", "addEventListener('waves'")
    t = t.replace("ditm-chyron-", "waves-chyron-")
    for src, dst in _WAVES_COLORS:
        t = t.replace(src, dst)
    return t


def waves_bug_png(logo_path=None) -> bytes:
    """Waves wordmark with the white background knocked out, 340px tall (same slot as the DITM sun bug)."""
    from PIL import Image
    path = Path(logo_path) if logo_path else ROOT / "packet" / "assets" / "WAVES_logo.png"
    im = Image.open(path).convert("RGBA")
    pix = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = pix[x, y]
            if r >= 246 and g >= 246 and b >= 246:
                pix[x, y] = (r, g, b, 0)
    bbox = im.getchannel("A").getbbox()
    if bbox:
        im = im.crop(bbox)
    target_h = 340
    im = im.resize((max(1, round(im.width * target_h / im.height)), target_h), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def write_show(out_dir, data: dict, template: str, logo_png: bytes, bug_name: str, items: dict | None = None, items_meta: dict | None = None) -> list[str]:
    """Write chyron.html, chyron.json, and a bug PNG into out_dir. Optional chyron-items.json."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "chyron.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    uri = "data:image/png;base64," + base64.b64encode(logo_png).decode()
    (out / "chyron.html").write_text(render_html(data, template, uri), encoding="utf-8")
    (out / "assets").mkdir(exist_ok=True)
    (out / "assets" / bug_name).write_bytes(logo_png)
    written = [str(out / "chyron.html"), str(out / "chyron.json"), str(out / "assets" / bug_name)]
    if items is not None:
        payload = {"v": 1}
        if items_meta:
            for k in ("date", "generated"):
                if k in items_meta:
                    payload[k] = items_meta[k]
        payload["items"] = items
        (out / "chyron-items.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        written.append(str(out / "chyron-items.json"))
    return written


def write(out_dir, obs_path=None) -> list[str]:
    obs = json.loads(Path(obs_path or ROOT / "obs-data.json").read_text(encoding="utf-8"))
    data = chyron_data(obs)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    (out / "chyron.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "chyron.html").write_text(render(data), encoding="utf-8")
    (out / "assets").mkdir(exist_ok=True)
    (out / "assets" / "ditm-bug.png").write_bytes(bug_png())   # same image the page embeds; published for reuse
    return [str(out / "chyron.html"), str(out / "chyron.json"), str(out / "assets" / "ditm-bug.png")]


if __name__ == "__main__":
    print("\n".join(write(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs")))
