# Omarchy Plugin Finder — penjelasan per bagian kode

File: `plugin_finder_fuzzy.py` (75 baris, mesin pencari) + `cli.py` (80 baris, TUI curses).
Python stdlib saja, tanpa `pip install`.
Metode: **Fuzzy Mamdani** — 2 input, 9 aturan, defuzzifikasi centroid.

```bash
python3 plugin_finder_fuzzy.py                 # self-check: precision@3
python3 plugin_finder_fuzzy.py rekam layar     # cari plugin
python3 cli.py                                 # TUI: ketik, ↑↓ pilih, Enter buka repo
```

---

## 1. Konstanta

```python
URL   = "https://plugins.omarchy.org/catalog.json"
CACHE = pathlib.Path.home() / ".cache" / "omarchy-finder.json"
KAMUS = dict(zip("suhu cuaca baterai layar rekam ...".split(),
                 "temperature weather battery screen record ...".split()))
```

- `URL` — katalog resmi plugin Omarchy (JSON 18 MB, 7.262 plugin per Des 2026).
- `CACHE` — disimpan di `~/.cache/`, bukan folder proyek, supaya file 18 MB tidak ikut ke-commit/tersinkron.
- `KAMUS` — katalognya bahasa Inggris, jadi 81 kata Indonesia sehari-hari dipetakan ke Inggris. Kalau kata tidak dikenal, awalan kamus dipakai (`teran` → `terang` → `brightness`); kalau tetap tak ketemu, kata dipakai apa adanya dan otomatis gugur bila tak ada di katalog (lihat bagian 5).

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

Versi pertama `trap` memakai `if x <= a or x >= d: return 0.` sehingga di **tepi** himpunan (x = 0 atau x = 1) hasilnya 0, bukan 1. Akibatnya plugin dengan relevansi sempurna 1,0 atau 200+ bintang dapat skor 0 — "LetsFG Flights" (2.314 bintang) hilang total dari hasil query `flights`. Sekarang tepi masuk (`<`, `>`) dan bentuk bahu mengembalikan 1. Ini contoh bug yang tidak terlihat tanpa uji kasus ekstrem: precision@3 tetap 12/12 di kedua versi.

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

Dihitung ulang tiap run (0,16 s), **tidak** disimpan ke disk — tidak sepadan menulis cache 2 MB untuk menghemat 0,16 detik.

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
2. **Relevansi tidak bisa dikalahkan popularitas.** Plugin sangat relevan tapi sepi bintang tetap "tinggi"; plugin populer tapi tak relevan cuma "sedang".

Ambang `RELEVAN` tidak dikarang: kandidat 0,06/0,15/0,22/0,34 menghasilkan MRR 0,85 (buruk), 0,15/0,30/0,45/0,65 menghasilkan MRR 1,00. Uji ini yang dilaporkan di flyer.

## 6. Mesin Mamdani + pencarian

```python
def defuzz(s, p):
    R, P = fuzzifikasi relevansi & popularitas
    kuat = {o: max([min(R[r], P[q]) for aturan yang menuju o]) for o in OUT}   # (1)+(2)
    area = [max(min(kuat[o], trap(x, *OUT[o])) for o in OUT) for x in range(101)]  # (3)
    return sum(x * m for x, m in enumerate(area)) / (sum(area) or 1)
```

Tiga langkah Mamdani, berurutan:

1. **Implikasi (`min`)** — kekuatan satu aturan = nilai terkecil dari syaratnya. Relevan 0,8 + populer 0,3 → aturan aktif 0,3.
2. **Agregasi (`max`)** — beberapa aturan menuju kelas output sama → ambil yang terkuat.
3. **Defuzzifikasi (centroid)** — area hasil potong dirangkum jadi satu angka 0–100 dengan penjumlahan di 101 titik.

```python
bobot = {k: v for k in {KAMUS.get(w, w) for w in W(q)} for v in [idf.get(k, 0)] if v >= 1}
```

**`>= 1`** membuang kata super-umum ("bar", "widget") dan kata yang tidak ada di katalog. Tanpa ini, query "widget cuaca" didominasi kata "widget" dan hasilnya ngawur.

```python
hasil = [(defuzz((3*teks + 1*nama) / (4*T), bintang/200), x)
         for x, d in zip(plugins, dok) if bobot.keys() & d["t"]]
```

