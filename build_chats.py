"""Build a WhatsApp-style viewer of prod WA bot chats (+ voice-call markers) as one local HTML file.
usage: python3 build_chats.py <records.json> <calls_index.json> <out.html>"""
import json, re, sys, gzip, base64, hashlib, collections as C, datetime as D
from urllib.parse import urlparse

REC, CALLS, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
TEST = {'9005810309', '7982552847'}
IST = D.timezone(D.timedelta(hours=5, minutes=30))

# ---------- masking ----------
def mask_phone(p):
    # phone numbers are shown in full (requested 11 Dec); other PII stays masked
    return p if len(p) == 10 else 'XXXXXXXXXX'
def mask_text(s):
    if not s: return s
    s = re.sub(r'https?://\S+', lambda m: '🔗 ' + (urlparse(m.group(0)).netloc or 'link'), s)
    s = re.sub(r'[\w.+-]+@[\w-]+\.[\w.]+', lambda m: m.group(0)[0] + '***@' + m.group(0).split('@')[1], s)
    s = re.sub(r'\b([A-Za-z]{5})(\d{4})([A-Za-z])\b', lambda m: m.group(1)[:2].upper() + 'XXXXX' + m.group(2)[-2:] + m.group(3).upper(), s)  # PAN
    s = re.sub(r'\b(\d{4})[ -]?(\d{4})[ -]?(\d{4})\b', lambda m: 'XXXX XXXX ' + m.group(3), s)  # Aadhaar-like
    s = re.sub(r'(?<!\d)(?:\+?91[ -]?)?([6-9]\d{9})(?!\d)', lambda m: mask_phone(m.group(1)), s)  # phones
    s = re.sub(r'(?<!\d)\d{9,18}(?!\d)', lambda m: m.group(0) if re.fullmatch(r'[6-9]\d{9}', m.group(0)) else 'X' * (len(m.group(0)) - 4) + m.group(0)[-4:], s)  # account numbers (phones left as is)
    s = re.sub(r'\b(\d{1,2})[/-](\d{1,2})[/-]((?:19|20)\d{2})\b', r'XX/XX/\3', s)  # DOB
    s = re.sub(r'\b((?:19|20)\d{2})-(\d{2})-(\d{2})\b', r'\1-XX-XX', s)
    s = re.sub(r'(?i)(name\s*[:：]\s*)([^\n,]+)', lambda m: m.group(1) + ' '.join(w[0] + '*' * (len(w) - 1) for w in m.group(2).split()), s)
    return s

def safe_img(u):
    try: p = urlparse(u)
    except Exception: return ''
    host = p.netloc.lower()
    return f'{p.scheme}://{p.netloc}{p.path}' if any(k in host for k in ('cars24', 'c24', 'cdn')) else ''

# ---------- parsing ----------
def loads2(s):
    try: o = json.loads(s)
    except Exception: return None
    if isinstance(o, str):
        try: o = json.loads(o)
        except Exception: return o
    return o

def parse_in(raw):
    o = loads2(raw)
    msg = None
    if isinstance(o, dict) and o.get('messages'):
        msg = o['messages'][-1]
    elif isinstance(o, dict): msg = o
    if msg is None:
        return {'t': mask_text(str(raw)[:500])} if raw else None
    c = msg.get('content') if isinstance(msg, dict) else msg
    texts, media = [], []
    if isinstance(c, str):
        j = loads2(c) if c.strip().startswith('{') else None
        if isinstance(j, dict):
            texts.append(j.get('user_text', ''))
            if j.get('image_url'): media.append('photo')
            if j.get('document_url'): media.append('document')
        else:
            texts.append(c)
    elif isinstance(c, list):
        for part in c:
            if not isinstance(part, dict): continue
            if part.get('type') == 'text':
                t = part.get('text', '')
                if t.startswith('This is the url of the image'): media.append('photo'); continue
                if t.startswith('This is the url of the document'): media.append('document'); continue
                j = loads2(t) if t.strip().startswith('{') else None
                if isinstance(j, dict):
                    if j.get('user_text'): texts.append(j['user_text'])
                    if j.get('image_url'): media.append('photo')
                    if j.get('document_url'): media.append('document')
                else: texts.append(t)
            elif part.get('type') in ('image', 'image_url'): media.append('photo')
    t = '\n'.join(x for x in texts if x).strip()
    media = sorted(set(media))
    if not t and not media: return None
    d = {'t': mask_text(t)}
    if media: d['m'] = media
    return d

def card_from_components(card):
    img, body, btns = '', '', []
    for comp in card.get('components', []):
        ty = str(comp.get('type', '')).upper()
        for prm in comp.get('parameters', []) or []:
            if prm.get('type') == 'image': img = safe_img((prm.get('image') or {}).get('link', ''))
            if prm.get('type') in ('TEXT', 'text'): body = prm.get('text', body)
        if ty == 'BUTTON':
            btns.append(comp.get('text') or comp.get('title') or ('View' if comp.get('sub_type') == 'url' else 'Select'))
    return {'img': img, 'b': mask_text(body), 'btn': list(dict.fromkeys(btns))[:2]}

