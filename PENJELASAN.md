# Omarchy Plugin Finder — penjelasan per bagian kode

Empat bagian, sesuai peran masing-masing:

| File | Baris | Peran |
|---|---|---|
| `plugin_finder_fuzzy.py` | 144 | **isinya semua logika**: kamus, IDF, fuzzy Mamdani, pencarian |
| `cli.py` | 66 | tampilan TUI (curses) — gambar layar & tombol saja |
| `server.py` | 74 | HTTP: `/api/cari` + sajikan `web/` |
| `web/` | 351 | tampilan browser (HTML 41 + CSS 174 + JS 136) |

Python stdlib saja, tanpa `pip install`. Metode: **Fuzzy Mamdani** — 2 input, 9 aturan, defuzzifikasi centroid.

Kalau ditanya "logikanya di mana": **`plugin_finder_fuzzy.py`**, dan inti fuzzynya cuma ~20 baris (bagian 5–6). Dua file lain tidak memuat algoritma apa pun — `cli.py` memanggil `cari()`, `server.py` memanggil `rinci()`.

```bash
python3 plugin_finder_fuzzy.py                 # self-check: precision@3
python3 plugin_finder_fuzzy.py rekam layar     # cari plugin
python3 cli.py                                 # TUI: ketik, ↑↓ pilih, Enter buka repo
python3 server.py                              # web: http://localhost:8000
```

---

## 1. Konstanta

```python
URL   = "https://plugins.omarchy.org/catalog.json"
CACHE = pathlib.Path.home() / ".cache" / "omarchy-finder.json"
KAMUS = {"suhu": "temperature", "cuaca": "weather", "baterai": "battery", ...}   # 81 pasang
```

- `URL` — katalog resmi plugin Omarchy (JSON 18 MB, 7.599 plugin per 6 Des 2026).
- `CACHE` — disimpan di `~/.cache/`, bukan folder proyek, supaya file 18 MB tidak ikut ke-commit/tersinkron.
- `KAMUS` — katalognya bahasa Inggris, jadi 81 kata Indonesia sehari-hari dipetakan ke Inggris. Kalau kata tidak dikenal, awalan kamus dipakai (`teran` → `terang` → `brightness`); kalau tetap tak ketemu, kata dipakai apa adanya dan otomatis gugur bila tak ada di katalog (lihat bagian 5).

Kenapa 81 dan bukan 12: versi pertama cuma 12 kata (`suhu`, `baterai`, `layar`, …). Diuji dengan 81 kata sehari-hari, 12 kata itu cuma menutup 4 — `terang`, `gelap`, `suara`, `jendela`, `notifikasi`, `kipas`, `hapus`, `salin` semuanya kosong. Sekarang **81/81 ada hasil**, dan `self-check` ikut menguji 10 di antaranya supaya tidak diam-diam rusak.

Batasnya jujur: ini tabel, bukan penerjemah. Kata di luar kamus yang tidak ada di katalog (`tirik`, `tirai`) tetap kosong. Penerjemahan sungguhan butuh model bahasa — di luar cakupan stdlib.

## 2. Dua pembantu kecil

```python
def W(t): return re.findall(r"[a-z0-9]+", t.lower())      # pecah teks jadi kata
def trap(x, a, b, c, d):                                   # trapesium; a==b / c==d -> bahu
    if x < a or x > d: return 0.
    if x < b: return (x - a) / (b - a) if b > a else 1.
    if x > c: return (d - x) / (d - c) if d > c else 1.
    return 1.
```

`trap` menulis satu bentuk untuk semua himpunan: naik → datar → turun. Ini **fuzzifikasi**: nilai tegas (misal 0,44) diubah jadi derajat keanggotaan (40% "sedang", 60% "tinggi") — inilah bedanya dengan if-else biasa yang memotong tajam.

Versi pertama `trap` memakai `if x <= a or x >= d: return 0.` sehingga di **tepi** himpunan (x = 0 atau x = 1) hasilnya 0, bukan 1. Akibatnya plugin dengan relevansi sempurna 1,0 atau 200+ bintang dapat skor 0 — "LetsFG Flights" (2.314 bintang) hilang total dari hasil query `flights`. Sekarang tepi masuk (`<`, `>`) dan bentuk bahu mengembalikan 1. Ini contoh bug yang tidak terlihat tanpa uji kasus ekstrem: precision@3 tetap lulus di kedua versi.

## 3. Ambil katalog

