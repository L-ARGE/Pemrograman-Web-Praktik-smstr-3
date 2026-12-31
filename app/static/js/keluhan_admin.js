let filter = "Semua";
let pilih = null;
let cacheKeluhan = [];

const URUT = ["belum_diperbaiki", "proses", "selesai"];
const LABEL_KELUHAN = {
  belum_diperbaiki: "Belum Diperbaiki",
  proses: "Proses",
  selesai: "Selesai",
};
const GAYA_KELUHAN = {
  belum_diperbaiki: "acc",
  proses: "outline",
  selesai: "white",
};

async function render() {
  const res = await apiFetch("/api/admin/keluhan");
  cacheKeluhan = res.data || [];
  if (!cacheKeluhan.some((k) => k.id === pilih))
    pilih = cacheKeluhan[0]?.id || null;

  const hitung = (s) => cacheKeluhan.filter((k) => k.status === s).length;
  $("#stats").innerHTML = [
    ["Belum diperbaiki", hitung("belum_diperbaiki"), "Perlu diproses"],
    ["Proses", hitung("proses"), "Sedang ditangani"],
    ["Selesai", hitung("selesai"), "Telah dituntaskan"],
    ["Total", cacheKeluhan.length, "Semua keluhan"],
  ]
    .map(
      ([a, b, c]) =>
        `<div class="stat"><small>${a}</small><b>${b}</b>${c}</div>`,
    )
    .join("");

  $("#filters").innerHTML = ["Semua", ...URUT.map((u) => LABEL_KELUHAN[u])]
    .map(
      (f) =>
        `<button class="btn ${f === filter ? "on" : ""}" data-f="${f}">${f}</button>`,
    )
    .join("");

  const tampil = cacheKeluhan.filter(
    (k) => filter === "Semua" || LABEL_KELUHAN[k.status] === filter,
  );

  $("#rows").innerHTML =
    tampil
      .map((k) => {
        const jmlFoto = [k.foto1, k.foto2, k.foto3].filter(Boolean).length;
        return `<tr data-id="${k.id}" class="${k.id === pilih ? "sel" : ""}">
          <td>${esc(k.nomor_kamar)}</td>
          <td>${esc(k.judul)}</td>
          <td>${tanggal(k.dibuat_pada)}</td>
          <td>${jmlFoto}</td>
          <td><span class="btn ${GAYA_KELUHAN[k.status] || ""}">${LABEL_KELUHAN[k.status] || esc(k.status)}</span></td>
        </tr>`;
      })
      .join("") || '<tr><td colspan="5">Tidak ada data keluhan.</td></tr>';

  const k = cacheKeluhan.find((x) => x.id === pilih);
  if (!k) {
    $("#detail").innerHTML =
      '<div class="head"><h2>Detail Keluhan</h2></div><p class="empty">Pilih keluhan pada tabel.</p>';
    return;
  }

  const fotos = [k.foto1, k.foto2, k.foto3].filter(Boolean);
  const maju = URUT.slice(URUT.indexOf(k.status));
  const sudahSelesai = k.status === "selesai";

  $("#detail").innerHTML =
    `<div class="head"><h2>Detail: ${esc(k.judul)} · ${esc(k.nomor_kamar)}</h2></div>
    <div class="split">
      <div class="info">
        <div><span>Pelapor</span><span>${esc(k.nama_penghuni)} (${esc(k.nomor_kamar)})</span></div>
        <div><span>Kategori</span><span>${esc(k.kategori || "-")}</span></div>
        <div><span>Deskripsi</span><span>${esc(k.isi_keluhan)}</span></div>
        <div><span>Dibuat</span><span>${tanggal(k.dibuat_pada)}</span></div>
        ${k.selesai_pada ? `<div><span>Selesai</span><span>${new Date(k.selesai_pada).toLocaleString("id-ID")}</span></div>` : ""}
        <div class="fotos">${
          fotos.length
            ? fotos
                .map(
                  (f, i) =>
                    `<div class="foto"><img src="/static/uploads/keluhan/${encodeURIComponent(f)}" alt="Foto ${i + 1}" style="width:100%;height:100%;object-fit:cover;border-radius:4px" onerror="this.parentElement.textContent='FOTO ${i + 1}'"></div>`,
                )
                .join("")
            : '<span class="small">Tidak ada foto terlampir.</span>'
        }</div>
      </div>
      <div>
        <label class="label">Ubah status (hanya maju)
          <select class="field" id="status" ${sudahSelesai ? "disabled" : ""}>
            ${maju.map((s) => `<option value="${s}">${LABEL_KELUHAN[s]}</option>`).join("")}
          </select>
        </label>
        <label class="label">Catatan untuk penghuni
          <textarea class="field" id="catatan" maxlength="200" placeholder="Keran sudah diganti. Mohon dicek kembali." ${sudahSelesai ? "readonly" : ""}>${esc(k.catatan_admin || "")}</textarea>
        </label>
        <button class="btn acc big" id="simpan" ${sudahSelesai ? "disabled" : ""}>Simpan Perubahan</button>
        <p class="small">Saat status menjadi Selesai, sistem mencatat waktu selesai otomatis.</p>
      </div>
    </div>`;

  if (!sudahSelesai) {
    $("#simpan").onclick = async () => {
      const status = $("#status").value;
      const catatan_admin = $("#catatan").value.trim();
      if (status === "selesai") {
        const r = await swalGelap({
          title: "Tandai selesai?",
          text: "Status tidak bisa dikembalikan.",
          showCancelButton: true,
          cancelButtonText: "Batal",
        });
        if (!r.isConfirmed) return;
      }

      const res = await apiFetch(`/api/admin/keluhan/${k.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, catatan_admin }),
      });
      if (!res.success) return gagal(res.message);
      await render();
      await layout();
      sukses("Perubahan disimpan");
    };
  }
}

document.addEventListener("click", (e) => {
  if (e.target.dataset.f) {
    filter = e.target.dataset.f;
    render();
    return;
  }
  const tr = e.target.closest("tr[data-id]");
  if (tr) {
    pilih = +tr.dataset.id;
    render();
  }
});

render();
