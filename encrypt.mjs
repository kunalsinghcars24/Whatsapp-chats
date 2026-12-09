// usage: WA_VIEWER_PASS=... node encrypt.mjs <plain_b64_file> <out_json>
import { readFileSync, writeFileSync } from 'node:fs';
const [,, inF, outF] = process.argv;
const pass = process.env.WA_VIEWER_PASS;
if (!pass) { console.error('WA_VIEWER_PASS not set'); process.exit(1); }
const plain = Buffer.from(readFileSync(inF, 'utf8').trim(), 'base64');   // gzip bytes
const { subtle, getRandomValues } = globalThis.crypto;
const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12)), iter = 600000;
const base = await subtle.importKey('raw', new TextEncoder().encode(pass), 'PBKDF2', false, ['deriveKey']);
const key = await subtle.deriveKey({ name: 'PBKDF2', salt, iterations: iter, hash: 'SHA-256' }, base, { name: 'AES-GCM', length: 256 }, false, ['encrypt']);
const ct = new Uint8Array(await subtle.encrypt({ name: 'AES-GCM', iv }, key, plain));
const b = u => Buffer.from(u).toString('base64');
writeFileSync(outF, JSON.stringify({ v: 1, iter, salt: b(salt), iv: b(iv), ct: b(ct) }));
console.log('encrypted bytes', ct.length);