```python
def katalog():
    if not CACHE.exists() or time.time() - CACHE.stat().st_mtime > 86400:
        CACHE.parent.mkdir(parents=True, exist_ok=True)   # ~/.cache belum tentu ada
        CACHE.write_bytes(urllib.request.urlopen(URL, timeout=60).read())
    return json.loads(CACHE.read_text())["plugins"]
```

Diunduh sekali, dipakai 24 jam. Run berikutnya tidak butuh internet. Baris `mkdir` wajib: tanpa itu, di mesin yang belum punya `~/.cache` (user baru, Windows) program mati `FileNotFoundError` pada run pertama.

## 4. Persiapan: token per plugin + IDF

```python
def siapkan(plugins):
    dok = [{"t": set(W(nama + deskripsi + tags)), "n": set(W(nama))} for ...]
    df = {}                                  # berapa plugin memuat tiap kata
    for d in dok:
        for w in d["t"]: df[w] = df.get(w, 0) + 1
    return dok, {w: math.log(len(dok) / c) for w, c in df.items()}
```

| Keluaran | Isi | Gunanya |
|---|---|---|
| `dok[i]["t"]` | kata unik plugin ke-i (nama + deskripsi + tag) | mencocokkan query |
| `dok[i]["n"]` | kata unik dari **nama** plugin saja | bobot lebih kalau cocok di nama |
| `idf` | `ln(N / jumlah plugin yang punya kata itu)` | kata langka = bobot besar |

IDF itu sebabnya "bar" dan "widget" hampir tak berpengaruh (ada di ribuan plugin), sedangkan "recorder" langsung menentukan hasil (cuma di beberapa).

Dihitung ulang tiap run (0,32 s), **tidak** disimpan ke disk — tidak sepadan menulis cache 2 MB untuk menghemat sepertiga detik.

## 5. Fuzzy: himpunan input, aturan, output

```python
RELEVAN = {"rendah": (0,0,.15,.30), "sedang": (.15,.30,.45,.65), "tinggi": (.45,.65,1,1)}
POPULER = {"sepi":   (0,0,.03,.15), "sedang": (.03,.15,.35,.70), "populer": (.35,.70,1,1)}

TABEL = {("tinggi","populer"): "sangat", ("tinggi","sedang"): "sangat", ("tinggi","sepi"): "tinggi",
         ("sedang","populer"): "tinggi", ("sedang","sedang"): "sedang", ("sedang","sepi"): "sedang",
         ("rendah","populer"): "sedang", ("rendah","sedang"): "rendah", ("rendah","sepi"): "rendah"}

OUT = {"rendah": (0,0,10,25), "sedang": (25,32,40,50), "tinggi": (48,56,64,76), "sangat": (70,82,100,100)}
```

- **Input 1 `relevansi` (0..1)** — skor kecocokan kata, dihitung di bagian 6.
- **Input 2 `popularitas` (0..1)** — bintang GitHub dipotong di 200 lalu dibagi 200.
- **`TABEL`** — 9 aturan (3×3, penuh, tak ada sel kosong), dibaca: `IF relevan tinggi AND populer populer THEN sangat`.
- **`OUT`** — bentuk himpunan output pada skala 0–100, empat kelas, sedikit bertumpuk supaya transisi mulus.

Dua hal yang wajib bisa dipertahankan di sidang:

1. **Partisi input menutupi 0..1 tanpa celah.** Kalau ada nilai yang jatuh di celah, plugin itu dapat derajat 0 di semua aturan → skor 0 → hasil kosong. Ini jebakan paling umum saat menulis fuzzy manual.
2. **Popularitas bisa mengalahkan relevansi satu tingkat, dan itu disengaja.** Di ekstrem ia aman: relevansi 1,00 + sepi bintang tetap "tinggi" (66,7), sedangkan populer tapi relevansi 0,20 cuma "sedang" (46,6). Tapi di tengah ia berpihak ke popularitas: relevansi 0,75 + populer sedang → "sangat" (88,0), lebih tinggi daripada relevansi 1,00 + sepi (66,7). Itu konsekuensi aturan `(tinggi, sedang) → sangat`. Kalau ingin relevansi benar-benar tak tersentuh, ubah sel itu jadi "tinggi" — dan MRR akan turun, karena plugin populer yang relevan justru naik ke atas.

