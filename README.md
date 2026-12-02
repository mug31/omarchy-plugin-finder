# Omarchy Plugin Finder

Cari plugin [Omarchy](https://plugins.omarchy.org) dari terminal — ketik kebutuhanmu, dapat plugin yang cocok beserta skornya.
Tanpa browser, tanpa `pip install`: Python 3 stdlib saja.

## Pakai

```bash
python3 cli.py                               # TUI: ketik untuk cari, ↑/↓ pilih, Enter buka repo, Esc keluar
python3 plugin_finder_fuzzy.py rekam layar    # mode CLI, cetak 5 hasil teratas
python3 plugin_finder_fuzzy.py                # self-check (12 query, precision@3)
```

Di TUI: `PgUp`/`PgDn` satu layar, `Ctrl-U` hapus semua, `Ctrl-W` hapus satu kata. Kata yang belum selesai diketik tetap dicari (`rek` → `record`, `laya` → `screen`).

Query boleh bahasa Indonesia (`rekam layar`, `suhu`, `baterai`) — 12 kata umum dipetakan otomatis ke istilah Inggris katalog.

Katalog 7.195 plugin (18 MB) diunduh sekali, lalu dipakai dari cache `~/.cache/omarchy-finder.json` selama 24 jam. Run berikutnya jalan offline.

## Cara kerjanya singkat

- **IDF** — kata langka ("recorder") berbobot besar, kata umum ("widget", "bar") hampir nol dan dibuang.
- **Bobot nama** — cocok di nama plugin dihargai 3× dibanding cocok di deskripsi.
- **Fuzzy Mamdani** — dua input (relevansi teks, popularitas bintang) diolah 9 aturan jadi satu skor 0–100, sehingga hasil bisa diurutkan dan dijelaskan, bukan sekadar benar/salah.
- **Potong kandidat** — plugin tanpa satu pun kata query tidak dihitung: query "rekam layar" cukup menilai 521 dari 7.195 plugin, 1,9 s → 113 ms.

Hasil uji: precision@3 12/12, MRR 1,00.

## File

| File | Isi |
|---|---|
| `plugin_finder_fuzzy.py` | mesin pencari + fuzzy (75 baris), bisa dipakai langsung atau di-import |
| `cli.py` | antarmuka TUI (curses), memakai `plugin_finder_fuzzy` |
| `PENJELASAN.md` | bedah kode baris per baris, alasan tiap ambang & metrik |

## Syarat

Linux dengan `python3` (3.8+) dan `xdg-open` kalau mau Enter membuka repo di browser. Terminal sungguhan untuk `cli.py` — curses tidak jalan di pipe/redirect.
