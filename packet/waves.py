#!/usr/bin/env python3
"""Waves (The Wireless Podcast) daily tech briefing: studio dashboard, email, text.

A sibling of build_packet.py (Drew in the Morning). It reuses that builder's story helpers (hooks, energy,
synopsis trimming, remove ids, link check) and the studio CSS/JS (search, red-X remove, Show's done
aired/expired, used toggles, collapsed full-width section bars), with its own localStorage keys (waves-*)
so Waves state never collides with DITM state on the same site. DITM-only blocks (family calendar,
obituaries, chisme, RGV local, Jess, breaking watch, weather) are not part of Waves.

The Waves chyron is part of this build. It is a separate page (docs/waves/chyron.html) with Waves colors,
a Waves logo, waves-* storage keys, a 'waves' browser event, and a ?wctl= studio link. It never writes
docs/chyron.html, docs/chyron*.json, docs/breaking.json, state/seen.json, docs/CNAME, or the DITM Companion file.

    python3 packet/waves.py packet/data/waves-YYYY-MM-DD.json --check-links --publish

Outputs: packet/out/WAVES-briefing-<date>.{json,txt,-email.html,-email-preview.html,-studio.html,-sources.txt,-link-check.json}
         packet/out/docs/waves/{index.html,latest.json,latest.txt,packets/index.html,packets/<date>/...}
--publish also copies packet/out/docs/waves/ into the repo's docs/waves/ (served at https://ros.drewinthemorning.com/waves/).
Nothing here ever sends email or posts.
"""
from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_packet as bp  # noqa: E402

esc = bp.esc
PROGRAM = "waves"
SITE = "https://ros.drewinthemorning.com"
DASH_URL = SITE + "/waves/"
TZC = datetime.timezone(datetime.timedelta(hours=-6))
WEEK_DAYS = bp.WEEK_DAYS
EMAIL_TO = "drew@drewlentz.com"          # Waves emails go to Drew only (never Jess)
BRAND = {"name": "Waves", "full": "Waves with Wireless Nerd", "tagline": "The Wireless Podcast",
         "promise": "What's new? What's now? What's next?", "host": "Drew Lentz, the Wireless Nerd",
         "red": "#B01010", "ink": "#15171A", "paper": "#E8E9E3", "teal": "#17544F", "violet": "#4A4E8C",
         "links": [("Podcast site", "https://thewirelesspodcast.com"), ("Episodes", "https://wirelessnerd.buzzsprout.com/"),
                   ("YouTube", "https://www.youtube.com/@WirelessNerd"), ("Apple", "https://podcasts.apple.com/us/podcast/waves-with-wireless-nerd/id1715884691"),
                   ("Spotify", "https://open.spotify.com/show/1ENrL5YSqImwQpHQNipxAo")]}

# section key, title, bar colour, subtitle, nav label
SECTIONS = (
    ("wireless", "Wireless & Wi-Fi", "#B01010", "Wi-Fi 7/8 · 6 GHz · CBRS · cellular 5G/6G · satellite · spectrum · vendors · standards", "Wireless"),
    ("networking", "Networking Tech", "#17544F", "routers · switching · SD-WAN · fiber & BEAD · data center · security · open RAN · AI networking", "Networking"),
    ("tech", "Overall Tech", "#4A4E8C", "big tech · AI · gadgets · policy", "Tech"),
    ("community", "Listener & Community", "#5c6b7a", "the show, listener notes, events", "Community"),
)
SEC_KEYS = tuple(s[0] for s in SECTIONS)
SEC_NAME = {s[0]: s[1] for s in SECTIONS}

DEFAULT_RUNDOWN = [
    {"letter": "A", "title": "Cold open", "minutes": 1, "notes": "Hook from the lead story, then the Waves open: what's new, what's now, what's next."},
    {"letter": "B", "title": "Lead story", "minutes": 6, "section": "lead", "notes": "The day's lead: what happened, why it matters to people who build networks."},
    {"letter": "C", "title": "Wireless & Wi-Fi", "minutes": 8, "section": "wireless", "notes": "Top 3 wireless items; flag anything marked CONFIRM BEFORE AIR."},
    {"letter": "D", "title": "Networking tech", "minutes": 5, "section": "networking", "notes": "Top 2 networking items."},
    {"letter": "E", "title": "Overall tech", "minutes": 4, "section": "tech", "notes": "Quick hits from the wider tech world."},
    {"letter": "F", "title": "Community & close", "minutes": 1, "section": "community", "notes": "Listener notes, where to find the show, sign-off."},
]
RD_COLORS = ("#15171A", "#B01010", "#8C0C0C", "#17544F", "#4A4E8C", "#5c6b7a", "#3E434A", "#6C727A")

# localStorage/sessionStorage keys: every ditm-* key becomes waves-* so the two programs never share state.
_KEY_RE = re.compile(r"(['\"])ditm-")


def waves_js(js: str) -> str:
    js = _KEY_RE.sub(r"\1waves-", js)
    # "Log to repo" files a separate issue label/title so the DITM post-show job never picks up Waves items.
    js = js.replace("encodeURIComponent('used-on-show')", "encodeURIComponent('waves-used-on-show')")
    js = js.replace("encodeURIComponent('Used on show '+today())", "encodeURIComponent('Waves used on show '+today())")
    return js


def waves_control_js(js: str) -> str:
    """Studio control script for Waves. Storage keys are waves-*, and the link param is ?wctl= (never ?ctl=),
    so a DITM control link opened here cannot publish onto the DITM chyron topic."""
    js = waves_js(js)
    js = js.replace("window.ditmRos", "window.wavesRos")
    js = js.replace("window.ditmChy", "window.wavesChy")
    js = js.replace("window.ditmRemove", "window.wavesRemove")
    js = js.replace("window.ditmShowDone", "window.wavesShowDone")
    js = js.replace("ctl=", "wctl=")
    # Let the unlock step hand a topic to the existing store, or forget it, without a second copy of the link logic.
    js = js.replace(
        "window.wavesChy={send:send,linked:function(){return !!topic},state:function(){return last}};",
        "window.wavesChy={send:send,linked:function(){return !!topic},state:function(){return last},"
        "adopt:function(v){return applyLink(v)},"
        "release:function(){mem=null;try{localStorage.removeItem(LK)}catch(e){}topic=null;last=null;"
        "if(es){try{es.close()}catch(e2){}es=null}ui();return true}};",
        1,
    )
    return js


# ---------------------------------------------------------------- data
def fmt_date_label(iso: str) -> str:
    d = datetime.date.fromisoformat(iso)
    return f"{d.strftime('%A')}, {d.strftime('%B')} {d.day}, {d.year}"


def email_subject(iso: str) -> str:
    return f"Waves: Daily tech briefing, {fmt_date_label(iso)}"


def normalize(data: dict) -> dict:
    data = json.loads(json.dumps(data))
    m = data.setdefault("meta", {})
    if not m.get("date"):
        raise SystemExit("meta.date (YYYY-MM-DD) is required")
    m["program"] = PROGRAM
    m.setdefault("dateLabel", fmt_date_label(m["date"]))
    m["emailSubject"] = email_subject(m["date"])
    m["emailTo"] = EMAIL_TO
    m.setdefault("kicker", "Daily tech briefing")
    m["fileStem"] = f"WAVES-briefing-{m['date']}" + ("-SAMPLE" if m.get("sample") else "")
    secs = data.setdefault("sections", {})
    for k in SEC_KEYS:
        secs.setdefault(k, [])
        for it in secs[k]:
            if not (it.get("url") or bp._story_url(it)):
                it["confirm"] = it.get("confirm") or "NO VERIFIED LINK: CONFIRM BEFORE AIR"
    data.setdefault("rundown", DEFAULT_RUNDOWN)
    for i, r in enumerate(data["rundown"]):
        r.setdefault("letter", chr(65 + i))
        r.setdefault("color", RD_COLORS[i % len(RD_COLORS)])
    return data


