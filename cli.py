"""Omarchy Plugin Finder - TUI (curses, stdlib).
    python3 cli.py            # ketik untuk cari, ↑/↓ pilih, Enter buka repo, Esc keluar
"""
import curses, os, subprocess, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plugin_finder_fuzzy as pf                      # cari(), katalog(), siapkan()

PLUGINS = pf.katalog()
DOK, IDF = pf.siapkan(PLUGINS)
TOPN = 200                                            # hasil maksimum yang disimpan

def tampil(stdscr, q, hasil, pilih):
    stdscr.erase()
    h, w = stdscr.getmaxyx()
    stdscr.addnstr(0, 0, ">" + (q or " ketik kebutuhan plugin…"), w - 1, curses.A_BOLD)
    stdscr.hline(1, 0, curses.ACS_HLINE, w)
    if not hasil:
        stdscr.addnstr(2, 1, "tidak ada plugin cocok", w - 2)
    for i, (sk, x) in enumerate(hasil[: max(0, h - 4)]):
        baris = f"{sk:5.1f}  {x['name'][:30]:30} {x['category'][:13]:13} ★{x.get('stars') or 0}"
        stdscr.addnstr(2 + i, 1, baris, w - 2, curses.A_REVERSE if i == pilih else curses.A_NORMAL)
    footer = "↑↓ pilih · Enter buka · Esc keluar" + (f" · {len(hasil)} hasil" if hasil else "")
    stdscr.addnstr(h - 1, 0, footer, w - 1, curses.A_DIM)
    stdscr.refresh()

def main(stdscr):
    curses.curs_set(1)
    stdscr.keypad(True)
    q, hasil, pilih = "", [], 0
    while True:
        tampil(stdscr, q, hasil, pilih)
        k = stdscr.getch()
        if k in (27,):                                # Esc keluar
            return
        if k in (curses.KEY_BACKSPACE, 127, 8):
            q, pilih = q[:-1], 0
        elif k == curses.KEY_UP:
            pilih = max(0, pilih - 1)
        elif k == curses.KEY_DOWN:
            pilih = min(len(hasil) - 1, pilih + 1)
        elif k in (10, 13, 343):                      # Enter -> buka repo
            if hasil:
                url = hasil[pilih][1].get("repo") or ""
                if url:
                    subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif 32 <= k < 127:
            q, pilih = q + chr(k), 0
        else:
            continue
        hasil = pf.cari(q, PLUGINS, DOK, IDF, TOPN) if q.strip() else []

if __name__ == "__main__":
    curses.wrapper(main)