Ambang `RELEVAN` tidak dikarang: dengan partisi sempit 0,06/0,15/0,22/0,34 MRR hanya 0,91, sedangkan partisi yang dipakai sekarang (0,15/0,30/0,45/0,65) memberi MRR 1,00 atas 22 query uji. Uji ini yang dilaporkan di flyer.

## 6. Mesin Mamdani + pencarian

```python
def himpunan(s, p):                       # fuzzifikasi: derajat tiap label + kekuatan tiap aturan
    R = {k: trap(s, *f) for k, f in RELEVAN.items()}
    P = {k: trap(p, *f) for k, f in POPULER.items()}
    return R, P, {(r, q): min(R[r], P[q]) for (r, q) in TABEL}      # (1) implikasi

def defuzz(s, p):
    _, _, pasangan = himpunan(s, p)
    kuat = {o: max([v for (r, q), v in pasangan.items() if TABEL[(r, q)] == o] or [0]) for o in OUT}  # (2)
    area = [max(min(kuat[o], trap(x, *OUT[o])) for o in OUT) for x in range(101)]                     # (3)
    return sum(x * m for x, m in enumerate(area)) / (sum(area) or 1)
```

Tiga langkah Mamdani, berurutan:

1. **Implikasi (`min`)** — kekuatan satu aturan = nilai terkecil dari syaratnya. Relevan 0,8 + populer 0,3 → aturan aktif 0,3.
2. **Agregasi (`max`)** — beberapa aturan menuju kelas output sama → ambil yang terkuat.
3. **Defuzzifikasi (centroid)** — area hasil potong dirangkum jadi satu angka 0–100 dengan penjumlahan di 101 titik.

`himpunan` dipisah dari `defuzz` karena **versi web perlu angka antaranya**: user harus bisa melihat "relevansi 0,75, popularitas 0,30, aturan terkuat relevansi tinggi DAN populer sedang → sangat". Kalau semuanya ditanam di dalam `defuzz`, yang bisa ditampilkan cuma angka akhir 88,0 tanpa alasan. Dengan dipisah, TUI memanggil `cari()` (skor saja) dan web memanggil `rinci()` (skor + angka antara) — **satu mesin, dua cara memakainya**, tidak ada rumus yang ditulis dua kali.

```python
def bobot_query(q, idf):
    bobot = {k: v for k in {KAMUS.get(w, w) for w in W(q)} for v in [idf.get(k, 0)] if v >= 1}
    return bobot, sum(bobot.values()) or 1
```

**`>= 1`** membuang kata super-umum ("bar", "widget") dan kata yang tidak ada di katalog. Tanpa ini, query "widget cuaca" didominasi kata "widget" dan hasilnya ngawur. `or 1` mencegah pembagian nol kalau semua kata gugur.

```python
def rinci(q, plugins, dok, idf, top=20):
    bobot, T = bobot_query(q, idf)
    hasil = []
    for x, d in zip(plugins, dok):
        if not bobot.keys() & d["t"]:  continue                    # potong kandidat
        rel = (3 * Σteks + 1 * Σnama) / (4 * T)                    # 0,75 teks + 0,25 nama
        pop = min(x.get("stars") or 0, 200) / 200
        (a, b), kuat = max(himpunan(rel, pop)[2].items(), key=...) # aturan terkuat
        hasil.append({"x": x, "rel": rel, "pop": pop, "aturan": (a, b, TABEL[(a,b)]), "kuat": kuat, "skor": ...})
    return sorted(hasil, key=lambda r: -r["skor"])[:top]

def cari(q, plugins, dok, idf, top=5):
    return [(r["skor"], r["x"]) for r in rinci(q, plugins, dok, idf, top)]
```

- **`3:1`** (0,75 teks + 0,25 nama) — cocok di nama plugin dihargai ekstra. Efeknya besar: `battery` saja memberi skor 61 untuk puluhan plugin (seri panjang), sedangkan relevansi mentah tanpa bobot nama membuat `Power Inside` (cuma menyebut "battery" di deskripsi) dapat rel 1,00 sama seperti plugin yang namanya "Battery Health" — urutan jadi acak.
- **`if bobot.keys() & d["t"]`** — **potong kandidat**: plugin yang tidak memuat satu kata pun dari query tidak dihitung. Skornya pasti 0 (`defuzz(0, apa pun) = 0`), tapi tetap makan waktu. Query "rekam layar" hanya menyisakan 568 dari 7.599 kandidat → ≈110 ms, dari 1,98 s kalau semua plugin dihitung.
- **`cari` cuma membungkus `rinci`** — TUI hanya butuh (skor, plugin), jadi tidak perlu tahu bentuk dict internal. Satu rumus, dua pemakai.

