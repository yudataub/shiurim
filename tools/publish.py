# -*- coding: utf-8 -*-
"""
מעלה את שיעורי האודיו מ-G: לריפואי מדיה ב-GitHub Pages ובונה את נתוני הקטלוג.

למה ריפואים רבים: GitHub דוחה קובץ מעל 100MB, ואתר Pages מוגבל ל-~1GB.
לכן הקבצים נארזים ברצף לריפואים של עד PACK_BYTES (shiurim-a01, a02, ...).
GitHub Pages מגיש mp3/m4a עם Range — <audio> רגיל מנגן ומדלג (כמו ב-wa-archive).

השיוך קובץ→ריפו נשמר ב-manifest.json ולא מחושב מחדש — הוספת קבצים בעתיד
לא תזיז קבצים שכבר עלו. כל שלב אידמפוטנטי; אפשר להריץ שוב אחרי הפסקה.

  python publish.py plan            סורק את G: ומשייך קבצים חדשים לריפואים
  python publish.py stage [--repo shiurim-a05]   מעתיק מ-G: + משך (ffprobe)
  python publish.py push  [--repo ...]           commit+push+Pages לכל ריפו
  python publish.py catalog         כותב data.js לקטלוג
  python publish.py all             הכל ברצף
  python publish.py status
  python publish.py verify          בודק כל קובץ באתר מול G: ומעלה מחדש קבצים קטועים
"""
import argparse, json, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

SRC_ROOT = r"G:\האחסון שלי\שיעורי תורה ופרשת שבוע\אייר"
BASE = r"C:\shiurim-audio"
MEDIA = os.path.join(BASE, "media")
CATALOG_DIR = os.path.join(BASE, "shiurim")
MANIFEST = os.path.join(CATALOG_DIR, "tools", "manifest.json")
LOG = os.path.join(BASE, "publish.log")
OWNER = "yudataub"
PREFIX = "shiurim-a"
PACK_BYTES = 900 * 1000 * 1000
MAX_FILE = 95 * 1024 * 1024
COMMIT_BYTES = 250 * 1000 * 1000      # push בכמה commits — push ענק נכשל יותר
AUDIO_EXT = {"mp3", "m4a"}
# 31.12.2026: אוסף שאינו ב-G: (שם ברירת המחדל) – נקרא מהתיקייה המקומית ועולה לריפואים *מוצפן* (AES-256-GCM),
# כי אלה הקלטות מסחריות ו-GitHub Pages פתוח לכול. המפתח (MEDIA_KEY) נכנס ל-data.js הנעול; בריפו הציבורי הוא לא נמצא.
_DL = "C:\\Users\\User\\Downloads\\\u200f\u200fתיקיה חדשה (2)\\שירו למלך - השירים"
ENC_ROOTS = {"22 - שירו למלך": _DL}
ENC_SKIP_DIRS = ("שירו למלך - הספר",)          # תמונות ופרסומי הספר, לא שירים
ENC_EXT = {"mp3", "wma", "mp4", "mpeg", "m4a"}  # מה שאינו mp3 מומר (mp4 – רק הקול)
ENC_PACK = 500 * 1000 * 1000                    # המשתמש: הרבה ריפואים קטנים
MEDIA_KEY = r"C:\Users\User\secrets\shiurim-media.key"
EXCLUDE_TOPICS = ()   # מוזיקה נוספה 2026-10-06 (בקשת המשתמש) — וידאו עדיין לא


def log(*a):
    line = time.strftime("[%Y-%m-%d %H:%M:%S] ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load():
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    return {"files": [], "repos": {}}


def save(m):
    tmp = MANIFEST + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=0)
    os.replace(tmp, MANIFEST)


def is_enc(rel):
    return rel.split("\\")[0] in ENC_ROOTS


def src_path(rel):
    top, _, rest = rel.partition("\\")
    return os.path.join(ENC_ROOTS[top], rest) if top in ENC_ROOTS else os.path.join(SRC_ROOT, rel)


