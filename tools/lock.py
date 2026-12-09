# -*- coding: utf-8 -*-
"""הקטלוג הציבורי מוצפן (12.10.2026): yudataub.github.io/veahavta נפתח רק עם קוד גישה.

ב-GitHub Pages אין שרת שבודק סיסמה, ולכן הדף עצמו מוצפן: AES-256-GCM, מפתח מהקוד ב-PBKDF2-SHA256
(600,000 סבבים, salt אקראי). אותה שיטה כמו www.kol-toda.co.il/z/ (catalog-kit/build_locked.py).
המקור (index.html + data.js) נשאר בריפו הפרטי yudataub/veahavta-tools. לריפו הציבורי yudataub/veahavta
עולה רק index.html מוצפן, שבתוכו הדף ו-data.js יחד.

⚠️ הקוד לא נכתב לשום קובץ: הוא מגיע ממשתנה הסביבה LOCK_CODE.
    set LOCK_CODE=...   ואז   python -X utf8 publish.py catalog
קבצי השמע (veahavta-a01..a35) לא מוצפנים, בהחלטת המשתמש: השמות שלהם מספרים בלבד.
"""
import base64, gzip, json, os, secrets

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

ROUNDS = 600_000

LOCK = """<!doctype html>
<html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>דף מוגן</title>
<style>
:root{--bg:#f6f3fb;--card:#fff;--ink:#1f2937;--muted:#6b7280;--acc:#6d28d9}
@media (prefers-color-scheme:dark){:root{--bg:#15131c;--card:#221f2c;--ink:#ece8f6;--muted:#a49cbb;--acc:#a78bfa}}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);font:17px/1.6 Heebo,Arial,sans-serif}
form{background:var(--card);padding:30px 26px;border-radius:16px;box-shadow:0 8px 30px rgba(0,0,0,.12);width:min(360px,92vw);text-align:center}
h1{margin:0 0 6px;font-size:24px} p{margin:0 0 18px;color:var(--muted);font-size:15px}
input{width:100%;box-sizing:border-box;padding:12px 14px;font-size:18px;border:2px solid #d8cff0;border-radius:10px;text-align:center;direction:ltr}
button{margin-top:14px;width:100%;padding:12px;font-size:17px;font-weight:700;border:0;border-radius:10px;background:var(--acc);color:#fff;cursor:pointer}
#e{color:#dc2626;min-height:24px;margin-top:10px;font-size:15px}
</style></head><body>
<form id="f" autocomplete="off">
<h1>🔒 דף מוגן</h1><p>הכניסו את קוד הגישה</p>
<input id="k" type="password" autofocus aria-label="קוד גישה">
<button>כניסה</button><div id="e"></div>
</form>
<script>
const D = __DATA__;
const b64 = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
async function open_(code) {
  const base = await crypto.subtle.importKey("raw", new TextEncoder().encode(code), "PBKDF2", false, ["deriveKey"]);
  const key = await crypto.subtle.deriveKey({name: "PBKDF2", salt: b64(D.s), iterations: D.r, hash: "SHA-256"},
                                             base, {name: "AES-GCM", length: 256}, false, ["decrypt"]);
  const pt = await crypto.subtle.decrypt({name: "AES-GCM", iv: b64(D.i)}, key, b64(D.c));
  if (D.z) return await new Response(new Blob([pt]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
  return new TextDecoder().decode(pt);
}
async function go(code, quiet) {
  const e = document.getElementById("e");
  if (!quiet) e.textContent = "פותח…";
  try {
    const page = await open_(code);
    try { sessionStorage.setItem("kv", code); } catch (_) {}
    document.open(); document.write(page); document.close();
  } catch (_) {
    try { sessionStorage.removeItem("kv"); } catch (_) {}
    if (!quiet) e.textContent = "קוד שגוי";
  }
}
if (!window.crypto || !crypto.subtle) document.getElementById("e").textContent = "הדפדפן לא תומך בפתיחת הדף";
document.getElementById("f").addEventListener("submit", ev => { ev.preventDefault(); go(document.getElementById("k").value.trim()); });
let saved = null; try { saved = sessionStorage.getItem("kv"); } catch (_) {}
if (saved) go(saved, true);
</script>
</body></html>
"""


def encrypt(code, text, z=False):
    """z: gzip before encrypting (the page unzips it with DecompressionStream) - gamma.html with the decks' text, 13.10"""
    salt, iv = secrets.token_bytes(16), secrets.token_bytes(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ROUNDS).derive(code.encode())
    data = text.encode("utf-8")
    ct = AESGCM(key).encrypt(iv, gzip.compress(data, 9) if z else data, None)
    b = lambda x: base64.b64encode(x).decode()
    return {"s": b(salt), "i": b(iv), "c": b(ct), "r": ROUNDS, **({"z": 1} if z else {})}


def decrypt(code, d):
    b = base64.b64decode
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=b(d["s"]), iterations=d["r"]).derive(code.encode())
    pt = AESGCM(key).decrypt(b(d["i"]), b(d["c"]), None)
    return (gzip.decompress(pt) if d.get("z") else pt).decode("utf-8")


def lock_html(page, out_path, z=False):
    """דף HTML שלם → דף מוצפן ב-out_path. מחזיר False בלי קוד."""
    code = os.environ.get("LOCK_CODE", "").strip()
    if len(code) < 8:
        return False
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(LOCK.replace("__DATA__", json.dumps(encrypt(code, page, z))))
    return True


def build(src_dir, out_path):
    """index.html + data.js מ-src_dir → דף מוצפן אחד ב-out_path. מחזיר False בלי קוד (ואז לא מפרסמים כלום)."""
    code = os.environ.get("LOCK_CODE", "").strip()
    if len(code) < 8:
        return False
    page = open(os.path.join(src_dir, "index.html"), encoding="utf-8").read()
    data = open(os.path.join(src_dir, "data.js"), encoding="utf-8").read().replace("</", "<\\/")
    tag = '<script src="data.js"></script>'
    if tag not in page:
        raise SystemExit("lock: לא נמצא %s ב-index.html" % tag)
    page = page.replace(tag, "<script>\n" + data + "\n</script>", 1)
    page = page.replace("<head>", '<head><meta name="robots" content="noindex, nofollow">', 1)
    return lock_html(page, out_path)