def waves_file_for_day(root: str, day) -> str | None:
    iso = day.isoformat() if hasattr(day, "isoformat") else str(day)
    p = os.path.join(root, "packet", "data", f"waves-{iso}.json")
    return p if os.path.isfile(p) else None


def _tag(it, desk, pkt_day):
    it = dict(it)
    it["_desk"] = desk
    it["_packet_date"] = pkt_day
    dt = bp.story_when(it, pkt_day)
    it["_when"] = int(dt.timestamp()) if dt else 0
    it["_rmid"] = bp.story_remove_id(it)
    it["_date_tag"] = bp.story_date_tag(it, pkt_day)
    return it


def merge_week(data: dict, root: str, days: int = WEEK_DAYS) -> dict:
    """Today's Waves stories plus the prior (days-1) days of waves-*.json on disk. Dedupe by URL/headline,
    newest copy wins; stories published before the window drop off. Removed/aired/expired state lives on the
    device (localStorage), so nothing here deletes a story."""
    today = datetime.date.fromisoformat(data["meta"]["date"])
    start = today - datetime.timedelta(days=days - 1)
    found, missing = [], []
    per_day = []
    for off in range(days):
        d = today - datetime.timedelta(days=off)
        if off == 0:
            pkt = data
        else:
            p = waves_file_for_day(root, d)
            if not p:
                missing.append(d)
                continue
            try:
                pkt = json.load(open(p))
            except Exception:
                missing.append(d)
                continue
        found.append(d)
        per_day.append((d, pkt))
    out = {k: [] for k in SEC_KEYS}
    seen = {}
    for d, pkt in per_day:               # newest day first, so the first copy kept is the newest
        for k in SEC_KEYS:
            for it in (pkt.get("sections") or {}).get(k) or []:
                t = _tag(it, k, d.isoformat())
                when = bp.story_when(t, d)
                if when and when.date() < start:
                    continue
                key = bp.story_dedupe_key(t)
                if key[1] and key in seen:
                    continue
                seen[key] = True
                out[k].append(t)
    for k in SEC_KEYS:
        out[k] = bp.sort_stories_by_energy(out[k])
    return {"stories": out, "found": found, "missing": missing, "window": (start, today)}


def pick_lead(data: dict, week: dict):
    lid = (data.get("lead") or {}).get("id") if isinstance(data.get("lead"), dict) else data.get("lead")
    pool = [it for k in ("wireless", "networking", "tech") for it in week["stories"][k]]
    if lid:
        for it in pool:
            if it.get("id") == lid:
                return it
    return bp.pick_lead_story(pool, data["meta"]["date"])


# ---------------------------------------------------------------- studio page
WAVES_CSS = """
:root{--acc:#B01010;--link:#0b5cad}
#mc{background:#15171A}
#pin{background:#15171A}
.mc-id img{background:#fff}
.mc-brand b{color:#fff}
#lead.leadbox{background:linear-gradient(180deg,#fff3f3,#fde3e3);border-color:#B01010}
[data-theme=dark] #lead.leadbox{background:linear-gradient(180deg,#3a1414,#2a0e0e);border-color:#B01010;color:#f4f6f8}
.wv-ident{padding:8px max(12px,var(--sr)) 4px max(12px,var(--sl))}
.wv-ident .k{font-size:.75rem;letter-spacing:.14em;font-weight:800;color:#B01010;text-transform:uppercase}
.wv-ident .t{font-size:.85rem;color:var(--mut);font-weight:600}
.wv-ident .t a{font-weight:700}
.rd-bar{display:flex;height:34px;border-radius:8px;overflow:hidden;margin:4px 0 8px;border:1px solid var(--line)}
.rd-bar span{display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:.75rem;min-width:0;overflow:hidden;white-space:nowrap}
.rd-list{list-style:none;padding:0;margin:0;display:grid;gap:6px}
.rd-list li{border:2px solid var(--line);border-radius:10px;padding:6px 10px;background:var(--card)}
.rd-list li b.rl{display:inline-block;min-width:1.6em;text-align:center;color:#fff;border-radius:6px;padding:0 6px;margin-right:6px}
.rd-list li .rt{font-weight:800}.rd-list li .rm{color:var(--mut);font-weight:700;font-size:.85rem;margin-left:6px}
.rd-list li p{margin:4px 0 0;color:var(--mut);font-size:.9rem}
.rd-list li .rs{margin:4px 0 0;padding-left:18px;font-size:.9rem}
.rd-list li.islive{box-shadow:0 0 0 3px #1f9d55}
.wv-notes{font-size:.9rem;color:var(--mut)}
#ch-take[hidden],#ch-release[hidden]{display:none !important}
"""

# Ciphertext of the control topic. Produced offline (PBKDF2-SHA-256, 600000 iterations, AES-GCM).
# The password and the topic are not in this file. Swap WAVES_AUTH_JS to change how a device learns the topic.
WAVES_AUTH_SEAL = {
    "v": 1, "kdf": "PBKDF2", "hash": "SHA-256", "iter": 600000,
    "salt": "p7I0oGSi1swzEIy9EiDkXA==",
    "iv": "NXAs0nto9TzwxSMJ",
    "ct": "LWl1Uhcu19EO0GSrls2AMjpPBxVsqHGx1ElDzt5QCvRtaUDDTsO8xE4c7nunjCuZayD2yzk=",
}

# The only job of this script is to turn a credential into the control topic.
# Callers use window.wavesAuth.unlock(credential). A later Google login replaces this script
# and still resolves unlock() to the same kind of topic string.
WAVES_AUTH_JS = r"""
(function(){'use strict';
var SEAL=""" + json.dumps(WAVES_AUTH_SEAL, separators=(",", ":")) + r""";
function bytes(b64){var bin=atob(b64),out=new Uint8Array(bin.length);for(var i=0;i<bin.length;i++)out[i]=bin.charCodeAt(i);return out}
function openSeal(seal,password){
  if(!window.crypto||!crypto.subtle)return Promise.reject(new Error('no-webcrypto'));
  var iter=+seal.iter; if(!(iter>=100000&&iter<=5000000))return Promise.reject(new Error('iter'));
  return crypto.subtle.importKey('raw',new TextEncoder().encode(String(password)),'PBKDF2',false,['deriveKey']).then(function(mat){
    return crypto.subtle.deriveKey({name:'PBKDF2',salt:bytes(seal.salt),iterations:iter,hash:seal.hash||'SHA-256'},mat,{name:'AES-GCM',length:256},false,['decrypt']);
  }).then(function(key){
    return crypto.subtle.decrypt({name:'AES-GCM',iv:bytes(seal.iv)},key,bytes(seal.ct));
  }).then(function(buf){
    var topic=new TextDecoder().decode(buf).replace(/\s+/g,'').trim();
    if(!/^[A-Za-z0-9_-]{6,64}$/.test(topic))throw new Error('bad-topic');
    return topic;
  });
}
window.wavesAuth={
  id:'password',
  unlock:function(credential){
    var pw=credential&&typeof credential.password==='string'?credential.password:'';
    if(!pw)return Promise.reject(new Error('need-password'));
    return openSeal(SEAL,pw);
  },
  openSeal:function(seal,password){return openSeal(seal,password)}
};
})();
"""

