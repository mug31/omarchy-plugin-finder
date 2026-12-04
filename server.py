"""Versi web Omarchy Plugin Finder: python3 server.py lalu buka http://localhost:8000
    Python cuma dua tugas:
      1. /api/cari?q=... -> jalankan mesin fuzzy, kirim JSON (skor + angka antar)
      2. alamat lain      -> kirim file tampilan dari folder web/
    Algoritmanya tetap di plugin_finder_fuzzy.py.
"""
import json, mimetypes, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import plugin_finder_fuzzy as pf

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
PLUGINS = pf.katalog()
DOK, IDF = pf.siapkan(PLUGINS)
TOPN = 40                                   # yang dikirim ke browser


def hasil(q, top=TOPN):
    utuh = pf.lengkapi(q, IDF, len(PLUGINS))         # 'rek' -> 'record', 'laya' -> 'screen'
    bobot, _ = pf.bobot_query(utuh, IDF)
    t0 = time.perf_counter()
    hits = pf.rinci(utuh, PLUGINS, DOK, IDF, top)
    ms = (time.perf_counter() - t0) * 1000
    return {
        "q": q,
        "dipetakan": utuh,
        "kata": list(bobot),                          # kata yang dipakai (idf >= 1)
        "total": len(PLUGINS),
        "kandidat": sum(1 for d in DOK if bobot and bobot.keys() & d["t"]),
        "ms": round(ms),
        "hasil": [{"skor": r["skor"], "rel": round(r["rel"], 2), "pop": round(r["pop"], 2),
                   "aturan": r["aturan"], "kuat": round(r["kuat"], 2),
                   "name": x["name"], "description": x.get("description") or "",
                   "author": x.get("author") or "", "category": x.get("category") or "",
                   "tags": x.get("tags") or [], "stars": x.get("stars") or 0,
                   "kind": x.get("kind") or "", "status": x.get("status") or "",
                   "repo": x.get("repo") or ""}
                  for r in hits for x in [r["x"]]],
    }


class Handler(BaseHTTPRequestHandler):
    def kirim(self, kode, isi, tipe):
        self.send_response(kode)
        self.send_header("Content-Type", tipe)
        self.send_header("Content-Length", str(len(isi)))
        self.end_headers()
        self.wfile.write(isi)

    def do_GET(self):
        url = urlparse(self.path)

        if url.path == "/api/cari":
            q = parse_qs(url.query).get("q", [""])[0]
            isi = json.dumps(hasil(q) if q.strip() else {"hasil": [], "q": q}, ensure_ascii=False).encode()
            return self.kirim(200, isi, "application/json; charset=utf-8")

        nama = "index.html" if url.path == "/" else url.path.lstrip("/")
        path = os.path.normpath(os.path.join(WEB, nama))
        if not path.startswith(WEB + os.sep) or not os.path.isfile(path):
            return self.kirim(404, b"tidak ditemukan", "text/plain; charset=utf-8")
        tipe = mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as f:
            self.kirim(200, f.read(), tipe + ("; charset=utf-8" if tipe.startswith("text") else ""))

    def log_message(self, *args):
        pass                                  # jangan penuhi terminal dengan log tiap request


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000     # dotdeps web.py juga pakai 8000
    print(f"Buka http://localhost:{port}  (Ctrl+C untuk berhenti)")
    ThreadingHTTPServer(("localhost", port), Handler).serve_forever()
