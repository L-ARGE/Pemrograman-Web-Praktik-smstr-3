let filter = "Semua";
let pilih = null;
let simpanan = null;
let cacheBayar = [];
let cachePenghuni = [];
let hargaByKamar = {};

const LABEL_BAYAR = {
  diproses: "Diproses",
  diterima: "Diterima",
  ditolak: "Ditolak",
};
const GAYA_BAYAR = {
  diproses: "outline",
  diterima: "white",
  ditolak: "acc",
};

const nomor = (id) => "#" + String(id).padStart(3, "0");

const strukHTML = (no, nama, kamar, bln, jml, jt = "") =>
  `<h4>STRUK PEMBAYARAN E-KOS</h4>
  <div><span>No. struk</span><span>${no}</span></div>
  <div><span>Penghuni</span><span>${esc(nama)} (${esc(kamar)})</span></div>
  <div><span>Periode</span><span>${bln}</span></div>
  <div><span>Jumlah</span><span>${rupiah(jml)}</span></div>
  <div><span>Metode</span><span>Tunai</span></div>` +
  (jt
    ? `<div><span>Jatuh tempo baru</span><span>${tanggal(jt)}</span></div>`
    : "");

async function render() {
  const [resBayar, resPenghuni, resKamar] = await Promise.all([
    apiFetch("/api/admin/pembayaran"),
    apiFetch("/api/admin/penghuni"),
    apiFetch("/api/kamar"),
  ]);

  cacheBayar = resBayar.data || [];
  cachePenghuni = (resPenghuni.data || []).filter(
    (p) => p.status_akun !== "nonaktif",
  );
  hargaByKamar = {};
  (resKamar.data || []).forEach((k) => {
    hargaByKamar[k.nomor_kamar] = k.harga;
  });

  if (!pilih || !cacheBayar.some((p) => p.id === pilih)) {
    pilih =
      (cacheBayar.find((p) => p.status === "diproses") || cacheBayar[0])?.id ||
      null;
  }

  const n = cacheBayar.filter((p) => p.status === "diproses").length;
  $("#filters").innerHTML = ["Semua", "Diproses", "Diterima", "Ditolak"]
    .map(
      (f) =>
        `<button class="btn ${f === filter ? "on" : ""}" data-f="${f}">${f}${f === "Diproses" ? ` (${n})` : ""}</button>`,
    )
    .join("");

  const tampil = cacheBayar.filter(
    (p) => filter === "Semua" || LABEL_BAYAR[p.status] === filter,
  );

  $("#rows").innerHTML =
    tampil
      .map(
        (p) =>
          `<tr data-id="${p.id}" class="${p.id === pilih ? "sel" : ""}">
            <td>${esc(p.nama_penghuni)}</td>
            <td>${esc(p.nomor_kamar)}</td>
            <td>${bulan(p.periode_bulan)}</td>
            <td>${rupiah(p.jumlah)}</td>
            <td>${esc(p.metode_pembayaran)}</td>
            <td><span class="btn ${GAYA_BAYAR[p.status] || ""}">${LABEL_BAYAR[p.status] || esc(p.status)}</span></td>
          </tr>`,
      )
      .join("") || '<tr><td colspan="6">Tidak ada data pembayaran.</td></tr>';

  const p = cacheBayar.find((x) => x.id === pilih);
  if (p) {
    const buka = p.status === "diproses";
    const imgHTML = p.bukti_pembayaran
      ? `<img src="/static/uploads/pembayaran/${encodeURIComponent(p.bukti_pembayaran)}" alt="Bukti pembayaran" style="max-width:100%;max-height:220px;border-radius:6px;margin-bottom:8px" onerror="this.style.display='none'">`
      : "<p>Tidak ada file bukti.</p>";

    $("#verif").innerHTML =
      `<div class="head"><h2>Verifikasi: ${esc(p.nama_penghuni)} · ${esc(p.nomor_kamar)}</h2></div>
      <div class="bukti">
        <h3>${p.metode_pembayaran === "tunai" ? "PEMBAYARAN TUNAI" : "BUKTI PEMBAYARAN"}</h3>
        ${imgHTML}
        <div><span>Tanggal bayar</span><span>${tanggal(p.tanggal_pembayaran)}</span></div>
        <div><span>Nominal</span><span>${rupiah(p.jumlah)}</span></div>
        <div><span>Status</span><span>${LABEL_BAYAR[p.status] || esc(p.status)}</span></div>
      </div>
      <div class="info">
        <div><span>Tagihan</span><span>Sewa ${bulan(p.periode_bulan)}, ${rupiah(p.jumlah)}</span></div>
        <div><span>Diverifikasi</span><span>${tanggal(p.diverifikasi_pada)}</span></div>
      </div>
      <label class="label">Alasan penolakan (wajib jika ditolak)
        <input class="field" id="alasan" placeholder="Isi alasan di sini" value="${esc(p.alasan_penolakan || "")}" ${buka ? "" : "readonly"}>
      </label>
      <div class="aksi2">
        <button class="btn white" id="setuju" ${buka ? "" : "disabled"}>Setujui</button>
        <button class="btn acc" id="tolak" ${buka ? "" : "disabled"}>Tolak</button>
      </div>`;
    $("#setuju").onclick = () => putuskan("diterima");
    $("#tolak").onclick = () => putuskan("ditolak");
  } else {
    $("#verif").innerHTML =
      '<div class="head"><h2>Verifikasi Pembayaran</h2></div><p class="empty">Pilih transaksi pada tabel.</p>';
  }

  const prevSelected = $("#penghuni").value;
  $("#penghuni").innerHTML =
    cachePenghuni
      .map(
        (x) =>
          `<option value="${x.id}">${esc(x.nama_lengkap)} · ${esc(x.nomor_kamar)}</option>`,
      )
      .join("") || '<option value="">Tidak ada penghuni aktif</option>';
  if (
    prevSelected &&
    cachePenghuni.some((x) => String(x.id) === prevSelected)
  ) {
    $("#penghuni").value = prevSelected;
  }

  isiJumlah();
  previewForm();
}