WAVES_AUTH_UI_JS = r"""
(function(){var $=function(i){return document.getElementById(i)};
function openDlg(id){var d=$(id);if(!d)return;if(d.showModal){try{d.showModal()}catch(e){d.setAttribute('open','')}}else d.setAttribute('open','')}
function closeDlg(id){var d=$(id);if(!d)return;if(d.close){try{d.close()}catch(e){d.removeAttribute('open')}}else d.removeAttribute('open')}
function paint(){var on=!!(window.wavesChy&&window.wavesChy.linked&&window.wavesChy.linked());
  if($('ch-take'))$('ch-take').hidden=on;if($('ch-release'))$('ch-release').hidden=!on}
if($('ch-take'))$('ch-take').onclick=function(){if($('auth-msg'))$('auth-msg').textContent='';if($('auth-pw'))$('auth-pw').value='';openDlg('auth-dlg')};
if($('auth-x'))$('auth-x').onclick=function(){closeDlg('auth-dlg')};
if($('auth-go'))$('auth-go').onclick=function(){
  var pw=$('auth-pw')?$('auth-pw').value:'',msg=$('auth-msg');
  if(!window.wavesAuth||!window.wavesAuth.unlock){if(msg)msg.textContent='Control unlock is not on this page.';return}
  if(msg)msg.textContent='Checking\u2026';
  window.wavesAuth.unlock({password:pw}).then(function(topic){
    if($('auth-pw'))$('auth-pw').value='';
    if(window.wavesChy&&window.wavesChy.adopt&&window.wavesChy.adopt(topic)){if(msg)msg.textContent='';closeDlg('auth-dlg');paint()}
    else if(msg)msg.textContent='That password did not work.';
  }).catch(function(){if(msg)msg.textContent='That password did not work.'})};
if($('ch-release'))$('ch-release').onclick=function(){if(window.wavesChy&&window.wavesChy.release)window.wavesChy.release();paint()};
if($('auth-pw'))$('auth-pw').addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();if($('auth-go'))$('auth-go').click()}});
if($('auth-dlg'))$('auth-dlg').addEventListener('cancel',function(e){e.preventDefault();closeDlg('auth-dlg')});
paint();setInterval(paint,1000);
})();
"""

# Show clock for the Waves rundown. Same contract CHY_JS expects (window.wavesRos hold/resume/adopt/snap)
# but the length is data-showmin (the rundown), not a hard-wired 60-minute / 8:00 AM morning show.
WAVES_SHOW_JS = r"""
(function(){var b=document.getElementById('ssbtn');if(!b)return;
var SD=b.dataset.showdate,KEY='waves-showstart-v1:'+SD,mem={},$=function(i){return document.getElementById(i)};
var TOTAL=parseInt(document.body.getAttribute('data-showmin')||b.getAttribute('data-showmin')||'25',10)||25;
var store={get:function(k){try{var v=localStorage.getItem(k);return v===null?(mem[k]===undefined?null:mem[k]):v}catch(e){return mem[k]===undefined?null:mem[k]}},
 set:function(k,v){mem[k]=v;try{localStorage.setItem(k,v)}catch(e){}},del:function(k){delete mem[k];try{localStorage.removeItem(k)}catch(e){}}};
var parts=new Intl.DateTimeFormat('en-US',{timeZone:'America/Chicago',hourCycle:'h23',hour:'2-digit',minute:'2-digit',second:'2-digit'});
function ct(){var o={};parts.formatToParts(new Date()).forEach(function(p){if(p.type!=='literal')o[p.type]=parseInt(p.value,10)});return{h:o.hour%24,m:o.minute,s:o.second}}
function fmtp(m){m=Math.floor(m);var h=Math.floor(m/60)%24,mm=m%60;return (h%12||12)+':'+(mm<10?'0':'')+mm+' '+(h<12?'AM':'PM')}
var rows=[].slice.call(document.querySelectorAll('#rundown .rd-list li[data-off]')),start=null,holdS=0,heldAt=null,idle=false;
try{var o=JSON.parse(store.get(KEY)||'null');if(o){if(typeof o.startMin==='number')start=o.startMin;if(typeof o.holdS==='number')holdS=o.holdS;if(typeof o.heldAt==='number')heldAt=o.heldAt;if(o.idle)idle=true}}catch(e){}
function persist(){if(start===null&&heldAt===null&&!holdS&&!idle)store.del(KEY);else store.set(KEY,JSON.stringify({startMin:start,holdS:holdS,heldAt:heldAt,idle:!!idle}))}
var api=window.wavesRos={held:function(){return heldAt!==null},idle:function(){return !!idle},hold:function(at){if(heldAt===null){heldAt=at||Date.now();persist();paint()}},
 resume:function(at){if(heldAt!==null){holdS+=Math.round(((at||Date.now())-heldAt)/1000);heldAt=null;persist();paint()}},
 adopt:function(a){start=a.startMin;holdS=Math.round(a.holdS||0);heldAt=a.heldAt||null;if(a.idle)idle=true;else if(a.startMin!=null)idle=false;persist();paint()},
 snap:function(){return{start:start,holdS:holdS,heldAt:heldAt,idle:!!idle}},onStart:null,onStop:null,onChange:null};
function elSec(){if(start===null||idle)return null;var n=ct(),nowS=n.h*3600+n.m*60+n.s,el=nowS-start*60-holdS;if(heldAt!==null)el-=Math.floor((Date.now()-heldAt)/1000);return el}
function paint(){var el=elSec(),T=TOTAL*60,hit=null,left=0,active=el!==null;
 if(active){rows.forEach(function(r){var off=+r.dataset.off*60,dur=+r.dataset.dur*60;if(el>=off&&el<off+dur){hit=r;left=off+dur-el}})}
 rows.forEach(function(r){var on=r===hit;r.classList.toggle('islive',on);var d=r.closest('details');if(d&&on)d.classList.add('live');else if(d&&d.querySelectorAll('li.islive').length===0)d.classList.remove('live')});
 var ind=$('ssind'),lv=$('sslive');
 if(ind)ind.textContent=idle?'Stopped \u00B7 0:00':(start===null?'Not started':'Started '+fmtp(start))+(heldAt!==null&&!idle?' \u00B7 HELD':'');
 if(lv)lv.textContent=hit?((heldAt!==null?'HELD: ':'LIVE: ')+hit.dataset.letter+' \u00B7 '+hit.dataset.name+' \u00B7 '+Math.floor(left/60)+':'+('0'+left%60).slice(-2)+' left'):(active&&el>=T?'Show time is up ('+TOTAL+' min).':'');
 if(api.onChange)api.onChange()}
b.onclick=function(){var n=ct();start=n.h*60+n.m;holdS=0;heldAt=null;idle=false;persist();paint();if(api.onStart)api.onStart();
 var t=$('toast');if(t){t.textContent='Show start set to '+fmtp(start);t.className='on';setTimeout(function(){t.className=''},1800)}};
function openStop(){var d=$('stop-dlg');if(!d)return;if(d.showModal){try{d.showModal()}catch(e){d.setAttribute('open','')}}else d.setAttribute('open','')}
function closeStop(){var d=$('stop-dlg');if(!d)return;if(d.close){try{d.close()}catch(e){d.removeAttribute('open')}}else d.removeAttribute('open')}
function stopReset(){idle=true;start=null;holdS=0;heldAt=null;store.del(KEY);
 rows.forEach(function(r){r.classList.remove('islive')});var rd=$('rundown');if(rd)rd.classList.remove('live');
 var pill=$('mc-pill');if(pill){pill.textContent='STANDBY';pill.className='mcp stand'}
 persist();paint();if(api.onStop)api.onStop();
 var t=$('toast');if(t){t.textContent='Show stopped \u00B7 reset to 0:00';t.className='on';setTimeout(function(){t.className=''},1800)}}
if($('ssstop'))$('ssstop').onclick=openStop;
if($('stop-go'))$('stop-go').onclick=function(){closeStop();stopReset()};
if($('stop-no'))$('stop-no').onclick=closeStop;
if($('stop-dlg'))$('stop-dlg').addEventListener('cancel',function(e){e.preventDefault();closeStop()});
paint();setInterval(paint,1000);
})();
"""


