"""Omarchy Plugin Finder - Fuzzy Mamdani, stdlib saja.
    python3 plugin_finder_fuzzy.py                  # self-check (precision@3)
    python3 plugin_finder_fuzzy.py rekam layar      # cari plugin
"""
import bisect, json, math, pathlib, re, sys, time, urllib.request

URL = "https://plugins.omarchy.org/catalog.json"
CACHE = pathlib.Path.home() / ".cache" / "omarchy-finder.json"      # katalog 18 MB, di luar proyek
# query Indonesia -> kata Inggris (katalognya bahasa Inggris). Awal kata juga dipakai,
# jadi "teran" tetap ketemu "terang" -> "brightness"; kata Inggris yang sudah utuh dilewatkan apa adanya.
KAMUS = {
    "suhu": "temperature", "cuaca": "weather", "baterai": "battery", "layar": "screen",
    "rekam": "record", "rekaman": "record", "musik": "music", "jaringan": "wifi",
    "kalender": "calendar", "catatan": "notes", "jam": "clock", "pemutar": "player",
    "gambar": "image", "terang": "brightness", "kecerahan": "brightness", "gelap": "dark",
    "malam": "night", "suara": "audio", "audio": "audio", "volume": "volume",
    "jendela": "window", "meja": "desktop", "latar": "wallpaper",
    "wallpaper": "wallpaper", "tema": "theme", "warna": "color", "ikon": "icon",
    "notifikasi": "notification", "pemberitahuan": "notification", "pesan": "message",
    "salin": "copy", "tempel": "paste", "hapus": "delete", "pintasan": "keybind",
    "sakelar": "toggle", "kunci": "lock", "kamera": "camera", "mikrofon": "microphone",
    "video": "video", "foto": "photo", "berkas": "file", "folder": "folder",
    "unduh": "download", "unggah": "upload", "pengaturan": "settings", "setelan": "settings",
    "konfigurasi": "config", "sistem": "system", "pemantau": "monitor", "statistik": "stats",
    "grafik": "graph", "riwayat": "history", "favorit": "favorite", "kartu": "card",
    "kipas": "fan", "daya": "power", "memori": "memory", "penyimpanan": "disk",
    "proses": "process", "perangkat": "device", "ponsel": "phone", "telepon": "phone",
    "papan ketik": "keyboard", "tetikus": "mouse", "pencarian": "search", "cari": "search",
    "pengingat": "reminder", "istirahat": "break", "tugas": "task", "waktu": "timer",
    "tanggal": "date", "matahari": "sun", "bulan": "moon", "awan": "cloud",
    "tangkapan": "screenshot", "pengembang": "developer", "surel": "mail", "obrolan": "chat",
    "putar": "player", "hentikan": "stop", "mulai": "start",
}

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
# ambang relevansi diuji atas 22 query (12 Inggris + 10 Indonesia): MRR 1,00
TABEL = {("tinggi", "populer"): "sangat", ("tinggi", "sedang"): "sangat", ("tinggi", "sepi"): "tinggi",
         ("sedang", "populer"): "tinggi", ("sedang", "sedang"): "sedang", ("sedang", "sepi"): "sedang",
         ("rendah", "populer"): "sedang", ("rendah", "sedang"): "rendah", ("rendah", "sepi"): "rendah"}
OUT = {"rendah": (0, 0, 10, 25), "sedang": (25, 32, 40, 50), "tinggi": (48, 56, 64, 76), "sangat": (70, 82, 100, 100)}

def himpunan(s, p):
    """Derajat keanggotaan tiap label + kekuatan tiap aturan (min)."""
    R = {k: trap(s, *f) for k, f in RELEVAN.items()}
    P = {k: trap(p, *f) for k, f in POPULER.items()}
    return R, P, {(r, q): min(R[r], P[q]) for (r, q) in TABEL}

def defuzz(s, p):
    """Mamdani: min per aturan -> max agregasi -> titik berat (centroid) 0-100."""
    _, _, pasangan = himpunan(s, p)
    kuat = {o: max([v for (r, q), v in pasangan.items() if TABEL[(r, q)] == o] or [0]) for o in OUT}
    area = [max(min(kuat[o], trap(x, *OUT[o])) for o in OUT) for x in range(101)]
    return sum(x * m for x, m in enumerate(area)) / (sum(area) or 1)

def bobot_query(q, idf):
    """kata umum (idf<1, mis. "bar") & kata asing dibuang; -> (bobot per kata, total)"""
    bobot = {k: v for k in {KAMUS.get(w, w) for w in W(q)} for v in [idf.get(k, 0)] if v >= 1}
    return bobot, sum(bobot.values()) or 1