function isiJumlah() {
  const jmlEl = $("#jumlah");
  if (!jmlEl) return;
  const h = cachePenghuni.find((x) => String(x.id) === $("#penghuni").value);
  jmlEl.value = h ? hargaByKamar[h.nomor_kamar] || "" : "";
}

function previewForm() {
  if (simpanan) {
    $("#struk").innerHTML = simpanan;
    return;
  }
  const h = cachePenghuni.find((x) => String(x.id) === $("#penghuni").value);
  const jmlEl = $("#jumlah");
  const jml = jmlEl
    ? Number(jmlEl.value)
    : h
      ? hargaByKamar[h.nomor_kamar] || 0
      : 0;
  $("#struk").innerHTML = strukHTML(
    "BARU",
    h?.nama_lengkap || "-",
    h?.nomor_kamar || "-",
    $("#bulan").value ? bulan($("#bulan").value) : "-",
    jml,
  );
}

async function putuskan(status) {
  const alasan = $("#alasan").value.trim();
  if (status === "ditolak" && !alasan) {
    return gagal("Alasan penolakan wajib diisi");
  }
  const r = await swalGelap({
    title: status === "diterima" ? "Setujui pembayaran?" : "Tolak pembayaran?",
    showCancelButton: true,
    cancelButtonText: "Batal",
  });
  if (!r.isConfirmed) return;

  const res = await apiFetch(`/api/admin/pembayaran/${pilih}`, {
    method: "PATCH",
    body: JSON.stringify(
      status === "ditolak" ? { status, alasan_penolakan: alasan } : { status },
    ),
  });
  if (!res.success) return gagal(res.message);
  await render();
  await layout();
  sukses(status === "diterima" ? "Pembayaran diterima" : "Pembayaran ditolak");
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

$("#penghuni").onchange = () => {
  simpanan = null;
  isiJumlah();
  previewForm();
};
$("#bulan").oninput = () => {
  simpanan = null;
  previewForm();
};
if ($("#jumlah")) {
  $("#jumlah").oninput = () => {
    simpanan = null;
    previewForm();
  };
}
$("#cetak").onclick = () => window.print();

$("#form").onsubmit = async (e) => {
  e.preventDefault();
  const pengguna_id = $("#penghuni").value;
  const periode_bulan = $("#bulan").value;
  if (!pengguna_id || !periode_bulan) {
    return gagal("Penghuni dan bulan wajib dipilih");
  }

  let file = $("#bukti")?.files?.[0] || null;
  if (!file) {
    const r = await swalGelap({
      title: "Unggah foto bukti tunai",
      text: "Server mewajibkan file foto bukti pembayaran tunai.",
      input: "file",
      inputAttributes: { accept: "image/*" },
      showCancelButton: true,
      cancelButtonText: "Batal",
    });
    if (!r.isConfirmed || !r.value) return;
    file = r.value;
  }

  const fd = new FormData();
  fd.append("pengguna_id", pengguna_id);
  fd.append("periode_bulan", periode_bulan);
  fd.append("bukti_pembayaran", file);

  const res = await apiFetch("/api/admin/pembayaran/tunai", {
    method: "POST",
    body: fd,
  });
  if (!res.success) return gagal(res.message);

  const h = cachePenghuni.find((x) => String(x.id) === String(pengguna_id));
  pilih = res.data.id;
  simpanan = strukHTML(
    nomor(res.data.id),
    h?.nama_lengkap || "-",
    h?.nomor_kamar || "-",
    bulan(res.data.periode_bulan),
    res.data.jumlah,
    res.data.tanggal_jatuh_tempo_baru,
  );
  await render();
  await layout();
  sukses("Pembayaran tunai tersimpan");
};

render();