def rundown_picks(stories: dict, lead, block: dict) -> list:
    sk = block.get("section")
    if sk == "lead" and lead:
        return [lead]
    if sk in stories:
        return [i for i in stories[sk] if not i.get("_lead")][: int(block.get("picks") or 3)]
    return []


def chyron_blocks(data: dict, week: dict) -> list:
    """One lower-third plate per rundown block. Offsets are applied later by chyron_from_blocks."""
    stories = week["stories"]
    lead = pick_lead(data, week)
    if lead:
        lead["_lead"] = True
    blocks = []
    for r in data["rundown"]:
        picks = rundown_picks(stories, lead, r)
        if picks:
            it = picks[0]
            headline = it.get("title") or r.get("title") or ""
            kicker = "LEAD" if r.get("section") == "lead" else (r.get("title") or "WAVES")
            bits = [it.get("source") or ""]
            if _conf(it):
                bits.append("CONFIRM BEFORE AIR")
            sub = " · ".join(x for x in bits if x)
        elif not r.get("section"):
            headline = BRAND["promise"]
            kicker = "WAVES"
            sub = BRAND["tagline"]
        else:
            headline = r.get("title") or "WAVES"
            kicker = "WAVES"
            sub = r.get("notes") or BRAND["tagline"]
        blocks.append({
            "letter": r.get("letter") or "?",
            "color": r.get("color") or "#15171A",
            "dur": int(r.get("minutes") or 0),
            "headline": bp.chy_trim(headline, 100) or (r.get("title") or "WAVES"),
            "kicker": bp.chy_trim(kicker, 44) or "WAVES",
            "sub": bp.chy_trim(sub, 118),
        })
    return blocks


def register_chyron_item(items: dict, sec: str, it: dict) -> str:
    """Id-only chyron item. Words live in chyron-items.json; the id is namespaced so it is not a DITM id."""
    title = it.get("title") or ""
    url = it.get("url") or bp._story_url(it) or ""
    tldr = bp.story_synopsis(it)
    unconf = bool(_conf(it))
    hl = bp.chy_trim(title, 100) or "Item"
    cid = bp.chy_id("waves|" + sec, title or hl, url)
    items[cid] = {
        "headline": hl,
        "line": bp.chy_line(tldr, it.get("source") or "", unconf),
        "kicker": bp.chy_trim((sec or "WAVES").upper(), 44),
    }
    return cid


def companion_blocks(data: dict, week: dict) -> list:
    """Stream Deck rows for Waves. Source names are applied by companion/build_waves_companion.py."""
    plates = chyron_blocks(data, week)
    titles = {r.get("letter"): r.get("title") or "" for r in data["rundown"]}
    out = []
    for i, b in enumerate(plates):
        title = titles.get(b["letter"]) or b["kicker"]
        secondary = b["sub"]
        chyron = b["headline"] if not secondary else f"{b['headline']}\n{secondary}"
        color = b["color"]
        out.append({
            "index": i,
            "letter": b["letter"],
            "id": f"waves-{b['letter'].lower()}",
            "title": title,
            "short": title.split(":", 1)[0][:14],
            "color": color,
            "colorInt": int(color.lstrip("#"), 16),
            "chyron": chyron,
            "headline": b["headline"],
            "scene": "Waves",
        })
    return out

HH_JS = r"""(function(){var pin=document.getElementById('pin');function hh(){document.documentElement.style.setProperty('--hh',(pin?pin.offsetHeight:0)+'px')}hh();addEventListener('resize',hh);if(window.ResizeObserver&&pin)new ResizeObserver(hh).observe(pin)})();"""


def _dtl(iso):
    if not iso:
        return ""
    try:
        s = str(iso)
        if len(s) == 10:
            d = datetime.date.fromisoformat(s)
            return d.strftime("%b ") + str(d.day)
        return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(TZC).strftime("%b %-d, %-I:%M %p CT")
    except Exception:
        return ""


def _conf(it):
    c = it.get("confirm")
    if not c:
        return ""
    if isinstance(c, list):
        return "; ".join(str(x) for x in c if x)
    return c if isinstance(c, str) else "CONFIRM BEFORE AIR"