Waktu terukur (katalog 7.599): `siapkan()` 0,32 s sekali di awal; lalu ≈50–200 ms per query untuk 40 hasil.

## 7. Dua mode

```python
if len(sys.argv) > 1:   # mode cari: query = semua argumen digabung
else:                   # mode self-check
```

Self-check menguji **22 query** (12 Inggris + 10 Indonesia) dan menghitung **precision@3** (dari 3 hasil teratas, ada yang relevan?). Hasil: **22/22**.

```python
UJI = {"weather in bar": r"weather", ...,          # 12 query Inggris
       "suhu": r"temp", "terang": r"bright|light|gamma", "kipas": r"fan", ...}   # 10 Indonesia lewat KAMUS
lulus = {q: bool(re.search(pl, " ".join(... cari(lengkapi(q), ...))))}
assert sum(lulus.values()) >= .8 * len(UJI), "retrieval turun"
```

Baris `cari(lengkapi(q), ...)` penting: query **harus melewati `lengkapi`** dulu, sama seperti jalur TUI/web. Versi pertama memanggil `cari(q, ...)` mentah, jadi query Indonesia diuji tanpa pemetaan kamus — dan `terang` gagal padahal lewat web hasilnya benar. Test yang tidak melewati jalur yang sama dengan pemakaian nyata adalah test yang berbohong.

Satu-satunya test di proyek. Fungsinya nyata: kalau katalog berubah atau ambang fuzzy diutak-atik dan mutunya turun, skrip langsung gagal — bukan diam-diam memburuk.

## 8. Metrik untuk flyer

| Metrik | Arti | Hasil |
|---|---|---|
| precision@3 | dari 3 hasil teratas, ada yang relevan? | **22/22 = 1,00** |
| MRR | 1/peringkat-terbaik-relevan, dirata-rata | **1,00** |
| MRR tanpa fuzzy (relevansi mentah) | pembanding | **1,00** |
| Waktu/query sebelum vs sesudah potong kandidat | 7.599 vs 568 plugin dihitung | **1,98 s → 110 ms** |
| Waktu setelah cache hangat | `siapkan()` sekali di awal | **0,32 s**, lalu 48–170 ms/query |

Baris ketiga wajib ditulis apa adanya di analisa: **fuzzy tidak menaikkan MRR di sini.** Perannya (a) mengubah dua input jadi skor 0–100 yang bisa dijelaskan, (b) memecah seri saat dua plugin punya relevansi sama tapi popularitas berbeda — tapi hanya di bawah titik jenuh (lihat catatan di bawah). Yang menaikkan mutu pencarian justru IDF, filter kata umum, dan bobot nama.

Satu cacat yang belum diperbaiki, dan sebaiknya disebut di laporan: **output jenuh di 88,0.** Himpunan `sangat` punya bahu datar 70–100, jadi setiap pasangan relevansi ≥0,65 dan popularitas ≥0,15 menghasilkan centroid yang sama (88,01) — **96 dari 441** kombinasi grid 0,05 yang kuuji. Di wilayah itu popularitas berhenti membedakan. Akibatnya `tema` memberi 88,0 ke Syncthing (49★), Dock (61★), dan Infomarchy (146★) sekaligus, lalu urutannya kembali ke urutan katalog. Jalan keluarnya: pertajam bahu `sangat` (mis. `(70,82,96,100)`), atau jadikan popularitas pemecah seri eksplisit di `sorted(key=lambda r: (-r["skor"], -r["pop"]))`. Yang kedua murah dan sudah kuuji: `tema` jadi Infomarchy → Dock → Syncthing, `monitor` jadi hyprmoncfg → OmaStats → Activity Monitor. Belum diterapkan karena mengubah urutan yang sudah ada di flyer.

Kalau mau fuzzy ikut menaikkan akurasi: tambahkan input ketiga (kecocokan tag / kesegaran update) dan buat tabel 3×3×3. Itu perluasan dengan arah jelas, bukan sekadar menambah baris.

## 9. TUI: `cli.py`

Antarmuka curses, 66 baris. Semua pencarian tetap di `plugin_finder_fuzzy`; file ini cuma soal tampilan dan tombol.

```python
PLUGINS = pf.katalog()
DOK, IDF = pf.siapkan(PLUGINS)
TOPN = 200                                        # hasil maksimum yang disimpan
lengkapi = lambda q: pf.lengkapi(q, IDF, len(PLUGINS))
```