def media_key():
    import base64, secrets
    if not os.path.exists(MEDIA_KEY):
        with open(MEDIA_KEY, "x") as f:
            f.write(base64.b64encode(secrets.token_bytes(32)).decode())
    with open(MEDIA_KEY) as f:
        return f.read().strip()


def enc_bytes(rel):
    """→ (קובץ מוצפן: iv(12)+ct, משך). mp3 נכנס כמו שהוא; כל קידוד אחר מומר ל-mp3."""
    import base64, secrets, tempfile
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    p = src_path(rel)
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=codec_name:format=format_name", "-of", "json", p],
                       capture_output=True, text=True, encoding="utf-8")
    j = json.loads(r.stdout or "{}")
    codec = (j.get("streams") or [{}])[0].get("codec_name")
    if codec == "mp3" and j["format"]["format_name"] == "mp3":
        dur = probe(p)
        with open(p, "rb") as f:
            data = f.read()
    else:
        fd, tmp = tempfile.mkstemp(suffix=".mp3"); os.close(fd)
        try:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", p, "-map", "0:a:0", "-map_metadata", "-1",
                            *(["-c:a", "copy"] if codec == "mp3" else ["-c:a", "libmp3lame", "-b:a", "192k"]), tmp], check=False)
            dur = probe(tmp)
            with open(tmp, "rb") as f:
                data = f.read()
        finally:
            os.remove(tmp)
    iv = secrets.token_bytes(12)
    return iv + AESGCM(base64.b64decode(media_key())).encrypt(iv, data, None), dur


def topic_num(rel):
    t = rel.split("\\")[0]
    return t.split(" ")[0] if t[:2].isdigit() else "xx"


# ---------- plan ----------
def plan(m):
    known = {f["rel"] for f in m["files"]}
    new = []
    for d, dirs, fs in os.walk(SRC_ROOT):
        dirs.sort()
        for n in sorted(fs):
            ext = n.rsplit(".", 1)[-1].lower()
            if ext not in AUDIO_EXT:
                continue
            p = os.path.join(d, n)
            rel = os.path.relpath(p, SRC_ROOT)
            if rel.split("\\")[0].startswith(EXCLUDE_TOPICS) or rel in known:
                continue
            new.append({"rel": rel, "size": os.path.getsize(p), "ext": ext})
    for top, root in ENC_ROOTS.items():
        for d, dirs, fs in os.walk(root):
            dirs[:] = sorted(x for x in dirs if x not in ENC_SKIP_DIRS)
            for n in sorted(fs):
                p = os.path.join(d, n)
                rel = top + "\\" + os.path.relpath(p, root)
                if n.rsplit(".", 1)[-1].lower() in ENC_EXT and rel not in known:
                    new.append({"rel": rel, "size": os.path.getsize(p), "ext": "bin", "enc": 1})
    new.sort(key=lambda x: x["rel"])
    next_id = max([f["id"] for f in m["files"]], default=0) + 1
    # ממשיכים למלא את הריפו האחרון, ואז פותחים חדש
    used = {}
    for f in m["files"]:
        if f.get("repo"):
            used[f["repo"]] = used.get(f["repo"], 0) + f["size"]
    cur = max(used, default=None)
    if cur and m["repos"].get(cur, {}).get("cleaned"):
        cur = None   # הריפו האחרון כבר נמחק מקומית — קבצים חדשים פותחים ריפו חדש
    for f in new:
        f["id"] = next_id; next_id += 1
        if f["size"] > MAX_FILE:
            f["repo"] = None; f["skip"] = "גדול מ-95MB"
        else:
            if cur is None or used[cur] + f["size"] > (ENC_PACK if f.get("enc") else PACK_BYTES):
                n = 1
                while "%s%02d" % (PREFIX, n) in used or "%s%02d" % (PREFIX, n) in m["repos"]:
                    n += 1
                cur = "%s%02d" % (PREFIX, n); used[cur] = 0
            used[cur] += f["size"]
            f["repo"] = cur
            f["path"] = "%s/%d.%s" % (topic_num(f["rel"]), f["id"], f["ext"])
        m["files"].append(f)
    for r in used:
        m["repos"].setdefault(r, {"created": False, "pages": False})
    save(m)
    log("plan: %d חדשים, %d ריפואים, %d מדולגים (גדולים)" %
        (len(new), len(used), sum(1 for f in new if f.get("skip"))))


