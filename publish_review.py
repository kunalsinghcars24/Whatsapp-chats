# usage: WA_VIEWER_PASS=... python3 publish_review.py <review.html>  -> review/index.html (encrypted, safe to commit)
# The password is read only from the environment and never written anywhere.
import sys, os, gzip, base64, json, subprocess, tempfile

src = sys.argv[1]
if not os.environ.get('WA_VIEWER_PASS'):
    sys.exit('WA_VIEWER_PASS not set')
here = os.path.dirname(os.path.abspath(__file__))
plain = gzip.compress(open(src, 'rb').read())
with tempfile.TemporaryDirectory() as d:
    open(d + '/p.b64', 'w').write(base64.b64encode(plain).decode())
    subprocess.run(['node', os.path.join(here, 'encrypt.mjs'), d + '/p.b64', d + '/e.json'], check=True)
    enc = open(d + '/e.json').read()

page = '''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>C2C loan calling — work done and results</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f6f5ff;font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;color:#0f172b}
form{background:#fff;border:1px solid #e5e5e5;border-radius:16px;padding:28px 28px 22px;width:min(360px,90vw)}
h1{font-size:18px;margin:0 0 4px}p{color:#62748e;font-size:13px;margin:0 0 16px}
input{width:100%;box-sizing:border-box;font:15px system-ui;padding:10px 12px;border:1px solid #d4d4d8;border-radius:10px}
button{margin-top:12px;width:100%;font:600 14px system-ui;color:#fff;background:#4736fe;border:0;border-radius:9999px;padding:10px;cursor:pointer}
#err{color:#c10007;font-size:13px;min-height:18px;margin-top:8px}
</style></head><body>
<form id="f"><h1>C2C loan calling — work done</h1><p>Internal page. Enter the password to open it.</p>
<input id="pw" type="password" autocomplete="current-password" placeholder="Password" autofocus>
<button type="submit">Open</button><div id="err"></div></form>
<script>
const E=__ENC__;
const ub=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
document.getElementById('f').onsubmit=async ev=>{ev.preventDefault();const err=document.getElementById('err');err.textContent='Opening…';
 try{const s=crypto.subtle;const base=await s.importKey('raw',new TextEncoder().encode(document.getElementById('pw').value),'PBKDF2',false,['deriveKey']);
  const key=await s.deriveKey({name:'PBKDF2',salt:ub(E.salt),iterations:E.iter,hash:'SHA-256'},base,{name:'AES-GCM',length:256},false,['decrypt']);
  const gz=await s.decrypt({name:'AES-GCM',iv:ub(E.iv)},key,ub(E.ct));
  const html=await new Response(new Blob([gz]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
  const h=location.hash;document.open();document.write(html);document.close();
  if(h)setTimeout(()=>{const t=document.querySelector(h);if(t)t.scrollIntoView()},50);
 }catch(e){err.textContent='Wrong password.'}};
</script></body></html>'''.replace('__ENC__', enc)
os.makedirs(os.path.join(here, 'review'), exist_ok=True)
open(os.path.join(here, 'review', 'index.html'), 'w').write(page)
print('wrote review/index.html', len(page))