def studio_html(data: dict, week: dict | None = None, archive_href: str | None = None) -> str:
    m = data["meta"]
    week = week or merge_week(data, ROOT)
    stories = week["stories"]
    lead = pick_lead(data, week)
    if lead:
        lead["_lead"] = True
    for k in SEC_KEYS:
        if stories[k]:
            stories[k][0]["_topen"] = True
    logo = bp.b64(os.path.join(HERE, "assets", "WAVES_logo.png"), "image/png")
    A = lambda url, text: f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(text)}</a>'
    CP = lambda url, label="Copy link": f'<button class="cp" type="button" data-url="{esc(url)}" title="{label}" aria-label="{label}">{label}</button>'
    chy_items: dict = {}

    def card(it, sec_name, k):
        url = it.get("url") or bp._story_url(it)
        pc = bp.punch_card(it)
        conf = _conf(it)
        meta = " · ".join(x for x in (it.get("source", ""), _dtl(it.get("published"))) if x)
        tldr = bp.story_synopsis(it)
        riff = it.get("riff") or it.get("angle") or ""
        hook = pc["hook"]
        rmid = it.get("_rmid") or bp.story_remove_id(it)
        pills = "".join(f'<span class="pill">{esc(p)}</span>' for p in (it.get("tags") or [])[:3])
        tag = f'<span class="dtg">{esc(it.get("_date_tag") or "")}</span>' if it.get("_date_tag") else ""
        extra_links = "".join(f'<li>{A(l["url"], l.get("label") or l["url"])}</li>' for l in (it.get("links") or [])
                              if isinstance(l, dict) and str(l.get("url", "")).startswith("http") and l.get("url") != url)
        extra = (f'<ul class="wv-notes">{extra_links}</ul>' if extra_links else "") + (f'<p class="wv-notes"><b>Note:</b> {esc(it["note"])}</p>' if it.get("note") else "")
        hay = " ".join(x for x in (hook, it.get("title", ""), meta, tldr, riff, conf, sec_name, " ".join(it.get("tags") or [])) if x)
        cls = "item trn tc" + ((" " + pc["cls"]) if pc["cls"] else "")
        cid = register_chyron_item(chy_items, sec_name, it)
        acts = bp.chy_btn(cid, it.get("title") or "") + (CP(url) if url else "") + bp.use_btn(sec_name, it.get("title", ""), url, rmid)
        head = A(url, it.get("title", "")) if url else esc(it.get("title", ""))
        hk = f'<p class="hook">{esc(hook)}</p>' if hook and hook.strip().lower() != (it.get("title") or "").strip().lower() else ""
        cf = f' <span class="cf">CONFIRM BEFORE AIR</span><span class="src">{esc(conf)}</span>' if conf else ""
        td = f'<p class="tldr">{esc(tldr)}</p>' if tldr else ""
        rf = f'<p class="ang"><b>On-air take:</b> {esc(riff)}</p>' if riff else ""
        return (f'<div class="{cls}" data-ord="{k}" data-sc="0" data-en="{int(pc["energy"])}" data-rmid="{esc(rmid)}" data-when="{int(it.get("_when") or 0)}" data-q="{esc(hay)}">'
                f'<button type="button" class="rmx" data-rmid="{esc(rmid)}" aria-label="Remove story" title="Remove story">×</button>'
                f'<div class="tx">{hk}<b class="hd">{head}</b><div class="meta">{pills}{tag}<span class="src">{esc(meta)}</span>{pc["badges"]}'
                f'<span class="upill">USED</span><span class="apill">AIRED</span><span class="xpill">EXPIRED</span> <button type="button" class="sd-restore">Restore</button>{cf}</div>'
                f'{td}{rf}{extra}</div><div class="acts">{acts}</div></div>')

    def grid(cards, empty):
        return '<div class="sortbox">' + ("".join(cards) or f'<p class="mut noev">{esc(empty)}</p>') + "</div>"

    def sec(id_, color, title, sub, body, count="", badges=""):
        cnt = f'<span class="cnt" id="cnt-{id_}">{esc(count)}</span>' if count != "" else ""
        return (f'<details class="sec" id="{id_}"><summary style="background:{color}" title="{esc(title)}"><span class="st"><span class="tt"><span class="tn">{esc(title)}</span><small>{esc(sub)}</small></span></span>'
                f'<span class="sm">{cnt}{badges}</span></summary><div class="body">{body}</div></details>')

    # lead banner
    lead_h = ""
    if lead:
        url = lead.get("url") or bp._story_url(lead)
        hook = bp.story_hook(lead)
        same = hook and hook.strip().lower() == (lead.get("title") or "").strip().lower()
        bits = " · ".join(x for x in (SEC_NAME.get(lead.get("_desk"), ""), lead.get("source", ""), lead.get("_date_tag", "")) if x)
        lconf = _conf(lead)
        lead_h = (f'<div id="lead" class="leadbox"><p class="leadk">Lead with this {bp.energy_badge_html(lead)}</p>'
                  + (f'<p class="hook">{esc(hook)}</p>' if hook and not same else "")
                  + f'<p class="leadhd">{A(url, lead["title"]) if url else esc(lead["title"])}</p><p class="leadmeta">{esc(bits)}</p>'
                  + (f'<p class="tldr">{esc(bp.story_synopsis(lead))}</p>' if bp.story_synopsis(lead) else "")
                  + (f'<p class="leadmeta"><span class="cf">CONFIRM BEFORE AIR</span> {esc(lconf)}</p>' if lconf else "") + "</div>")

    # rundown / segment clock
    rd = data["rundown"]
    show_min = sum(int(r.get("minutes") or 0) for r in rd)
    total = show_min or 1
    off, rows, bar = 0, [], []
    for r in rd:
        mins = int(r.get("minutes") or 0)
        bar.append(f'<span style="width:{mins / total * 100:.3f}%;background:{r["color"]}" title="{esc(r["title"])} · {mins}m">{esc(r["letter"])}</span>')
        picks = rundown_picks(stories, lead, r)
        pl = "".join(f'<li>{esc(i.get("title", ""))}{" (CONFIRM)" if i.get("confirm") else ""}</li>' for i in picks)
        rows.append(f'<li data-off="{off}" data-dur="{mins}" data-letter="{esc(r["letter"])}" data-name="{esc(r["title"])}" data-color="{esc(r["color"])}">'
                    f'<b class="rl" style="background:{r["color"]}">{esc(r["letter"])}</b><span class="rt">{esc(r["title"])}</span>'
                    f'<span class="rm">{off}:00–{off + mins}:00 · {mins} min</span>' + (f'<p>{esc(r["notes"])}</p>' if r.get("notes") else "")
                    + (f'<ol class="rs">{pl}</ol>' if pl else "") + "</li>")
        off += mins
    rundown_h = (f'<p class="mut">Suggested podcast segment clock, about {total} minutes. Flex it: trim or stretch any block. '
                 f'Story picks are the top-energy items in each section today.</p><div class="rd-bar" role="img" aria-label="Segment clock">{"".join(bar)}</div><ol class="rd-list">{"".join(rows)}</ol>')

    body = [lead_h, sec("rundown", "#15171A", "Show Rundown", f"segment clock · about {total} min", rundown_h, count=f"{len(rd)} segments")]
    for key, title, color, sub, _nav in SECTIONS:
        items = stories[key]
        n_cf = sum(1 for i in items if i.get("confirm"))
        badges = f'<span class="cf">{n_cf} CONFIRM</span>' if n_cf else ""
        empty = "No stories loaded today. Nothing is made up to fill this section."
        body.append(sec(key, color, title, sub, grid([card(i, title, k) for k, i in enumerate(items)], empty),
                        count=(f"{len(items)} stor{'y' if len(items) == 1 else 'ies'}" if items else "No stories today"), badges=badges))
    used_body = ('<ul id="usedul"></ul><p class="mut">Tap the box next to any story when it is used on the show. Marks stay on this device until cleared. '
                 '"Log to repo" opens a pre-filled GitHub issue (label waves-used-on-show). Nothing posts by itself.</p>')
    body += [sec("used", "#1f9d55", "Used on Show", "running list · no repeats", used_body, count="0 used"),
             sec("aired", "#1f9d55", "Aired", "ticked off during the show — individually restorable", '<div class="sortbox" id="aired-box"></div>', count="None yet"),
             sec("expired", "#5c6b7a", "Expired", "on the board but not ticked, after Show's done — individually restorable", '<div class="sortbox" id="expired-box"></div>', count="None yet")]

    nav = "".join(f'<a href="#{i}" data-jump="{i}">{esc(t)}</a>' for i, t in
                  (("lead", "Lead"), ("rundown", "Rundown")) + tuple((s[0], s[4]) for s in SECTIONS) + (("used", "Used list"), ("aired", "Aired"), ("expired", "Expired")))
    dialogs = (
        '<div id="gp">'
        '<dialog id="g-dlg" class="dlg" aria-labelledby="g-ttl"><div class="dlg-h"><h3 id="g-ttl">Guest on the chyron</h3><button id="g-x" class="dlg-x" type="button" aria-label="Close">×</button></div><div class="dlg-b">'
        '<label>Name<input id="g-name" type="text" maxlength="60" autocomplete="off" placeholder="Guest name"></label>'
        '<label>Title<input id="g-title" type="text" maxlength="80" autocomplete="off" placeholder="Title or role"></label>'
        '<label>Blurb<input id="g-blurb" type="text" maxlength="140" autocomplete="off" placeholder="One line about them"></label>'
        '<div class="dlg-a"><button id="g-show" type="button">Show guest on chyron</button><button id="g-hide" type="button">Hide</button></div>'
        '<p id="gp-msg" class="gpm" aria-live="polite"></p></div></dialog>'
        '<dialog id="c-dlg" class="dlg" aria-labelledby="c-ttl"><div class="dlg-h"><h3 id="c-ttl">On the phone</h3><button id="c-x" class="dlg-x" type="button" aria-label="Close">×</button></div><div class="dlg-b">'
        '<label>Name<input id="c-name" type="text" maxlength="60" autocomplete="off" placeholder="Caller name"></label>'
        '<label>Title<input id="c-title" type="text" maxlength="80" autocomplete="off" placeholder="Title or where they are"></label>'
        '<label>Photo link<input id="c-photo" type="url" maxlength="1000" autocomplete="off" placeholder="https://…"></label>'
        '<div class="dlg-a"><label class="upl">Upload photo<input id="c-file" type="file" accept="image/*"></label><img id="c-prev" alt="" hidden><span id="c-up" class="gpm"></span></div>'
        '<div class="dlg-a"><button id="c-go" type="button">Bring caller on</button><button id="c-show" type="button">Show</button><button id="c-hide" type="button">Hide caller</button></div>'
        '<p id="c-msg" class="gpm" aria-live="polite"></p></div></dialog>'
        '<dialog id="link-dlg" class="dlg" aria-labelledby="link-ttl"><div class="dlg-h"><h3 id="link-ttl">Link this device</h3><button id="link-x" class="dlg-x" type="button" aria-label="Close">×</button></div><div class="dlg-b">'
        '<p>This device isn\u2019t linked to the Waves chyron yet. Open the studio once from the Waves control link (the address with <code>?wctl=</code> in it) and this device will remember it. A Drew in the Morning <code>?ctl=</code> link does not link this page. You can also paste the Waves link code here.</p>'
        '<label>Link code<input id="link-code" type="text" autocomplete="off" spellcheck="false" placeholder="Paste the Waves link code"></label>'
        '<div class="dlg-a"><button id="link-go" type="button">Link</button></div></div></dialog>'
        '<dialog id="auth-dlg" class="dlg" aria-labelledby="auth-ttl"><div class="dlg-h"><h3 id="auth-ttl">Take control</h3><button id="auth-x" class="dlg-x" type="button" aria-label="Close">×</button></div><div class="dlg-b">'
        '<p>Type the studio password to drive the Waves chyron from this device. The password stays on this device only long enough to unlock. A <code>?wctl=</code> link still works if you already have one.</p>'
        '<label>Password<input id="auth-pw" type="password" autocomplete="current-password" maxlength="200"></label>'
        '<div class="dlg-a"><button id="auth-go" type="button">Take control</button></div>'
        '<p id="auth-msg" class="gpm" aria-live="polite"></p></div></dialog>'
        '<dialog id="stop-dlg" class="dlg" aria-labelledby="stop-ttl" aria-describedby="stop-msg"><div class="dlg-h"><h3 id="stop-ttl">Stop the show?</h3><button id="stop-x" class="dlg-x" type="button" aria-label="Cancel">×</button></div><div class="dlg-b">'
        '<p id="stop-msg">Stop the show and reset to 0:00?</p>'
        '<div class="dlg-a"><button id="stop-go" type="button">Stop &amp; reset</button><button id="stop-no" type="button">Cancel</button></div></div></dialog>'
        '<dialog id="done-dlg" class="dlg" aria-labelledby="done-ttl" aria-describedby="done-msg"><div class="dlg-h"><h3 id="done-ttl">Show\'s done?</h3>'
        '<button id="done-x" class="dlg-x" type="button" aria-label="Cancel">×</button></div><div class="dlg-b">'
        '<p id="done-msg">Mark ticked stories as Aired and every other story still on the board as Expired? You can undo.</p>'
        '<div class="dlg-a"><button id="done-go" type="button">Show\'s done</button><button id="done-no" type="button">Cancel</button></div></div></dialog></div>'
    )
    mcbar = (f'<div id="mc"><div class="mc-idw"><div class="mc-id"><img src="{logo}" alt="Waves, the Wireless Podcast"><div class="mc-brand"><b>WAVES · THE WIRELESS PODCAST</b>'
             f'<span id="mc-sub">{esc(m["dateLabel"])}</span></div></div>{bp.program_selector_html(PROGRAM)}</div>'
             f'<div id="minibar" class="mc-status"><span id="mc-pill" class="mcp stand">STANDBY</span>'
             f'<span id="sslive" aria-live="off"></span><span id="ssind" aria-live="polite">Not started</span><span id="chst" aria-live="polite"></span></div>'
             f'<div id="chy" class="mc-ops">'
             f'<button id="ssbtn" type="button" data-showdate="{esc(m["date"])}" data-showmin="{show_min}" aria-label="Set show start to now">Start</button>'
             f'<button id="chhold" type="button" aria-pressed="false" title="Hold freezes the current topic and the show clock; Resume carries on and pushes the later topics back">Hold</button>'
             f'<button id="ssstop" type="button" title="Stop the show and reset to 0:00" aria-label="Stop the show and reset to 0:00" aria-haspopup="dialog" aria-controls="stop-dlg">Stop</button>'
             f'<button id="chprev" type="button">Prev</button><button id="chnext" type="button">Next</button><button id="chclr" type="button">Clear</button>'
             f'<button id="ch-take" type="button" title="Unlock chyron control on this device">Take control</button>'
             f'<button id="ch-release" type="button" hidden title="Forget chyron control on this device">Release control</button>'
             f'<button id="mc-guest" type="button">Guest</button><button id="mc-caller" type="button">Caller</button><button id="mc-logo" type="button">Logo</button>'
             f'<button id="showdone" type="button" title="Mark ticked stories as Aired and the rest as Expired" aria-label="Show is done" aria-haspopup="dialog" aria-controls="done-dlg">Show\'s done</button>'
             f'<details id="mc-more"><summary aria-label="More controls">More</summary><div class="mc-more-p">'
             f'<button id="theme" type="button" title="Toggle dark/light">Dark / Light</button><button id="smaller" type="button">A−</button><button id="bigger" type="button">A+</button>'
             f'<button id="expand" type="button">Expand all</button><button id="collapse" type="button">Collapse all</button>'
             f'<button id="sortbtn" type="button" title="Order stories by energy, newest, or editorial order">Sort: Energy</button>'
             f'<button id="rm-show" type="button">Show removed (0)</button><button id="rm-restore" type="button">Restore all</button>'
             f'<button id="chlink" type="button" class="chlink" title="Link this page to the Waves OBS chyron">Link chyron</button>'
             f'<a href="#top" data-jump="top" aria-label="Back to top">Top ↑</a></div></details></div></div>')
    usedbar = (f'<div id="usedbar" data-repo="{bp.REPO}"><span class="ubl">Used today <b id="ucount">0</b></span><span id="ustatus"></span>'
               '<span class="ubb"><button id="ulog" type="button">Log to repo</button><button id="ucopy" type="button">Copy list</button><button id="uclear" type="button">Clear</button></span></div>')
    wk = week
    win = f'{wk["window"][0].strftime("%b %-d")}–{wk["window"][1].strftime("%b %-d")}'
    links = " · ".join(A(u, t) for t, u in BRAND["links"])
    arch = f'<p><a href="{esc(archive_href)}">All past Waves briefings</a></p>' if archive_href else ""
    chk = data.get("linkCheck")
    ident = (f'<header id="top" class="wv-ident"><div class="k">Studio page · {esc(m["kicker"])}{(" · " + esc(m.get("sampleLabel") or "SAMPLE")) if m.get("sample") else ""}</div>'
             f'<div class="t">{esc(BRAND["full"])} · {esc(BRAND["promise"])} · Stories from {esc(win)} (7-day board) · {links}</div></header>')
    # Show clock first (window.wavesRos), then the chyron link. wctl= is the only topic param this page reads.
    js = (f"<script>{waves_control_js(bp.STUDIO_JS)}</script><script>{waves_control_js(bp.SEARCH_JS)}</script>"
          f"<script>{WAVES_SHOW_JS}</script><script>{waves_control_js(bp.CHY_JS)}</script>"
          f"<script>{WAVES_AUTH_JS}</script><script>{WAVES_AUTH_UI_JS}</script>"
          f"<script>{waves_control_js(bp.REMOVE_JS)}</script><script>{waves_control_js(bp.SHOWDONE_JS)}</script>"
          f"<script>{waves_control_js(bp.TLDR_JS)}</script><script>{HH_JS}</script>")
    foot = (f'<footer>{arch}Every story links to its source and opens in a new tab. CONFIRM BEFORE AIR = verify first. '
            f'Waves keeps its own marks (waves-* on this device), separate from Drew in the Morning. '
            f'Take control unlocks this device with the studio password. A <code>?wctl=</code> link still works. '
            f'The on-air page is <code>/waves/chyron.html?topic=</code>. '
            f'No trackers, no external scripts or fonts.'
            + (f' Links checked {esc(chk["date"])}: {chk["ok"]} ok, {chk["blocked"]} bot-blocked, {chk["dead"]} dead.' if chk else "") + "</footer>")
    data["_wavesChyItems"] = chy_items
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
            f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data: https:; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; connect-src https://ntfy.sh http://127.0.0.1:*">'
            f'<title>{esc(m["emailSubject"])} · Studio</title><style>{bp.STUDIO_CSS}{bp.STUDIO_CSS2}{bp.PROGSEL_CSS}{WAVES_CSS}</style></head>'
            f'<body data-program="waves" data-showdate="{esc(m["date"])}" data-showmin="{show_min}"><div id="pin">{mcbar}'
            f'<div id="find"><label class="sr-only" for="q">Search stories and keywords</label><input id="q" type="search" placeholder="Search stories and keywords" autocomplete="off" autocorrect="off" spellcheck="false" enterkeyhint="search" inputmode="search"><button id="q-x" type="button" hidden aria-label="Clear search">Clear</button><span id="q-n" aria-live="polite"></span></div></div>'
            f'{dialogs}{ident}{usedbar}<nav>{nav}</nav><main>{"".join(body)}</main>{foot}<div id="toast" role="status"></div>{js}</body></html>')