# ---------- stage ----------
def probe(p):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", p], capture_output=True, text=True, timeout=120)
        return round(float(out.stdout.strip()))
    except Exception:
        return 0


def stage_one(f):
    dst = os.path.join(MEDIA, f["repo"], f["path"].replace("/", "\\"))
    if f.get("enc"):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        data, f["dur"] = enc_bytes(f["rel"])
        with open(dst, "wb") as fh:
            fh.write(data)
        f["size"] = len(data)
    elif not (os.path.exists(dst) and os.path.getsize(dst) == f["size"]):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        # כונן G: (Drive for Desktop) מחזיר לפעמים קובץ חלקי בלי שגיאה — 4 קבצים עלו
        # קטועים כך ב-2026-10-06. לכן בודקים גודל אחרי ההעתקה ומנסים שוב.
        for attempt in range(5):
            shutil.copyfile(os.path.join(SRC_ROOT, f["rel"]), dst + ".part")
            if os.path.getsize(dst + ".part") == f["size"]:
                break
            log("  העתקה חלקית (%d/%d בייט) — מנסה שוב: %s" % (os.path.getsize(dst + ".part"), f["size"], f["rel"]))
            time.sleep(10)
        else:
            raise RuntimeError("העתקה חלקית שוב ושוב: %s" % f["rel"])
        os.replace(dst + ".part", dst)
    if not f.get("dur") and not f.get("enc"):
        f["dur"] = probe(dst)
    if not f["dur"]:
        # ffprobe לא מצליח לקרוא = גם הדפדפן לא ינגן. בפועל: קובץ ריק, ו-686 מקטעי
        # סטרימינג בני ~4.6 שניות בלי כותרת אתחול (02\פסיכולוגיה חיובית\קבצים ממוספרים)
        f["skip"] = "פגום - לא ניתן לנגן"
    f["staged"] = True
    return f


def stage(m, repo=None):
    todo = [f for f in m["files"] if f.get("repo") and not f.get("staged") and (not repo or f["repo"] == repo)]
    log("stage: %d קבצים להעתקה" % len(todo))
    done = 0
    with ThreadPoolExecutor(4) as ex:
        for f in ex.map(stage_one, todo):
            done += 1
            if done % 25 == 0:
                save(m); log("  הועתקו %d/%d" % (done, len(todo)))
    save(m)


# ---------- push ----------
def git(cwd, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr.strip()[-500:]))
    return r.stdout


def gh(*args, check=True):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        raise RuntimeError("gh %s: %s" % (" ".join(args), r.stderr.strip()[-500:]))
    return r


