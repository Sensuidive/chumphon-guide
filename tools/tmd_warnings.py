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
# 24 Dec 2026: storm/wave bulletins (e.g. "คลื่นลมแรงบริเวณอ่าวไทย ... ฉบับที่ 1") are NOT in the CAP feed, only in storm-tracking.
# Keep bulletins whose title names the Gulf/Chumphon/south and carries an effect window "(มีผลกระทบในช่วงวันที่ 27-30 ธันวาคม 2569)".
MTH = {m: i + 1 for i, m in enumerate('มกราคม กุมภาพันธ์ มีนาคม เมษายน พฤษภาคม มิถุนายน กรกฎาคม สิงหาคม กันยายน ตุลาคม พฤศจิกายน ธันวาคม'.split())}
UNTIL = re.compile(r'จนถึงวันที่\s*(\d{1,2})\s*([ก-๙]+)\s*(\d{4})')
WIN = re.compile(r'วันที่\s*(\d{1,2})(?:\s*([ก-๙]+))?\s*(?:\d{4})?\s*[-–]\s*(\d{1,2})\s*([ก-๙]+)\s*(\d{4})')
try:
    st = ET.fromstring(get('https://www.tmd.go.th/api/xml/storm-tracking')); series = set()
    for it in st.iter('item'):
        title = ' '.join((it.findtext('title') or '').split())
        if not re.search(r'อ่าวไทย|ชุมพร|ภาคใต้', title): continue
        m = WIN.search(title); u = UNTIL.search(title)
        if m and m.group(4) in MTH:
            y = int(m.group(5)) - 543; m2 = MTH[m.group(4)]; m1 = MTH.get(m.group(2), m2)
            d1 = datetime(y - (1 if m1 > m2 else 0), m1, int(m.group(1)), tzinfo=TH); d2 = datetime(y, m2, int(m.group(3)), 23, 59, tzinfo=TH)
        elif u and u.group(2) in MTH:   # 28 Dec 2026: later bulletins say "(มีผลกระทบจนถึงวันที่ 29 ธันวาคม 2569)"
            d2 = datetime(int(u.group(3)) - 543, MTH[u.group(2)], int(u.group(1)), 23, 59, tzinfo=TH); d1 = min(now, d2).replace(hour=0, minute=0, second=0, microsecond=0)
        else: continue
        if d2 <= now: continue
        ser = re.sub(r'\s*ฉบับที่.*$', '', re.sub(r'\s*\(มีผลกระทบ[^)]*\)', '', title))
        if ser in series: continue
        series.add(ser)
        what = ('Strong winds and high waves' if 'คลื่นลมแรง' in title else 'Storm' if 'พายุ' in title else 'Weather warning')
        where = 'Gulf of Thailand' if 'อ่าวไทย' in title else 'southern Thailand'
        span = ('until ' + d2.strftime('%-d %b')) if u and not m else (str(d1.day) if d1.month == d2.month else d1.strftime('%-d %b')) + '-' + d2.strftime('%-d %b')
        out.append(dict(at=d1.strftime('%Y-%m-%d %H:%M'), until=d2.strftime('%Y-%m-%d %H:%M'), sev='Severe', th=title.split(' (มีผลกระทบ')[0] if '(มีผลกระทบ' in title else title,
                        en=what + ', ' + where + ' (' + span + ')', pdf='https://www.tmd.go.th/warning-and-events/warning-storm', kind='bulletin',
                        th_span=('ถึง ' + str(d2.day) + '/' + str(d2.month)) if u and not m else str(d1.day) + '-' + str(d2.day) + '/' + str(d2.month)))
except Exception as e: print('storm feed error', e)
out.sort(key=lambda w: w['at'], reverse=True)
for w in out:
    if w.pop('kind', '') == 'bulletin': w['th'] = w['th'] + ' (' + w.pop('th_span') + ')'; continue
    w['th'] = w['th'] + ' (ถึง ' + w['until'][8:10].lstrip('0') + '/' + w['until'][5:7].lstrip('0') + ' ' + w['until'][11:] + ' น.)'
new = dict(checked=now.strftime('%Y-%m-%d %H:%M'), source='TMD CAP + storm bulletins', warnings=out)
old = json.load(open('warnings.json')) if os.path.exists('warnings.json') else None
if not old or old.get('warnings') != out:
    open('warnings.json', 'w').write(json.dumps(new, ensure_ascii=False, indent=1)); print('updated', len(out))
else: print('no change', len(out))