# ---------------------------------------------------------------- email + text
def email_html(data: dict, preview: bool = False) -> str:
    m = data["meta"]
    week = data.get("_weekStories") or {k: data["sections"].get(k) or [] for k in SEC_KEYS}
    logo = bp.b64(os.path.join(HERE, "assets", "WAVES_logo.png"), "image/png") if preview else "cid:waves-logo"
    lead = data.get("_leadItem")
    F = "font-family:Arial,Helvetica,sans-serif"

    def story(it):
        url = it.get("url") or bp._story_url(it)
        meta = " · ".join(x for x in (it.get("source", ""), _dtl(it.get("published"))) if x)
        conf = _conf(it)
        hook = bp.story_hook(it)
        return (f'<tr><td style="padding:8px 0;border-top:1px solid #C6C8C0;{F}">'
                + (f'<div style="font-weight:700;color:#15171A;font-size:14px">{esc(hook)}</div>' if hook and hook.lower() != it.get("title", "").lower() else "")
                + f'<div style="font-size:15px;font-weight:700"><a href="{esc(url)}" style="color:#0b5cad">{esc(it.get("title", ""))}</a></div>'
                + f'<div style="font-size:12px;color:#6C727A">{esc(meta)}</div>'
                + (f'<div style="font-size:13px;color:#15171A;margin-top:3px">{esc(bp.story_synopsis(it))}</div>' if bp.story_synopsis(it) else "")
                + (f'<div style="font-size:12px;color:#B01010;font-weight:700;margin-top:3px">CONFIRM BEFORE AIR: {esc(conf)}</div>' if conf else "")
                + "</td></tr>")
    parts = [f'<tr><td style="padding:12px 0;{F}"><img src="{logo}" width="150" alt="Waves, the Wireless Podcast" style="display:block;border:0"></td></tr>',
             f'<tr><td style="{F};font-size:20px;font-weight:800;color:#15171A">{esc(m["emailSubject"])}</td></tr>',
             f'<tr><td style="{F};font-size:14px;padding:6px 0 10px"><a href="{DASH_URL}" style="color:#B01010;font-weight:700">Open the Waves studio dashboard</a></td></tr>']
    if lead:
        parts.append(f'<tr><td style="{F};font-size:12px;font-weight:800;color:#B01010;letter-spacing:1px;padding-top:6px">LEAD WITH THIS</td></tr>')
        parts.append(story(lead))
    for key, title, color, _s, _n in SECTIONS:
        items = [i for i in (data["sections"].get(key) or [])]
        if not items:
            continue
        parts.append(f'<tr><td style="{F};font-size:13px;font-weight:800;color:#fff;background:{color};padding:6px 10px;margin-top:10px">{esc(title.upper())}</td></tr>')
        parts += [story(i) for i in items]
    rd = " · ".join(f'{r["letter"]} {r["title"]} {r["minutes"]}m' for r in data["rundown"])
    parts.append(f'<tr><td style="{F};font-size:12px;color:#3E434A;padding-top:12px"><b>Rundown:</b> {esc(rd)}</td></tr>')
    parts.append(f'<tr><td style="{F};font-size:11px;color:#6C727A;padding-top:12px">Waves with Wireless Nerd · {esc(BRAND["promise"])} · Built {esc(data.get("generatedAt", ""))}. Every item links to its source; CONFIRM BEFORE AIR means verify first.</td></tr>')
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{esc(m["emailSubject"])}</title></head><body style="margin:0;background:#E8E9E3">'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#E8E9E3"><tr><td align="center" style="padding:12px">'
            f'<table role="presentation" width="640" cellpadding="0" cellspacing="0" style="max-width:640px;width:100%;background:#F4F4F0;padding:0 16px">{"".join(parts)}</table></td></tr></table></body></html>')