def push_repo(m, repo):
    files = [f for f in m["files"] if f.get("repo") == repo]
    if m["repos"][repo].get("cleaned"):
        return   # כבר עלה במלואו והעותק המקומי נמחק
    if not files or not all(f.get("staged") for f in files):
        log("push %s: לא כל הקבצים הועתקו — מדלג" % repo); return
    d = os.path.join(MEDIA, repo)
    st = m["repos"][repo]
    if not os.path.isdir(os.path.join(d, ".git")):
        git(d, "init", "-b", "main")
    git(d, "config", "user.name", "yuda")
    git(d, "config", "user.email", "%s@users.noreply.github.com" % OWNER)
    if not os.path.exists(os.path.join(d, ".nojekyll")):
        with open(os.path.join(d, ".nojekyll"), "w"): pass
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write('<meta charset="utf-8"><meta http-equiv="refresh" content="0;url=https://%s.github.io/shiurim/">' % OWNER)
    if not st.get("created"):
        if gh("repo", "view", "%s/%s" % (OWNER, repo), check=False).returncode:
            # GitHub מגביל קצב יצירת ריפואים ("too many repositories, too quickly") — ממתינים ומנסים שוב
            for attempt in range(30):
                r = gh("repo", "create", "%s/%s" % (OWNER, repo), "--public",
                       "--description", "קבצי אודיו לקטלוג השיעורים - https://%s.github.io/shiurim/" % OWNER, check=False)
                if r.returncode == 0:
                    break
                if "too quickly" not in r.stderr:
                    raise RuntimeError("gh repo create %s: %s" % (repo, r.stderr.strip()[-300:]))
                log("  מגבלת קצב של GitHub על יצירת ריפואים — ממתין 10 דקות (%d)" % (attempt + 1))
                time.sleep(600)
            else:
                raise RuntimeError("gh repo create %s: מגבלת קצב לא השתחררה" % repo)
        if "origin" not in git(d, "remote"):
            git(d, "remote", "add", "origin", "https://github.com/%s/%s.git" % (OWNER, repo))
        st["created"] = True; save(m)
    # commits בגדלים של עד COMMIT_BYTES, push אחרי כל אחד
    git(d, "add", ".nojekyll", "index.html")
    pending = [f for f in files if not f.get("pushed")]
    batch, size = [], 0
    def flush():
        nonlocal batch, size
        if not batch and git(d, "status", "--porcelain") == "":
            return
        git(d, "add", "--", *[f["path"] for f in batch])
        if git(d, "diff", "--cached", "--name-only").strip():
            git(d, "commit", "-q", "-m", "audio %d files" % len(batch))
        for attempt in range(4):
            r = subprocess.run(["git", "push", "-u", "origin", "main"], cwd=d, capture_output=True, text=True)
            if r.returncode == 0: break
            log("  push נכשל (%d): %s" % (attempt + 1, r.stderr.strip()[-200:])); time.sleep(30)
        else:
            raise RuntimeError("push %s נכשל" % repo)
        for f in batch: f["pushed"] = True
        save(m); log("  %s: נדחפו %d קבצים (%.0fMB)" % (repo, len(batch), size / 1e6))
        batch, size = [], 0
    for f in pending:
        batch.append(f); size += f["size"]
        if size >= COMMIT_BYTES: flush()
    flush()
    if not st.get("pages"):
        r = gh("api", "-X", "POST", "repos/%s/%s/pages" % (OWNER, repo),
               "-f", "source[branch]=main", "-f", "source[path]=/", check=False)
        if r.returncode and "already" not in (r.stderr + r.stdout).lower():
            log("  Pages %s: %s" % (repo, r.stderr.strip()[-200:]))
        else:
            st["pages"] = True; save(m)
    log("push %s: הושלם" % repo)
    # העותק המקומי כבר לא נחוץ — הכל ב-GitHub. מוחקים כדי לא לתפוס 30GB ב-C:
    if st.get("pages"):
        shutil.rmtree(d, onerror=lambda fn, p, e: (os.chmod(p, 0o666), fn(p)))
        st["cleaned"] = True; save(m); log("  %s: העותק המקומי נמחק" % repo)


# ---------- catalog ----------
PALETTE = ["#b8862b", "#2f6fb3", "#b5523b", "#3f8f5a", "#7a55a8", "#c98a1c", "#2a8f99", "#b0487a"]


def clean_title(name):
    import layout
    t = layout.fix_chars(name).rsplit(".", 1)[0].replace("_", " ")
    return " ".join(t.split())


def series_key(title):
    """הכותרת עד " - " הראשון, בלי מספרי פרקים — מועמד לשם סדרה."""
    import re
    for sep in (" - ", " – ", "- "):
        if sep in title:
            k = re.sub(r"(פרק|חלק|שיעור)?\s*#?\d+", " ", title.split(sep, 1)[0])
            k = " ".join(k.split()).strip(" #.-–")
            if 4 <= len(k) <= 60:
                return k
    return ""