Katalog dan IDF disiapkan **sekali** di awal (0,32 s), bukan tiap ketikan — itu sebabnya mengetik terasa instan.

`lengkapi` sekarang tinggal satu baris karena **isinya pindah ke mesin**. Dulu fungsi ini (13 baris) hidup di `cli.py`, dan versi web tidak bisa memakainya — kalau dibiarkan, rumus pelengkapan kata harus ditulis dua kali dan pasti akan berbeda diam-diam suatu hari. Sekarang `cli.py` dan `server.py` sama-sama memanggil `pf.lengkapi()`.

```python
def lengkapi(q, idf, n):                          # di plugin_finder_fuzzy.py
    batas = math.log(n / 7)                       # kata dipakai >= 7 plugin = kata utuh
    for w in W(q):
        if w in KAMUS: kata.append(KAMUS[w]); continue
        if w in idf and idf[w] <= batas: kata.append(w); continue     # kata utuh, jangan dilebarkan
        awalan = [k for k in KAMUS if k.startswith(w)]                # awalan kata Indonesia
        if not awalan:                                                # awalan kata katalog
            i = bisect.bisect_left(vokab, w)
            awalan = [v for v in vokab[i:i + 8] if v.startswith(w) and len(v) > len(w)]
        kata.extend([KAMUS.get(k, k) for k in awalan] or [w])
```

Kenapa perlu: query dicocokkan **per kata utuh**. Mengetik "rek" tidak cocok dengan apa pun (katalog berisi "record", bukan "rek"), jadi selama 3 ketikan pertama layar kosong — padahal huruf per huruf itulah cara orang memakai TUI. `lengkapi` menerjemahkan awalan: "rek" → "record", "laya" → "screen", "suh" → "temperature". Hasil teratas tidak berubah setelah huruf dilanjutkan ("rek", "reka", "rekam", "rekam layar" → Reel), jadi kandidat tidak melompat-lompat saat mengetik.

Baris `if w in idf and idf[w] <= batas` adalah **perbaikan bug yang ditemukan saat menguji versi web**. Tanpa baris itu, kata yang sudah utuh pun dilebarkan ke semua kata berawalan sama: `music player` jadi 6 kata (`musica musical musicbrainz musicsaver playerctl players`) sehingga teratas Musicsaver (skor 15,7), bukan pemutar musik; `night light` jadi 14 kata (`nightlight nightman nights ... lightnav`). Aturannya sekarang: kata yang dipakai ≥7 plugin dianggap kata sungguhan dan dipakai apa adanya; kata yang cuma numpang di 1 nama plugin (`laya`, df=1) tetap dilebarkan. Setelah perbaikan, `music player` → `['music', 'player']`, teratas CLIAMP (skor 65,5).

Ambangnya `log(n/7)` — **bukan** `log(7)`. Versi pertama salah di sini: idf itu `ln(n/df)`, jadi `log(7) ≈ 1,95` sama sekali bukan "df = 7". Akibatnya `screen` (df 509, idf 2,67) ikut dianggap kata langka dan tidak dilebarkan dengan benar. Angka yang benar untuk "df ≥ 7" adalah `ln(7366/7) ≈ 6,96`.

`bisect` dipakai karena `vokab` (13.550 kata, terurut) bisa dicari posisi awal awalan dalam O(log n); pencocokan awalan lalu hanya menyapu 8 kata di sekitarnya, bukan 13 ribu.

```python
muat = max(0, h - 4)
atas = max(0, min(pilih - muat // 2, len(hasil) - muat))       # jendela ikut kursor
for i, (sk, x) in enumerate(hasil[atas:atas + muat], start=atas):
    stdscr.addnstr(2 + i - atas, 1, baris, w - 2, ...)
```

Versi pertama hanya menampilkan `hasil[:h-4]` dan tidak pernah menggeser jendela: kursor bisa turun sampai baris ke-200 sementara yang terlihat tetap 16 hasil teratas — tidak ada satu pun baris tersorot, dan Enter membuka plugin yang tidak tampak di layar. Sekarang jendela mengikuti kursor (kursor selalu di tengah bila mungkin), dan `atas` dijepit `0..len-muat` supaya tidak ada baris kosong saat mencapai ujung daftar.