def norm_msgs(msgs):
    out = []
    for m in msgs or []:
        if not isinstance(m, dict): continue
        ty = m.get('type') or 'text'
        content = m.get('content')
        if ty == 'carousel' or (isinstance(content, dict) and content.get('wa_template_json')):
            cards, cap = [], ''
            if isinstance(content, dict):
                cap = content.get('caption', '')
                for comp in (content.get('wa_template_json') or {}).get('components', []):
                    for card in comp.get('cards', []) or []: cards.append(card_from_components(card))
                for card in content.get('cards', []) or []:
                    if isinstance(card, dict) and 'components' in card: cards.append(card_from_components(card))
            out.append({'k': 'cards', 't': mask_text(cap), 'c': cards[:10]})
            continue
        text = content if isinstance(content, str) else (json.dumps(content, ensure_ascii=False)[:300] if content else '')
        d = {'k': 'text', 't': mask_text(text)}
        btns = m.get('buttons') or []
        if btns: d['btn'] = [mask_text(str(b if not isinstance(b, dict) else b.get('title') or b.get('text') or ''))[:24] for b in btns][:10]
        if ty not in ('text', 'quick_reply'): d['ty'] = ty
        if d['t'] or d.get('btn'): out.append(d)
    return out

def parse_out(raw):
    o = loads2(raw)
    if isinstance(o, dict):
        msgs = []
        rd = o.get('return_direct_response')
        if isinstance(rd, str): rd = loads2(rd)
        if isinstance(rd, dict):
            fo = rd.get('final_output') or rd
            if isinstance(fo, str): fo = loads2(fo) or {}
            msgs = (fo or {}).get('output_messages') or []
        if not msgs:
            sr = o.get('structured_response') or {}
            msgs = (sr.get('output_messages') if isinstance(sr, dict) else None) or o.get('output_messages') or []
        return norm_msgs(msgs)
    # truncated / unparsable: salvage visible strings
    if not raw: return []
    s = raw.replace('\\\\', '\\')
    out = []
    caps = re.findall(r'"(?:content|caption)\\*"\s*:\s*\\*"((?:[^"\\]|\\.){3,400}?)\\*"', s)
    bodies = re.findall(r'"text\\*"\s*:\s*\\*"((?:[^"\\]|\\.){10,200}?·(?:[^"\\]|\\.){0,200}?)\\*"', s)
    for c in caps[:3]:
        t = c.encode().decode('unicode_escape', 'ignore') if '\\u' in c else c
        out.append({'k': 'text', 't': mask_text(t.replace('\\n', '\n'))})
    if bodies: out.append({'k': 'cards', 't': '', 'c': [{'img': '', 'b': mask_text(b), 'btn': []} for b in bodies[:10]]})
    return out

# ---------- templates triggered by the voice agent ----------
TPL = {
    'PAN_REQUIRED': ('PAN details', ['Proceed with PAN', 'Upload PAN Photo', 'Need Help']),
    'ADDRESS': ('Address details', ['Address details', 'Need Help']),
    'BANKING': ('Bank statements', ['Use banking link', 'Upload statements', 'Need Help']),
    'CONTINUE_APPLICATION': ('Continue your loan application', ['🔗 Continue application']),
    'PINCODE': ('Confirm your pincode', ['Enter pincode', 'Need Help']),
}