def drop_near_dups(items, weak=("misc", "other", "compil")):
    """אותו שם + אותו אורך (±3%) = אותו שיעור שהועתק לכמה תיקיות. משאירים אחד:
    בנושא ספציפי (לא "שונות"/רצפים) ובקובץ הגדול. ב-2026-10-06 זה הוריד 646 כפילויות
    מקטלוג השיעורים ו-96 מואהבת — הקבצים נשארים ב-GitHub, רק לא מוצגים פעמיים."""
    import re
    def norm(t):
        return re.sub(r"\s*\(\d+\)\s*$", "", t).strip()
    rank = lambda x: (x["c"] in weak, -x["z"])
    keep, seen = [], {}
    for x in sorted(items, key=rank):
        k = norm(x["t"])
        if x["d"] and any(abs(x["d"] - d) <= max(5, 0.03 * d) for d in seen.get(k, ())):
            continue
        seen.setdefault(k, []).append(x["d"])
        keep.append(x)
    keep.sort(key=lambda x: x["i"])
    return keep


SONGS_FILE = r"C:\shiurim-audio\song-words.json"    # מילים/קישורים לשאר השירים, לפי מזהה
WORDS_FILE = r"C:\shiurim-audio\shiru-words.json"   # {שם השיר בלי הזמר: {t: מילים, s: מקור, ok: 1 בטוח / 0 כנראה}}


def shiru_words(items):
    """מילות "שירו למלך": רק שירים שמילותיהם מהמקורות. נכנסות לתוך data.js המוצפן בלבד.
    לכל שיר w = מקום ברשימה; שיר בלי w מקבל בדף כפתור חיפוש."""
    import re
    if not os.path.exists(WORDS_FILE):
        return []
    with open(WORDS_FILE, encoding="utf-8") as fh:
        src = json.load(fh)
    out, pos = [], {}
    for x in items:
        if not x.get("k"):
            continue
        ph = re.split(r"\s+[-–]\s*|\s*[-–]\s+", re.sub(r"\([^)]*\)", "", x["t"]))[0]
        ph = re.sub(r"\s\d+$", "", ph).strip()
        w = src.get(ph)
        if w:
            if ph not in pos:
                pos[ph] = len(out)
                out.append([w["t"], w["s"], w["ok"]])
            x["w"] = pos[ph]
    # שאר השירים (31.12.2026): לפי מזהה הקובץ. w = [מילים, מקור, בטוח], l = [קישור, C/T/J, בטוח], q = טקסט לחיפוש
    if os.path.exists(SONGS_FILE):
        with open(SONGS_FILE, encoding="utf-8") as fh:
            more = json.load(fh)
        for x in items:
            e = more.get(str(x["i"]))
            if not e or ("w" in x and "w" not in e and "g" not in e):
                continue
            if "g" in e:            # [קישור למסמך בדרייב, בטוח]
                x["g"] = e["g"]
            if "w" in e:
                key = tuple(e["w"])
                if key not in pos:
                    pos[key] = len(out)
                    out.append(e["w"])
                x["w"] = pos[key]
            if "l" in e:
                x["l"] = e["l"]
            if "q" in e and "w" not in x:
                x["q"] = e["q"]
    return out


