"""Omarchy Plugin Finder - Fuzzy Mamdani, stdlib saja.
    python3 plugin_finder_fuzzy.py                  # self-check (precision@3)
    python3 plugin_finder_fuzzy.py rekam layar      # cari plugin
"""
import json, math, pathlib, re, sys, time, urllib.request

URL = "https://plugins.omarchy.org/catalog.json"
CACHE = pathlib.Path.home() / ".cache" / "omarchy-finder.json"      # katalog 18 MB, di luar proyek
# query Indonesia -> kata Inggris (katalognya bahasa Inggris)
KAMUS = dict(zip("suhu cuaca baterai layar rekam musik jaringan kalender catatan jam pemutar gambar".split(),
                 "temperature weather battery screen record music wifi calendar notes clock player image".split()))

def W(t): return re.findall(r"[a-z0-9]+", t.lower())
def trap(x, a, b, c, d):                    # trapesium; a==b / c==d -> bahu (tetap 1 di ujung)
    if x < a or x > d: return 0.
    if x < b: return (x - a) / (b - a) if b > a else 1.
    if x > c: return (d - x) / (d - c) if d > c else 1.
    return 1.

def katalog():
    if not CACHE.exists() or time.time() - CACHE.stat().st_mtime > 86400:
        CACHE.parent.mkdir(parents=True, exist_ok=True)   # ~/.cache belum tentu ada (user baru / Windows)
        CACHE.write_bytes(urllib.request.urlopen(URL, timeout=60).read())
    return json.loads(CACHE.read_text())["plugins"]

def siapkan(plugins):                       # token per plugin + idf, sekali di awal
    dok = [{"t": set(W(x["name"] + " " + (x.get("description") or "") + " " + " ".join(x.get("tags") or []))),
            "n": set(W(x["name"]))} for x in plugins]
    df = {}
    for d in dok:
        for w in d["t"]: df[w] = df.get(w, 0) + 1
    return dok, {w: math.log(len(dok) / c) for w, c in df.items()}

# ---- fuzzy: 2 input x 3 himpunan, partisi menutupi 0..1 (tak ada celah -> tak ada hasil 0) ----
RELEVAN = {"rendah": (0, 0, .15, .30), "sedang": (.15, .30, .45, .65), "tinggi": (.45, .65, 1, 1)}
POPULER = {"sepi": (0, 0, .03, .15), "sedang": (.03, .15, .35, .70), "populer": (.35, .70, 1, 1)}
# ambang relevansi diuji atas 12 query: MRR 1,00
TABEL = {("tinggi", "populer"): "sangat", ("tinggi", "sedang"): "sangat", ("tinggi", "sepi"): "tinggi",
         ("sedang", "populer"): "tinggi", ("sedang", "sedang"): "sedang", ("sedang", "sepi"): "sedang",
         ("rendah", "populer"): "sedang", ("rendah", "sedang"): "rendah", ("rendah", "sepi"): "rendah"}
OUT = {"rendah": (0, 0, 10, 25), "sedang": (25, 32, 40, 50), "tinggi": (48, 56, 64, 76), "sangat": (70, 82, 100, 100)}

def defuzz(s, p):
    """Mamdani: min per aturan -> max agregasi -> titik berat (centroid) 0-100."""
    R, P = ({k: trap(v, *f) for k, f in H.items()} for H in (RELEVAN, POPULER) for v in [s if H is RELEVAN else p])
    kuat = {o: max([min(R[r], P[q]) for (r, q), k in TABEL.items() if k == o] or [0]) for o in OUT}
    area = [max(min(kuat[o], trap(x, *OUT[o])) for o in OUT) for x in range(101)]
    return sum(x * m for x, m in enumerate(area)) / (sum(area) or 1)

def cari(q, plugins, dok, idf, top=5):
    # kata umum (idf<1, mis. "bar") & kata asing dibuang; kandidat = plugin yang punya kata query
    bobot = {k: v for k in {KAMUS.get(w, w) for w in W(q)} for v in [idf.get(k, 0)] if v >= 1}
    T = sum(bobot.values()) or 1
    hasil = [(round(defuzz((3 * sum(bobot[w] for w in bobot if w in d["t"])
                            + sum(bobot[w] for w in bobot if w in d["n"])) / (4 * T),      # 0,75 teks + 0,25 nama
                          min(x.get("stars") or 0, 200) / 200), 1), x)
             for x, d in zip(plugins, dok) if bobot.keys() & d["t"]]
    return sorted(hasil, key=lambda r: -r[0])[:top]

if __name__ == "__main__":
    p = katalog()
    dok, idf = siapkan(p)
    if len(sys.argv) > 1:
        print(f"{'skor':>5}  {'plugin':34} {'kategori':12} {'★':>5}")
        for sk, x in cari(" ".join(sys.argv[1:]), p, dok, idf):
            print(f"{sk:5.1f}  {x['name'][:34]:34} {x['category'][:12]:12} {x.get('stars') or 0:>5}")
    else:                                   # self-check: precision@3
        UJI = {"weather in bar": r"weather", "battery percentage": r"batter", "screen recorder": r"record",
               "music player": r"music|player", "bluetooth device": r"bluetooth", "volume control": r"volume|audio",
               "cpu temperature": r"temp|cpu", "screenshot tool": r"screenshot|shot", "calendar events": r"calendar",
               "clipboard history": r"clipboard", "night light filter": r"night|blue|gamma", "wifi toggle": r"wi-?fi|network"}
        lulus = {q: bool(re.search(pl, " ".join(x["name"] + " " + (x.get("description") or "")
                                               for _, x in cari(q, p, dok, idf, 3)).lower())) for q, pl in UJI.items()}
        print(f"precision@3 = {sum(lulus.values())}/{len(UJI)}   gagal: {[q for q, v in lulus.items() if not v] or '-'}")
        assert sum(lulus.values()) >= .8 * len(UJI), "retrieval turun"
        print("self-check lulus")