def txt(data: dict) -> str:
    m = data["meta"]
    out = [m["emailSubject"], "=" * len(m["emailSubject"]), f"Dashboard: {DASH_URL}", ""]
    lead = data.get("_leadItem")

    def one(it):
        url = it.get("url") or bp._story_url(it)
        lines = [f'* {it.get("title", "")}', f'  {it.get("source", "")} · {it.get("published", "")} · energy {bp.story_energy(it)}', f"  {url}"]
        if bp.story_hook(it):
            lines.append(f"  Hook: {bp.story_hook(it)}")
        if bp.story_synopsis(it):
            lines.append(f"  TL;DR: {bp.story_synopsis(it)}")
        if it.get("riff"):
            lines.append(f'  Take: {it["riff"]}')
        if _conf(it):
            lines.append(f"  CONFIRM BEFORE AIR: {_conf(it)}")
        return "\n".join(lines)
    if lead:
        out += ["LEAD WITH THIS", one(lead), ""]
    for key, title, *_ in SECTIONS:
        items = data["sections"].get(key) or []
        if items:
            out += [title.upper()] + [one(i) for i in items] + [""]
    out.append("RUNDOWN")
    out += [f'{r["letter"]}. {r["title"]} ({r["minutes"]} min){": " + r["notes"] if r.get("notes") else ""}' for r in data["rundown"]]
    if data.get("gaps"):
        out += ["", "GAPS"] + [f"- {g}" for g in data["gaps"]]
    if data.get("linkCheck"):
        c = data["linkCheck"]
        out += ["", f'Links checked {c["date"]}: {c["ok"]} ok, {c["blocked"]} bot-blocked, {c["dead"]} dead, {c["unreachable"]} unreachable.']
    return "\n".join(out) + "\n"


def all_urls(data: dict) -> list:
    urls = []
    for k in SEC_KEYS:
        for it in data["sections"].get(k) or []:
            u = it.get("url") or bp._story_url(it)
            if u:
                urls.append({"section": SEC_NAME[k], "title": it.get("title", ""), "url": u})
            for l in it.get("links") or []:
                if isinstance(l, dict) and str(l.get("url", "")).startswith("http") and l["url"] != u:
                    urls.append({"section": SEC_NAME[k], "title": l.get("label", ""), "url": l["url"]})
    return urls