- **`3:1`** (0,75 teks + 0,25 nama) — cocok di nama plugin dihargai ekstra. Efeknya besar: "battery percentage" naik dari asal-asalan ke "Power + Battery Health".
- **`if bobot.keys() & d["t"]`** — **potong kandidat**: plugin yang tidak memuat satu kata pun dari query tidak dihitung. Skornya pasti 0 (`defuzz(0, apa pun) = 0`), tapi tetap makan waktu. Query "rekam layar" hanya menyisakan 527 dari 7.262 kandidat → 1,9 s jadi 153 ms, hasil identik.

## 7. Dua mode

```python
if len(sys.argv) > 1:   # mode cari: query = semua argumen digabung
else:                   # mode self-check
```

Self-check menguji 12 query dan menghitung **precision@3** (dari 3 hasil teratas, ada yang relevan?). Hasil: **12/12**.

```python
assert sum(lulus.values()) >= .8 * len(UJI), "retrieval turun"
```

Satu-satunya test di proyek. Fungsinya nyata: kalau katalog berubah atau ambang fuzzy diutak-atik dan mutunya turun, skrip langsung gagal — bukan diam-diam memburuk.

## 8. Metrik untuk flyer

| Metrik | Arti | Hasil |
|---|---|---|
| precision@3 | dari 3 hasil teratas, ada yang relevan? | **12/12 = 1,00** |
| MRR | 1/peringkat-terbaik-relevan, dirata-rata | **1,00** |
| MRR tanpa fuzzy (relevansi mentah) | pembanding | **1,00** |
| Waktu/query sebelum vs sesudah potong kandidat | 7.262 vs 527 plugin dihitung | **1,9 s → 153 ms** |

Baris ketiga wajib ditulis apa adanya di analisa: **fuzzy tidak menaikkan MRR di sini.** Perannya (a) mengubah dua input jadi skor 0–100 yang bisa dijelaskan, (b) memecah seri saat banyak plugin punya relevansi sama (0,75) memakai popularitas. Yang menaikkan mutu pencarian justru IDF, filter kata umum, dan bobot nama.

Kalau mau fuzzy ikut menaikkan akurasi: tambahkan input ketiga (kecocokan tag / kesegaran update) dan buat tabel 3×3×3. Itu perluasan dengan arah jelas, bukan sekadar menambah baris.

## 9. TUI: `cli.py`

Antarmuka curses, 80 baris. Semua pencarian tetap di `plugin_finder_fuzzy`; file ini cuma soal tampilan dan tombol.

```python
PLUGINS = pf.katalog()
DOK, IDF = pf.siapkan(PLUGINS)
VOKAB = sorted(IDF)
```

Katalog dan IDF disiapkan **sekali** di awal (0,7 s), bukan tiap ketikan — itu sebabnya mengetik terasa instan.

```python
def lengkapi(q):
    """'rek' -> 'record', 'laya' -> 'screen': kata yang belum utuh tetap dicari."""
    for w in pf.W(q):
        if w in pf.KAMUS: kata.append(pf.KAMUS[w]); continue
        awalan = [k for k in pf.KAMUS if k.startswith(w)]        # awalan kata Indonesia
        if not awalan:                                            # awalan kata katalog
            i = bisect.bisect_left(VOKAB, w)
            awalan = [v for v in VOKAB[i:i + 8] if v.startswith(w) and len(v) > len(w)]
        kata.extend([pf.KAMUS.get(k, k) for k in awalan] or [w])
```

Kenapa perlu: query dicocokkan **per kata utuh**. Mengetik "rek" tidak cocok dengan apa pun (katalog berisi "record", bukan "rek"), jadi selama 3 ketikan pertama layar kosong — padahal huruf per huruf itulah cara orang memakai TUI. `lengkapi` menerjemahkan awalan: "rek" → "record", "laya" → "screen", "suh" → "temperature". Hasil teratas tidak berubah setelah huruf dilanjutkan ("rek", "reka", "rekam", "rekam layar" → Reel), jadi kandidat tidak melompat-lompat saat mengetik.

`bisect` dipakai karena `VOKAB` (13.411 kata, terurut) bisa dicari posisi awal awalan dalam O(log n); pencocokan awalan lalu hanya menyapu 8 kata di sekitarnya, bukan 13 ribu.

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