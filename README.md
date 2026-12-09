# Whatsapp-chats

WhatsApp-Web-style viewer for the Cars24 prod WhatsApp bot's customer chats, with the loan voice agent's calls and call-triggered templates merged into each thread.

- `build_chats.py` — builds the viewer from a Langfuse export of the prod WA bot traces plus a per-number index of voice calls.
  `python3 build_chats.py <records.json> <calls_index.json> <out.html>`
- `viewer_template.html` — the page template (chat list, filters, search, WhatsApp-style thread). Data is embedded gzip+base64 at `__DATA__`.

Phone numbers, PAN, Aadhaar-like numbers, account numbers, dates of birth, emails and links are masked at build time. A full 10-digit number can still be searched (matched by hash).

**The generated `wa-chats-viewer.html` contains customer conversations and is deliberately not committed** (see `.gitignore`).
