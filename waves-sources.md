# Waves source list

Where the Waves daily tech briefing looks for stories. Every story still needs a real, dated article link opened the same day. Never use a headline you have not read. When a detail is thin or outlets disagree, keep the story but add a `confirm` line (it shows as **CONFIRM BEFORE AIR**).

Show: **Waves with Wireless Nerd** (The Wireless Podcast), hosted by Drew Lentz.
- Episode feed: https://feeds.buzzsprout.com/2274478.rss (use the newest item for the Listener/Community "latest episode" card)
- Site: https://thewirelesspodcast.com and https://wirelessnerd.net/podcast.html
- YouTube: https://www.youtube.com/@WirelessNerd

## Feeds the tool can list (`waves-feeds.yml`)

`python3 tools/tech_wires.py --feeds waves-feeds.yml --hours 72 --limit 80 --text` lists candidates only. It does not write a packet.

| Outlet | Covers | Feed status (2026-12-04) |
|---|---|---|
| Wi-Fi NOW | Wi-Fi industry, Wi-Fi 7/8, 6 GHz | ok |
| Wi-Fi Alliance | certification, spectrum advocacy | ok |
| Wireless Broadband Alliance | OpenRoaming, OpenLAN, carrier Wi-Fi | ok |
| Light Reading | carriers, spectrum, policy | ok |
| Fierce Network | carriers, enterprise networking | ok |
| Network World | enterprise networking, data center | ok |
| Broadband Breakfast | broadband policy, BEAD, FCC | ok |
| Converge Digest | optical, networking, AI infrastructure | ok |
| DatacenterDynamics (DCD) | data centers, subsea, power | ok |
| BleepingComputer | security incidents, CVEs | ok |
| The Verge | consumer tech | ok |
| TechCrunch | startups, big tech | ok |
| Ars Technica | tech, policy, space | ok |
| Mobile World Live | mobile industry | 403, search instead |
| Telecompetitor | rural broadband, carriers | 403, search instead |
| Telecoms.com | global telecom | 403, search instead |
| RCR Wireless News | wireless, private networks | 404, search instead |
| SDxCentral | SDN, SASE, cloud networking | 403, search instead |

## Check by search or direct page

- FCC: daily digest, EDOCS, open meeting agendas (spectrum, CBRS, 6 GHz, satellite). Communications Daily if you can get to it.
- NTIA / BroadbandUSA: BEAD, spectrum.
- IEEE 802.11 working group news (Wi-Fi 8 / 802.11bn timeline).
- Ofcom, ACMA and ISED for overseas spectrum moves.
- Techmeme, for what the tech press is leading with.
- Vendor newsrooms: eero, Cisco/Meraki, HPE Aruba/Juniper, Ubiquiti, Arista, Extreme, Nokia, Ericsson, Qualcomm, Broadcom, MediaTek, Starlink/SpaceX, Amazon Leo, AT&T, Verizon, T-Mobile.
- Security: CISA KEV, vendor advisories (network gear CVEs).

## Rules

- Stories should be from the last 72 hours (7-day max; older copies drop out of the studio window).
- Lead with what a wireless/Wi-Fi listener cares about most. Disclose any personal tie (for example, eero) in the story's `confirm`/riff.
- Leave out DITM-only material: RGV local news, family calendar, obituaries, chisme.