def catalog(m):
    """הנושאים והקבוצות נקבעים ב-layout.py — אפשר לשנות ולהריץ שוב בלי להעלות קבצים."""
    import collections
    import layout
    items = []
    for f in m["files"]:
        if not f.get("pushed") or f.get("skip"):
            continue
        topic, group, letter = layout.place(f["rel"])
        items.append({
            "i": f["id"],
            "t": clean_title(os.path.basename(f["rel"])),
            "c": topic,
            "s": group,
            "u": "https://%s.github.io/%s/%s" % (OWNER, f["repo"], f["path"]),
            "d": f.get("dur", 0),
            "z": f["size"],
            "_l": letter,
            **({"k": 1} if f.get("enc") else {}),
        })
        if f.get("enc"):   # הדף מוריד ב-fetch – הכתובת הישירה, כי להפניה מ-github.io אין CORS
            items[-1]["u"] = "https://www.kol-toda.co.il/%s/%s" % (f["repo"], f["path"])
            items[-1]["t"] = layout.shiru_title(layout.fix_chars(os.path.basename(f["rel"])).rsplit(".", 1)[0])
    words = shiru_words(items)
    size = collections.Counter((x["c"], x["s"]) for x in items)
    # קבוצה כללית (בלי שם / "שיעורים כלליים"): סדרה שחוזרת 3+ פעמים מקבלת קבוצה משלה
    generic = ("", "שיעורים כלליים")
    sk = collections.Counter((x["c"], series_key(x["t"])) for x in items if x["s"] in generic)
    # קבוצת ענק (קרליבך, פוטולסקי...) → טווחי אותיות של עד ~100 פריטים ("A–D", "א–ת"),
    # לפי תיקיות "א-ת - X" שבמקור. 30 קבוצות של אות בודדת היו מבלבלות יותר מעוזרות.
    def lkey(l):
        return (0 if l[:1].isascii() else 1, l)
    bucket = {}
    letters = collections.defaultdict(collections.Counter)
    for x in items:
        if size[(x["c"], x["s"])] > layout.BIG and x["_l"]:
            letters[(x["c"], x["s"])][x["_l"]] += 1
    for g, cnt in letters.items():
        packs, cur, n = [], [], 0
        for l in sorted(cnt, key=lkey):
            if cur and (n + cnt[l] > 100 or lkey(l)[0] != lkey(cur[0])[0]):
                packs.append(cur); cur, n = [], 0
            cur.append(l); n += cnt[l]
        if cur:
            packs.append(cur)
        for p in packs:
            label = p[0] if len(p) == 1 else "%s–%s" % (p[0], p[-1])
            for l in p:
                bucket[(g, l)] = label
    for x in items:
        g = (x["c"], x["s"])
        if (g, x["_l"]) in bucket:
            x["s"] = (x["s"] + " · " if x["s"] else "") + bucket[(g, x["_l"])]
        elif x["s"] in generic:
            k = series_key(x["t"])
            if k and sk[(x["c"], k)] >= 3 and k not in layout.NAMES[x["c"]]:
                x["s"] = k
        del x["_l"]
    before = len(items)
    # האוסף המוצפן נשאר שלם במדורים שלו – לא משתתף בהסתרת הכפילויות
    items = sorted(drop_near_dups([x for x in items if not x.get("k")]) + [x for x in items if x.get("k")], key=lambda x: x["i"])
    if before != len(items):
        log("catalog: %d כפילויות הוסתרו" % (before - len(items)))
    used = {x["c"] for x in items}
    meta = [dict(id=t[0], e=t[1], n=t[2], d=t[3], a=PALETTE[k % len(PALETTE)], g=t[4])
            for k, t in enumerate(layout.TOPICS) if t[0] in used]
    # 9.12.2026, the user: first the songs, then "אי אפשר יהיה לעבור לקטלוג השיעורים בלי להקיש קוד" – the whole catalog
    # (topics, lessons, songs, videos) goes into data.js only encrypted (tools/lock.py, the same lock as podcasts/veahavta).
    # The code comes from LOCK_CODE and is never written to a file. Without it nothing is written – never published open.
    videos()
    code = os.environ.get("LOCK_CODE", "").strip()
    if not code:
        log("⚠️ אין LOCK_CODE – הקטלוג נעול בקוד ולא נכתב (data.js נשאר כמו שהוא)")
        return
    from lock import encrypt
    data = {"topics": meta, "lessons": items, "videos": ALL_VIDEOS, "updated": time.strftime("%d/%m/%Y")}
    if any(x.get("k") for x in items):
        data["mk"] = media_key()
        data["words"] = words
    out = os.path.join(CATALOG_DIR, "data.js")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("// נוצר ע\"י tools/publish.py catalog - אל תערכו ידנית. הקטלוג מוצפן (קוד גישה)\nwindow.LOCKED=")
        json.dump(encrypt(code, json.dumps(data, ensure_ascii=False, separators=(",", ":")), z=True), fh, separators=(",", ":"))
        fh.write(";\n")
    with open(os.path.join(CATALOG_DIR, "videos.js"), "w", encoding="utf-8") as fh:
        fh.write("// הסרטונים בתוך data.js המוצפן\nwindow.VIDEOS=[];\n")
    log("catalog: %d שיעורים ושירים, %d סרטונים – מוצפנים ב-data.js" % (len(items), len(ALL_VIDEOS)))
    publish_catalog(len(items))


