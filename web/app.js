// Omarchy Plugin Finder — sisi browser. Algoritmanya tetap di server (plugin_finder_fuzzy.py).
const $ = (s) => document.querySelector(s);
const elQ = $("#q"), elForm = $("#form"), elStatus = $("#status"),
      elResult = $("#result"), elVerdict = $("#verdict"),
      elList = $("#list"), elDetail = $("#detail");

let hasil = [], pilih = 0, timer = null, urut = 0, qTerakhir = "";

const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (v) => Math.round(v * 100);

async function cari(q) {
    const n = ++urut;
    if (!q.trim()) {
        elResult.classList.add("hidden");
        elStatus.textContent = "";
        hasil = [];
        return;
    }
    elStatus.classList.remove("error");
    elStatus.textContent = "Mencari…";
    try {
        const r = await fetch("/api/cari?q=" + encodeURIComponent(q));
        if (!r.ok) throw new Error("server " + r.status);
        const d = await r.json();
        if (n !== urut) return;                     // jawaban lama, sudah tidak relevan
        hasil = d.hasil;
        pilih = 0;
        elResult.classList.remove("hidden");

        const kata = d.kata.length ? d.kata.join(", ") : "—";
        const lebih = d.kandidat > hasil.length;
        elVerdict.innerHTML = d.kata.length
            ? `<span class="icon">${hasil.length}</span>
               <div><h2>${hasil.length}${lebih ? " teratas" : ""} dari ${d.kandidat.toLocaleString("id-ID")} kandidat</h2>
               <p>${d.total.toLocaleString("id-ID")} plugin di katalog · ${d.ms.toFixed(0)} ms · kata dipakai: <code>${esc(kata)}</code></p></div>`
            : `<span class="icon">0</span>
               <div><h2>Tidak ada kata yang bisa dipakai</h2>
               <p>Semua kata terlalu umum (idf &lt; 1) atau tidak ada di katalog. Coba kata lain.</p></div>`;

        elStatus.textContent = d.dipetakan && d.dipetakan.toLowerCase() !== q.trim().toLowerCase()
            ? `dicari sebagai “${d.dipetakan}”` : "";
        elList.innerHTML = hasil.length
            ? hasil.map((x, i) => `
                <button class="item${i === pilih ? " aktif" : ""}" data-i="${i}" role="option" aria-selected="${i === pilih}">
                  <span class="skor">${x.skor.toFixed(1)}</span>
                  <span class="label">
                    <span class="name">${esc(x.name)}</span>
                    <span class="dir">${esc(x.category)}${x.author ? " · " + esc(x.author) : ""}</span>
                  </span>
                  ${x.stars ? `<span class="badge star">★ ${x.stars}</span>` : ""}
                </button>`).join("")
            : `<p class="kosong">tidak ada plugin cocok</p>`;
        detail();
    } catch (e) {
        elStatus.classList.add("error");
        elStatus.textContent = "gagal cari: " + e.message;
    }
}

function detail() {
    const x = hasil[pilih];
    if (!x) {
        elDetail.innerHTML = `<p class="kosong">Pilih satu hasil untuk lihat kenapa skornya begitu.</p>`;
        return;
    }
    elDetail.innerHTML = `
      <h2>${esc(x.name)}</h2>
      <p class="byline">${esc(x.category)}${x.author ? " · oleh " + esc(x.author) : ""}
        ${x.status ? " · " + esc(x.status) : ""}</p>
      <p class="desc">${esc(x.description) || "<i>tanpa deskripsi</i>"}</p>

      <div class="besar"><span class="angka">${x.skor.toFixed(1)}</span><span class="dari">skor / 100</span></div>

      <div class="meter relevansi">
        <div class="baris"><span>relevansi teks</span><b>${pct(x.rel)}%</b></div>
        <div class="track"><div class="isi" style="width:${pct(x.rel)}%"></div></div>
      </div>
      <div class="meter popularitas">
        <div class="baris"><span>popularitas (${x.stars} ★)</span><b>${pct(x.pop)}%</b></div>
        <div class="track"><div class="isi" style="width:${pct(x.pop)}%"></div></div>
      </div>

      <div class="aturan">
        <div class="judul">aturan fuzzy terkuat</div>
        <ul>
          <li><code>relevansi ${esc(x.aturan[0])}</code> DAN <code>populer ${esc(x.aturan[1])}</code> → <b>${esc(x.aturan[2])}</b></li>
          <li>kekuatan aturan = ${x.kuat.toFixed(2)}</li>
        </ul>
      </div>

      ${x.tags.length ? `<div class="tags">${x.tags.map((t) => `<span>${esc(t)}</span>`).join("")}</div>` : ""}
      ${x.repo ? `<a class="buka" href="${esc(x.repo)}" target="_blank" rel="noopener">Buka repo ↗</a>` : ""}`;
}

function pilihIndex(i) {
    if (!hasil.length) return;
    pilih = Math.max(0, Math.min(hasil.length - 1, i));
    [...elList.querySelectorAll(".item")].forEach((b, j) => {
        b.classList.toggle("aktif", j === pilih);
        b.setAttribute("aria-selected", String(j === pilih));
    });
    elList.querySelectorAll(".item")[pilih]?.scrollIntoView({ block: "nearest" });
    detail();
}

elForm.addEventListener("submit", (e) => {
    e.preventDefault();
    clearTimeout(timer);
    cari(elQ.value);
});

// debounce 220 ms: tiap ketikan tidak membanjiri server
elQ.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => cari(elQ.value), 220);
});

elList.addEventListener("click", (e) => {
    const b = e.target.closest(".item");
    if (b) pilihIndex(+b.dataset.i);
});

elQ.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); pilihIndex(pilih + 1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); pilihIndex(pilih - 1); }
    else if (e.key === "Enter" && e.ctrlKey && hasil[pilih]?.repo) {
        e.preventDefault();                          // Ctrl+Enter buka repo hasil terpilih
        window.open(hasil[pilih].repo, "_blank", "noopener");
    }
});

// ?q=... bisa dibuka langsung / dibagikan
const awal = new URLSearchParams(location.search).get("q");
if (awal) { elQ.value = awal; cari(awal); }