def main():
    recs = json.load(open(REC))
    calls = json.load(open(CALLS))
    seen = set(); per = C.defaultdict(list)
    for r in recs:
        if r['id'] in seen: continue
        seen.add(r['id'])
        ph = re.sub(r'\D', '', r.get('ph') or '')[-10:]
        if len(ph) != 10 or ph in TEST: continue
        ts = int(D.datetime.fromisoformat(r['ts'].replace('Z', '+00:00')).timestamp())
        u = parse_in(r.get('in') or '')
        b = parse_out(r.get('out') or '')
        if u: per[ph].append({'ts': ts, 'who': 'u', **u})
        if b: per[ph].append({'ts': ts + 1, 'who': 'b', 'msgs': b})
    chats = []
    for ph, ev in per.items():
        first_wa = min(e['ts'] for e in ev)
        for st, dur, spoke, evs, ver, model, make in calls.get(ph, []):
            car = ' '.join(x for x in (make, model) if x and x not in ('N/A', 'गाड़ी')).title()
            ev.append({'ts': st, 'who': 'call', 'dur': dur, 'ans': spoke, 'car': car})
            for name, arg, okk, t in evs:
                at = st + int(t or 0)
                if name == 'send_whatsapp_customer_message' and arg in TPL:
                    ev.append({'ts': at, 'who': 'tpl', 'title': TPL[arg][0], 'btn': TPL[arg][1], 'ok': okk})
                elif name == 'send_consent_whatsapp':
                    ev.append({'ts': at, 'who': 'tpl', 'title': 'Loan consent', 'btn': ['Yes, I accept', 'Need Help'], 'ok': okk})
                elif name == 'cf_form_link':
                    ev.append({'ts': at, 'who': 'tpl', 'title': 'Loan application link', 'btn': ['🔗 Open link'], 'ok': okk})
                elif name == 'send_consent':
                    ev.append({'ts': at, 'who': 'sys', 't': 'SMS verification code sent' + ('' if okk else ' (failed)')})
                elif name in ('schedule_callback', 'buy_supervisor_tool'):
                    when = ''
                    if arg:
                        try: when = ' for ' + D.datetime.fromisoformat(arg.replace('Z', '+00:00')).astimezone(IST).strftime('%d %b, %I:%M %p')
                        except Exception: pass
                    ev.append({'ts': at, 'who': 'sys', 't': 'Callback booked' + when + ('' if okk else ' (failed)')})
        ev.sort(key=lambda e: (e['ts'], {'call': 0, 'tpl': 1, 'sys': 2, 'u': 3, 'b': 4}[e['who']]))
        wa = [e for e in ev if e['who'] in ('u', 'b')]
        days = sorted({D.datetime.fromtimestamp(e['ts'], IST).strftime('%Y-%m-%d') for e in wa})
        flat = ' '.join((e.get('t') or '') + ' '.join(m.get('t', '') for m in e.get('msgs', [])) for e in wa).lower()
        tags = []
        if re.search(r'loan|emi|pan|consent|bank statement|pincode', flat): tags.append('loan')
        if any(m.get('k') == 'cards' for e in wa for m in e.get('msgs', [])): tags.append('cars')
        if any(e['who'] == 'call' for e in ev): tags.append('call')
        if any(e['who'] == 'tpl' for e in ev): tags.append('template')
        if any(e.get('m') for e in wa): tags.append('media')
        if re.search(r'advisor|callback', flat): tags.append('advisor')
        if re.search(r'bank statement|banking|bank account|bank details|account aggregator|net ?banking|salary slip|bank ka statement|upload statements|बैंक', flat) or any(e['who'] == 'tpl' and e.get('title') == TPL['BANKING'][0] for e in ev): tags.append('banking')
        last = max(e['ts'] for e in wa)
        lastmsg = next((e for e in reversed(wa)), None)
        prev = (lastmsg.get('t') if lastmsg['who'] == 'u' else (lastmsg['msgs'][0].get('t') if lastmsg['msgs'] else '')) or ('📷 Photo' if lastmsg.get('m') else '')
        chats.append({
            'id': hashlib.sha256(ph.encode()).hexdigest()[:12],
            'h': hashlib.sha256(('wa' + ph).encode()).hexdigest()[:16],
            'n': mask_phone(ph), 'last': last, 'first': first_wa, 'days': days,
            'nu': sum(1 for e in wa if e['who'] == 'u'), 'nb': sum(1 for e in wa if e['who'] == 'b'),
            'nc': sum(1 for e in ev if e['who'] == 'call'), 'tags': tags,
            'prev': (prev or '')[:90], 'ev': ev,
        })
    chats.sort(key=lambda c: -c['last'])
    meta = {'built': D.datetime.now(IST).strftime('%d %b %Y, %I:%M %p IST'),
            'from': D.datetime.fromtimestamp(min(c['first'] for c in chats), IST).strftime('%d %b'),
            'to': D.datetime.fromtimestamp(max(c['last'] for c in chats), IST).strftime('%d %b'),
            'chats': len(chats), 'turns': sum(c['nu'] for c in chats)}
    payload = base64.b64encode(gzip.compress(json.dumps({'meta': meta, 'chats': chats}, ensure_ascii=False, separators=(',', ':')).encode())).decode()
    import os, subprocess, tempfile
    if os.environ.get('WA_VIEWER_PASS'):  # encrypt for public hosting; password only via env, never stored
        d = tempfile.mkdtemp()
        open(d + '/p.b64', 'w').write(payload)
        subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'encrypt.mjs'), d + '/p.b64', d + '/e.json'], check=True)
        payload = open(d + '/e.json').read()
        os.remove(d + '/p.b64'); os.remove(d + '/e.json'); os.rmdir(d)
    html = open(__file__.replace('build_chats.py', 'viewer_template.html')).read().replace('__DATA__', payload)
    open(OUT, 'w').write(html)
    print('chats', len(chats), '| customer msgs', meta['turns'], '| with calls', sum(1 for c in chats if c['nc']), '| html MB', round(len(html) / 1e6, 1))

main()