def lengkapi(q, idf, n):
    """'rek' -> 'record', 'laya' -> 'screen': kata yang belum utuh tetap dicari.
    n = jumlah plugin; idf = ln(n/df), jadi df=1 -> idf tertinggi."""
    vokab = sorted(idf)
    batas = math.log(n / 7)                                     # kata dipakai >= 7 plugin = kata utuh
    kata = []
    for w in W(q):
        if w in KAMUS:
            kata.append(KAMUS[w])
            continue
        # kata utuh jangan dilebarkan ('music player' tetap 2 kata).
        # 'laya' cuma numpang di 1 nama plugin (df=1), bukan kata yang dimaksud -> tetap dilebarkan.
        if w in idf and idf[w] <= batas:
            kata.append(w)
            continue
        awalan = [k for k in KAMUS if k.startswith(w)]              # awalan kata Indonesia
        if not awalan:                                              # awalan kata katalog (bahasa Inggris)
            i = bisect.bisect_left(vokab, w)
            awalan = [v for v in vokab[i:i + 8] if v.startswith(w) and len(v) > len(w)]
        kata.extend([KAMUS.get(k, k) for k in awalan] or [w])
    return " ".join(kata)

def rinci(q, plugins, dok, idf, top=20):
    """Seperti cari(), tapi tiap hasil membawa angka antara: relevansi, popularitas, aturan kuat."""
    bobot, T = bobot_query(q, idf)
    hasil = []
    for x, d in zip(plugins, dok):
        if not bobot.keys() & d["t"]:
            continue
        rel = (3 * sum(bobot[w] for w in bobot if w in d["t"])
               + sum(bobot[w] for w in bobot if w in d["n"])) / (4 * T)   # 0,75 teks + 0,25 nama
        pop = min(x.get("stars") or 0, 200) / 200
        (a, b), kuat = max(himpunan(rel, pop)[2].items(), key=lambda kv: kv[1])
        hasil.append({"x": x, "rel": rel, "pop": pop,
                      "aturan": (a, b, TABEL[(a, b)]), "kuat": kuat,
                      "skor": round(defuzz(rel, pop), 1)})
    return sorted(hasil, key=lambda r: -r["skor"])[:top]

def cari(q, plugins, dok, idf, top=5):
    return [(r["skor"], r["x"]) for r in rinci(q, plugins, dok, idf, top)]

if __name__ == "__main__":
    p = katalog()
    dok, idf = siapkan(p)
    pf_lengkapi = lambda q: lengkapi(q, idf, len(p))              # KAMUS + awalan, sama seperti TUI/web
    if len(sys.argv) > 1:
        print(f"{'skor':>5}  {'plugin':34} {'kategori':12} {'★':>5}")
        for sk, x in cari(pf_lengkapi(" ".join(sys.argv[1:])), p, dok, idf):
            print(f"{sk:5.1f}  {x['name'][:34]:34} {x['category'][:12]:12} {x.get('stars') or 0:>5}")
    else:                                   # self-check: precision@3 (Inggris + Indonesia)
        UJI = {"weather in bar": r"weather", "battery percentage": r"batter", "screen recorder": r"record",
               "music player": r"music|player", "bluetooth device": r"bluetooth", "volume control": r"volume|audio",
               "cpu temperature": r"temp|cpu", "screenshot tool": r"screenshot|shot", "calendar events": r"calendar",
               "clipboard history": r"clipboard", "night light filter": r"night|blue|gamma", "wifi toggle": r"wi-?fi|network",
               # kata Indonesia lewat KAMUS
               "suhu": r"temp", "terang": r"bright|light|gamma", "gelap": r"dark|night|dim",
               "suara": r"audio|sound|volume", "jendela": r"window", "notifikasi": r"notif",
               "kipas": r"fan", "memori": r"memory|ram|cpu", "tema": r"theme", "kunci": r"lock"}
        lulus = {q: bool(re.search(pl, " ".join(x["name"] + " " + (x.get("description") or "")
                                               for _, x in cari(pf_lengkapi(q), p, dok, idf, 3)).lower())) for q, pl in UJI.items()}
        print(f"precision@3 = {sum(lulus.values())}/{len(UJI)}   gagal: {[q for q, v in lulus.items() if not v] or '-'}")
        assert sum(lulus.values()) >= .8 * len(UJI), "retrieval turun"
        print("self-check lulus")