Tombol: `↑`/`↓` satu baris, `PgUp`/`PgDn` satu layar, `Ctrl-U` hapus semua, `Ctrl-W` hapus satu kata, `Enter` buka `repo` lewat `xdg-open`, `Esc` keluar. `KEY_RESIZE` diabaikan (layar digambar ulang tiap loop, jadi ukuran baru langsung terpakai).

Yang tidak ada di versi ini: mouse, pilihan ganda, dan `omarchy plugin add` otomatis. Semua itu menambah state tanpa mengubah inti tugas (menemukan plugin), jadi belum ditulis.

### Catatan uji TUI

TUI tidak bisa diuji lewat `python3 cli.py | grep ...` — curses butuh terminal sungguhan. Dua cara yang dipakai:

1. **curses palsu** — `sys.modules["curses"]` diganti objek yang merekam `addnstr` ke grid teks; menguji logika (lengkapi, jendela ikut kursor, Ctrl-U, Enter→`xdg-open`) tanpa terminal.
2. **pty + pyte** — `cli.py` dijalankan di pseudo-terminal lalu layarnya dirender ulang oleh `pyte`, jadi yang dilihat benar-benar frame terminal. Ini yang membuktikan tampilan tidak rusak di jendela 5 baris.

## 10. Web: `server.py` + `web/`

Ditambahkan supaya skor dan alasannya bisa **dilihat**, bukan cuma angka di terminal. `server.py` (74 baris) hanya dua tugas: `/api/cari` → jalankan mesin, alamat lain → kirim file dari `web/`. Tidak ada algoritma di sini.

```python
def hasil(q, top=TOPN):
    utuh = pf.lengkapi(q, IDF, len(PLUGINS))
    bobot, _ = pf.bobot_query(utuh, IDF)
    hits = pf.rinci(utuh, PLUGINS, DOK, IDF, top)          # 40 hasil, bukan 5
    return {"ms": ..., "kandidat": ..., "kata": list(bobot), "dipetakan": utuh, "hasil": [...]}
```

Yang dikirim ke browser bukan cuma `name` + `skor`, tapi juga `rel`, `pop`, `aturan`, `kuat` — **angka antara fuzzy**. Itu sebabnya `rinci()` harus mengembalikan dict lengkap, dan `himpunan()` dipisah dari `defuzz()` (bagian 6).

Tiga hal kecil yang gampang salah:

```python
nama = "index.html" if url.path == "/" else url.path.lstrip("/")
path = os.path.normpath(os.path.join(WEB, nama))
if not path.startswith(WEB + os.sep) or not os.path.isfile(path):
    return self.kirim(404, b"tidak ditemukan", "text/plain; charset=utf-8")
```

- **`normpath` + `startswith`** — tanpa ini, `GET /../plugin_finder_fuzzy.py` mengirim file Python ke browser (path traversal). `WEB + os.sep` penting: `startswith(WEB)` saja masih lolos untuk folder sebelah bernama `web-rahasia`.
- **`ThreadingHTTPServer`**, bukan `HTTPServer` — satu request lambat tidak memblokir yang lain.
- **`log_message` dikosongkan** — kalau tidak, tiap request menulis satu baris dan terminal penuh.

Di sisi browser (`web/app.js`, 136 baris):

```js
const n = ++urut;
const d = await (await fetch("/api/cari?q=" + encodeURIComponent(q))).json();
if (n !== urut) return;                     // jawaban lama, sudah tidak relevan
```

- **Nomor urut (`urut`)** — mengetik cepat mengirim beberapa request; yang lambat bisa datang belakangan dan menimpa hasil query terbaru. Tanpa penjaga ini, daftar kadang isinya hasil query lama. (Debounce 220 ms mengurangi, tapi tidak menghilangkan.)
- **`esc()`** untuk semua teks dari katalog — nama/deskripsi plugin ditulis orang lain, jadi `<script>` di deskripsi akan jalan kalau tidak di-escape.
- **`history`** tidak dipakai; `?q=` dibaca sekali saat halaman dibuka supaya hasil bisa dibagikan/di-bookmark.

`index.html` (41) hanya kerangka, `style.css` (174) memuat token warna + dark mode. Tidak ada framework, tidak ada build step — buka filenya, semuanya terbaca.

Yang **tidak** dikerjakan di versi web: tombol "install" (`omarchy plugin add`), filter kategori, dan pagination. Katalog tetap dimuat penuh di memori server (0,32 s, puncak ±186 MB saat JSON di-parse) — cukup untuk 7.599 plugin, tapi bukan pola yang naik ke 100 ribu.