# ---------- videos ----------
DRIVE_DB = r"C:\shiurim-audio\driveindex\drive.db"
ROOT_FOLDER_ID = "13knIy4kTKDY7lyIwFjqki5Uleg9Ja3PF"   # "אייר" בגוגל דרייב


ALL_VIDEOS = []


def videos():
    """סרטונים לא עולים ל-GitHub (92GB) — הקטלוג מקשר לכל אחד בדרייב.
    המזהים מגיעים מאינדקס הדרייב (driveindex/drive.db, נבנה מ-drive_index.gs).
    הנושא והקבוצה נקבעים ב-layout.py — אותו סידור כמו של האודיו."""
    import sqlite3, collections
    import layout
    if not os.path.exists(DRIVE_DB):
        log("videos: אין drive.db — מדלג"); return 0
    con = sqlite3.connect(DRIVE_DB)
    row = con.execute("SELECT path FROM files WHERE id = ?", (ROOT_FOLDER_ID,)).fetchone()
    if not row:
        log("videos: תיקיית השורש לא באינדקס עדיין — מדלג"); return 0
    base = row[0] + "/"
    rows = con.execute("SELECT id, name, size, path FROM files WHERE mime LIKE 'video/%' AND path LIKE ?",
                       (base.replace("%", "") + "%",)).fetchall()
    items = []
    for fid, name, size, path in rows:
        rel = path[len(base):].replace("/", "\\")
        topic, group, letter = layout.place(rel)
        items.append({"v": fid, "t": clean_title(name), "c": topic, "s": group, "z": size, "_l": letter})
    # כפילויות (אותו שם + אותו גודל) — מציגים פעם אחת
    seen, uniq = set(), []
    for x in sorted(items, key=lambda x: (x["c"] == "misc", x["t"])):
        k = (x["t"], x["z"])
        if k in seen:
            continue
        seen.add(k); uniq.append(x)
    for x in uniq:
        del x["_l"]
    global ALL_VIDEOS
    ALL_VIDEOS = uniq   # 9.12.2026: the videos go into the encrypted data.js (catalog()), videos.js stays empty
    log("videos: %d סרטונים (%d כפילויות הוסתרו)" % (len(uniq), len(items) - len(uniq)))
    return len(uniq)


def publish_catalog(n):
    """commit+push לריפו הקטלוג — כך האתר מתעדכן אחרי כל ריפו מדיה שעלה."""
    d = CATALOG_DIR
    if not os.path.isdir(os.path.join(d, ".git")):
        return
    git(d, "add", "index.html", "data.js", "videos.js", "songs-bot.js", "songs-bot.enc", "README.md", ".nojekyll", ".gitignore",
        "tools/publish.py", "tools/lock.py", "tools/layout.py", "tools/manifest.json", "HANDOFF.md")
    if not git(d, "diff", "--cached", "--name-only").strip():
        return
    git(d, "commit", "-q", "-m", "catalog: %d lessons" % n)
    r = subprocess.run(["git", "push", "-u", "origin", "main"], cwd=d, capture_output=True, text=True)
    if r.returncode:
        log("  push קטלוג נכשל: %s" % r.stderr.strip()[-200:]); return
    if not os.path.exists(os.path.join(d, "tools", ".pages")):
        r = gh("api", "-X", "POST", "repos/%s/shiurim/pages" % OWNER,
               "-f", "source[branch]=main", "-f", "source[path]=/", check=False)
        if r.returncode == 0 or "already" in (r.stderr + r.stdout).lower():
            open(os.path.join(d, "tools", ".pages"), "w").close()
    log("  הקטלוג פורסם (%d שיעורים)" % n)


