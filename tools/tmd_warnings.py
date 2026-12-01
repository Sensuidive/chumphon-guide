"""Hourly: TMD public CAP alert feed -> warnings.json for the Chumphon Guide red bar.
Source: https://www.tmd.go.th/api/xml/CAP (Thai Meteorological Department, public domain, no keys; switched 1 Dec 2026).
Keeps alerts that are still in force (expires > now) and name Chumphon (ชุมพร) or the Gulf of Thailand (อ่าวไทย) in the area or text.
The app shows the bar only when WARN_ON is true in app.html (or ?warn=1 for a preview)."""
import json, os, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
UA = {'User-Agent': 'Mozilla/5.0 (ChumphonGuide)'}
get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
TH = timezone(timedelta(hours=7)); now = datetime.now(TH)
AREA = re.compile(r'ชุมพร|อ่าวไทย|Chumphon|Gulf of Thailand', re.I)
EN = {'Heavy Rain': 'Heavy rain', 'Very Heavy Rain': 'Very heavy rain', 'Storm': 'Storm', 'Strong Wind': 'Strong wind',
      'High Waves': 'High waves', 'Thunderstorm': 'Thunderstorms', 'Tropical Storm': 'Tropical storm', 'Depression': 'Tropical depression'}
try: rss = ET.fromstring(get('https://www.tmd.go.th/api/xml/CAP'))
except Exception as e: print('feed error', e); sys.exit(0)     # keep the last warnings.json
ns = {'c': 'urn:oasis:names:tc:emergency:cap:1.2'}
out, seen = [], set()
for it in rss.iter('item'):
    link = (it.findtext('link') or '').strip(); title = (it.findtext('title') or '').strip()
    if not link: continue
    try: a = ET.fromstring(get(link))
    except Exception: continue
    if (a.findtext('c:status', '', ns) != 'Actual') or a.findtext('c:msgType', '', ns) == 'Cancel': continue
    for info in a.findall('c:info', ns):
        try: exp = datetime.fromisoformat(info.findtext('c:expires', '', ns))
        except Exception: continue
        if exp <= now: continue
        area = ' '.join(x.findtext('c:areaDesc', '', ns) for x in info.findall('c:area', ns))
        text = ' '.join([area, info.findtext('c:headline', '', ns), info.findtext('c:description', '', ns)])
        if not AREA.search(text): continue
        ev = info.findtext('c:event', '', ns).strip()
        key = (ev, title)
        if key in seen: continue
        seen.add(key)
        eff = info.findtext('c:effective', '', ns) or a.findtext('c:sent', '', ns)
        out.append(dict(at=eff[:16].replace('T', ' '), until=exp.strftime('%Y-%m-%d %H:%M'), sev=info.findtext('c:severity', '', ns),
                        th=title or ev, en=EN.get(ev, ev) + ' (until ' + exp.strftime('%-d %b %H:%M') + ')',
                        pdf=info.findtext('c:web', '', ns) or 'https://www.tmd.go.th/warning-and-events/warning-storm'))
out.sort(key=lambda w: w['at'], reverse=True)
for w in out:
    w['th'] = w['th'] + ' (ถึง ' + w['until'][8:10].lstrip('0') + '/' + w['until'][5:7].lstrip('0') + ' ' + w['until'][11:] + ' น.)'
new = dict(checked=now.strftime('%Y-%m-%d %H:%M'), source='TMD CAP', warnings=out)
old = json.load(open('warnings.json')) if os.path.exists('warnings.json') else None
if not old or old.get('warnings') != out:
    open('warnings.json', 'w').write(json.dumps(new, ensure_ascii=False, indent=1)); print('updated', len(out))
else: print('no change', len(out))