# ---------------------------------------------------------------- publish
def listing_html(wdocs: str) -> str:
    pk = os.path.join(wdocs, "packets")
    rows = ""
    for d in sorted(os.listdir(pk), reverse=True):
        mp = os.path.join(pk, d, "meta.json")
        if not os.path.exists(mp):
            continue
        mt = json.load(open(mp))
        files = " · ".join(f'<a href="{d}/{f}">{lab}</a>' for f, lab in ((mt["files"].get(k), lab) for k, lab in (("studio", "Studio"), ("txt", "Text"), ("email", "Email HTML"))) if f)
        rows += f'<li><b>{html.escape(mt["label"])}</b> <span>{html.escape(mt["kind"])}{" · SAMPLE/TEST" if mt.get("sample") else ""}</span><br>{files}</li>'
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><title>Waves · past briefings</title>'
            '<style>body{font:17px/1.5 -apple-system,BlinkMacSystemFont,Inter,Segoe UI,Arial,sans-serif;margin:0;padding:16px max(16px,env(safe-area-inset-left));max-width:900px;margin-inline:auto;overflow-wrap:anywhere;background:#E8E9E3;color:#15171A}'
            'li{margin:0 0 14px;list-style:none;border:2px solid #15171A;border-radius:12px;padding:8px 12px;background:#F4F4F0}ul{padding:0}a{color:#0b5cad;display:inline-block;min-height:44px;line-height:44px;margin-right:6px}span{color:#3E434A;font-weight:600}h1{color:#B01010}</style></head><body>'
            f'<h1>Waves · all daily tech briefings</h1><p><a href="../index.html">Latest Waves studio page</a> · <a href="/">Drew in the Morning</a></p><ul>{rows}</ul></body></html>')


def write_waves_chyron(wdocs: str, data: dict, week: dict) -> list[str]:
    """Publish the Waves lower third next to the studio page. Never the DITM docs/chyron.html path."""
    sys.path.insert(0, os.path.join(ROOT, "companion"))
    import chyron_build
    if "_wavesChyItems" not in data:
        studio_html(data, week)
    blocks = chyron_blocks(data, week)
    payload = chyron_build.chyron_from_blocks(blocks, data.get("generatedAt") or "")
    template = chyron_build.brand_waves_template(
        (chyron_build.HERE / "chyron.template.html").read_text(encoding="utf-8")
    )
    return chyron_build.write_show(
        wdocs, payload, template, chyron_build.waves_bug_png(), "waves-bug.png",
        data.get("_wavesChyItems") or {},
        {"date": data["meta"]["date"], "generated": data.get("generatedAt") or ""},
    )


def publish(out: str, stem: str, data: dict, week: dict, force: bool = False) -> str:
    m = data["meta"]
    name = os.path.basename(stem)
    wdocs = os.path.join(out, "docs", "waves")
    pk = os.path.join(wdocs, "packets")
    folder = m["date"] + ("-SAMPLE" if m.get("sample") else "")
    pdir = os.path.join(pk, folder)
    os.makedirs(pdir, exist_ok=True)
    open(os.path.join(pdir, "index.html"), "w").write(studio_html(data, week, archive_href="../index.html"))
    for ext in (".txt", "-email-preview.html"):
        if os.path.exists(stem + ext):
            shutil.copyfile(stem + ext, os.path.join(pdir, name + ext))
    json.dump({"date": m["date"], "program": PROGRAM, "sample": bool(m.get("sample")), "label": m["dateLabel"] + " · Waves daily tech briefing",
               "kind": "Daily tech briefing", "files": {"studio": "index.html", "txt": name + ".txt", "email": name + "-email-preview.html"}, "built": data["generatedAt"]},
              open(os.path.join(pdir, "meta.json"), "w"), indent=2)
    open(os.path.join(pk, "index.html"), "w").write(listing_html(wdocs))
    lp = os.path.join(wdocs, "latest.json")
    prev = json.load(open(lp)) if os.path.exists(lp) else None
    take = force or prev is None or not m.get("sample") or prev.get("sample")
    if take:
        json.dump({"date": m["date"], "program": PROGRAM, "sample": bool(m.get("sample")), "stem": name}, open(lp, "w"))
        open(os.path.join(wdocs, "index.html"), "w").write(studio_html(data, week, archive_href="packets/index.html"))
        shutil.copyfile(stem + ".txt", os.path.join(wdocs, "latest.txt"))
        open(os.path.join(out, "WAVES-latest-studio.html"), "w").write(studio_html(data, week))
    write_waves_chyron(wdocs, data, week)
    return wdocs


def sync_docs(src_wdocs: str, repo_docs: str) -> str:
    """Copy out/docs/waves into <repo>/docs/waves (merging: older packet folders already in docs stay)."""
    dst = os.path.join(repo_docs, "waves")
    for base, _dirs, files in os.walk(src_wdocs):
        rel = os.path.relpath(base, src_wdocs)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in files:
            shutil.copyfile(os.path.join(base, f), os.path.join(dst, rel, f))
    # the archive index must list every folder now in docs/waves/packets
    open(os.path.join(dst, "packets", "index.html"), "w").write(listing_html(dst))
    return dst


def build(path: str, out: str, check: bool = False, force: bool = False, publish_docs: str | None = None, companion_dir: str | None = None) -> dict:
    data = normalize(json.load(open(path)))
    os.makedirs(out, exist_ok=True)
    stem = os.path.join(out, data["meta"]["fileStem"])
    urls = all_urls(data)
    if check:
        det = bp.check_links(sorted({u["url"] for u in urls}))
        cnt = lambda r: sum(1 for v in det.values() if v["result"] == r)
        data["linkCheck"] = {"date": datetime.date.today().isoformat(), "ok": cnt("ok"), "blocked": cnt("blocked-by-site"), "dead": cnt("dead"), "unreachable": cnt("unreachable")}
        json.dump(det, open(stem + "-link-check.json", "w"), indent=2)
        print("link check:", data["linkCheck"])
        for u, v in det.items():
            if v["result"] in ("dead", "unreachable"):
                print("  !!", v["status"], u)
    data["generatedAt"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    data["sources"] = urls
    week = merge_week(data, ROOT)
    lead = pick_lead(data, week)
    data["_leadItem"] = {k: v for k, v in (lead or {}).items()} if lead else None
    data["_week"] = {"found": [d.isoformat() for d in week["found"]], "missing": [d.isoformat() for d in week["missing"]],
                     "counts": {k: len(week["stories"][k]) for k in SEC_KEYS}}
    open(stem + ".txt", "w").write(txt(data))
    open(stem + "-sources.txt", "w").write("\n".join(f'{u["section"]}: {u["title"]} {u["url"]}' for u in urls) + "\n")
    open(stem + "-email.html", "w").write(email_html(data, False))
    open(stem + "-email-preview.html", "w").write(email_html(data, True))
    open(stem + "-studio.html", "w").write(studio_html(data, week))
    json.dump({k: v for k, v in data.items() if k not in ("_weekStories", "_wavesChyItems")}, open(stem + ".json", "w"), indent=2, ensure_ascii=False, default=str)
    wdocs = publish(out, stem, data, week, force)
    print("docs:", wdocs)
    if publish_docs:
        print("published:", sync_docs(wdocs, publish_docs))
    if companion_dir:
        sys.path.insert(0, os.path.join(ROOT, "companion"))
        import build_waves_companion
        print("companion:", build_waves_companion.write(companion_dir, data, week))
    print("built:", stem + ".*")
    print("email subject:", data["meta"]["emailSubject"], "· to:", EMAIL_TO, "(not sent)")
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description="Waves daily tech briefing builder")
    ap.add_argument("data", help="packet/data/waves-YYYY-MM-DD.json")
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--check-links", action="store_true", help="HEAD/GET every URL; writes -link-check.json (403s are 'blocked', not dead)")
    ap.add_argument("--force-latest", action="store_true", help="let a SAMPLE/test build replace docs/waves/index.html")
    ap.add_argument("--publish", action="store_true", help="also copy out/docs/waves into the repo's docs/waves/")
    ap.add_argument("--docs", default=os.path.join(ROOT, "docs"), help="repo docs dir used by --publish")
    a = ap.parse_args(argv)
    comp = os.path.join(ROOT, "companion") if a.publish else None
    build(a.data, a.out, a.check_links, a.force_latest, a.docs if a.publish else None, comp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