# ---------- verify ----------
def verify(m, fix=True):
    """HEAD לכל קובץ שעלה; גודל שגוי (העתקה קטועה מ-G:) → העלאה מחדש דרך ה-Contents API."""
    import base64, tempfile, urllib.request
    files = [f for f in m["files"] if f.get("pushed") and not f.get("skip")]

    def head(f):
        url = "https://%s.github.io/%s/%s" % (OWNER, f["repo"], f["path"])
        for _ in range(3):
            try:
                r = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30)
                return int(r.headers.get("Content-Length", -1))
            except Exception:
                time.sleep(2)
        return -1
    with ThreadPoolExecutor(8) as ex:
        sizes = list(ex.map(head, files))
    bad = [f for f, z in zip(files, sizes) if z != f["size"]]
    log("verify: %d קבצים, %d בגודל שגוי" % (len(files), len(bad)))
    if not fix:
        return bad
    for f in bad:
        src = src_path(f["rel"])
        if not os.path.exists(src):
            log("  המקור כבר לא במחשב: %s" % f["rel"]); continue
        for attempt in range(5):
            data = enc_bytes(f["rel"])[0] if f.get("enc") else open(src, "rb").read()
            if len(data) == f["size"]:
                break
            time.sleep(10)
        else:
            log("  לא הצלחתי לקרוא קובץ שלם: %s" % f["rel"]); continue
        api = "repos/%s/%s/contents/%s" % (OWNER, f["repo"], f["path"])
        sha = gh("api", api, "--jq", ".sha").stdout.strip()
        body = {"message": "fix truncated %s" % f["path"], "content": base64.b64encode(data).decode(),
                "sha": sha, "committer": {"name": "yuda", "email": "%s@users.noreply.github.com" % OWNER}}
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            json.dump(body, tf); tmp = tf.name
        try:
            r = gh("api", "-X", "PUT", api, "--input", tmp, check=False)
        finally:
            os.remove(tmp)
        if r.returncode:
            log("  תיקון נכשל %s: %s" % (f["path"], r.stderr.strip()[-200:])); continue
        f["dur"] = probe(src) or f.get("dur", 0)
        save(m); log("  תוקן: %s/%s (%s)" % (f["repo"], f["path"], f["rel"]))
    return bad


def status(m):
    fs = m["files"]
    print("קבצים:", len(fs), "| הועתקו:", sum(1 for f in fs if f.get("staged")),
          "| נדחפו:", sum(1 for f in fs if f.get("pushed")), "| מדולגים:", sum(1 for f in fs if f.get("skip")))
    print("ריפואים:", len(m["repos"]), "| עם Pages:", sum(1 for r in m["repos"].values() if r.get("pages")))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "stage", "push", "catalog", "all", "status", "verify"])
    ap.add_argument("--repo")
    a = ap.parse_args()
    m = load()
    repos = [a.repo] if a.repo else sorted(m["repos"])
    if a.cmd in ("plan", "all"): plan(m); repos = [a.repo] if a.repo else sorted(m["repos"])
    if a.cmd == "stage": stage(m, a.repo)
    if a.cmd == "push":
        for r in repos: push_repo(m, r)
    if a.cmd == "all":
        for r in [r for r in repos if not m["repos"][r].get("cleaned")]:   # ריפו אחרי ריפו — כך הקטלוג מתמלא בהדרגה גם אם עוצרים באמצע
            stage(m, r); push_repo(m, r); catalog(m)
    if a.cmd == "catalog": catalog(m)
    if a.cmd == "status": status(m)
    if a.cmd == "verify":
        if verify(m): catalog(m)


if __name__ == "__main__":
    main()
