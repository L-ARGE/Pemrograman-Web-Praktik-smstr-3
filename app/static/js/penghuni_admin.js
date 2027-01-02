let aktifId = null;
let cachePenghuni = [];
let cacheBayar = [];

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

const pembayaranTerakhir = (penggunaId) =>
  cacheBayar.find((p) => p.pengguna_id === penggunaId) || null;

async function render() {
  const [resPenghuni, resBayar] = await Promise.all([
    apiFetch("/api/admin/penghuni"),
    apiFetch("/api/admin/pembayaran"),
  ]);

  cachePenghuni = resPenghuni.data || [];
  cacheBayar = resBayar.data || [];

  const pengajuan = cachePenghuni.filter(
    (p) => p.status_akun === "pengajuan_keluar",
  );
  if (!pengajuan.some((p) => p.id === aktifId)) {
    aktifId = pengajuan[0]?.id || null;
  }

  $("#banner").innerHTML = pengajuan.length
    ? `<b>${pengajuan.length} pengajuan keluar kos</b>` +
      pengajuan
        .map(
          (p) =>
            `<span>${esc(p.nama_lengkap)} (${esc(p.nomor_kamar)}) mengajukan keluar kos.</span>`,
        )
        .join("<br>")
    : "";

  $("#rows").innerHTML =
    cachePenghuni
      .map((h) => {
        const p = pembayaranTerakhir(h.id);
        const infoSisa =
          h.sisa_hari < 0
            ? `Terlambat ${Math.abs(h.sisa_hari)} hari`
            : `${h.sisa_hari} hari lagi`;
        return `<tr>
          <td>${esc(h.nama_lengkap)}</td>
          <td>${esc(h.nomor_kamar)}</td>
          <td>${tanggal(h.tanggal_mulai_huni)}</td>
          <td>${tanggal(h.tanggal_jatuh_tempo)}<br><small>${h.status_akun === "nonaktif" ? "Nonaktif" : infoSisa}</small></td>
          <td>${p ? `<span class="btn ${GAYA_BAYAR[p.status] || ""}">${LABEL_BAYAR[p.status] || esc(p.status)}</span>` : "-"}</td>
          <td><button class="btn" data-detail="${h.id}">Detail</button></td>
        </tr>`;
      })
      .join("") || '<tr><td colspan="6">Belum ada data penghuni.</td></tr>';

  const p = pengajuan.find((x) => x.id === aktifId);
  if (!p) {
    $("#keluar").innerHTML =
      '<div class="head"><h2>Pengajuan Keluar Kos</h2></div><p class="empty">Tidak ada pengajuan keluar kos.</p>';
    $("#tl").innerHTML = "";
    return;
  }

  const payTerakhir = pembayaranTerakhir(p.id);
  const tidakMenunggak =
    p.sisa_hari >= 0 && (!payTerakhir || payTerakhir.status === "diterima");

  $("#keluar").innerHTML =
    `<div class="head"><h2>Pengajuan Keluar Kos: ${esc(p.nama_lengkap)}</h2></div>
    <div class="info">
      <div><span>Kamar</span><span>${esc(p.nomor_kamar)}</span></div>
      <div><span>No. HP</span><span>${esc(p.no_hp)}</span></div>
      <div><span>Jatuh tempo</span><span>${tanggal(p.tanggal_jatuh_tempo)}</span></div>
      <div><span>Alasan</span><span>${esc(p.alasan_keluar || "-")}</span></div>
    </div>
    <ul class="check">
      <li class="${tidakMenunggak ? "" : "no"}">Tidak ada tunggakan atau pembayaran menunggu verifikasi.</li>
      <li>Kamar akan langsung berstatus Kosong setelah akun dinonaktifkan.</li>
    </ul>
    <div class="aksi2">
      <button class="btn acc" id="hapus">Nonaktifkan Akun</button>
      <button class="btn" id="tolak">Tolak Pengajuan</button>
    </div>`;

  $("#tl").innerHTML =
    `<li class="a"><b>Akun ${esc(p.nama_lengkap)} dinonaktifkan</b><span>Tidak dapat login kembali</span></li>
    <li class="b"><b>Status kamar ${esc(p.nomor_kamar)} menjadi kosong</b><span>Otomatis oleh sistem</span></li>
    <li><b>Tampil di halaman publik</b><span>Calon penghuni dapat melihat ketersediaan kamar</span></li>`;

  $("#hapus").onclick = () => prosesKeluar(p, "setujui");
  $("#tolak").onclick = () => prosesKeluar(p, "tolak");
}

async function prosesKeluar(p, aksi) {
  let pesan_inbox = "";
  if (aksi === "setujui") {
    const r = await swalGelap({
      title: `Nonaktifkan akun ${p.nama_lengkap}?`,
      text: `Kamar ${p.nomor_kamar} menjadi Kosong. Riwayat pembayaran tetap disimpan.`,
      showCancelButton: true,
      cancelButtonText: "Batal",
    });
    if (!r.isConfirmed) return;
  } else {
    const r = await swalGelap({
      title: `Tolak pengajuan ${p.nama_lengkap}?`,
      input: "text",
      inputPlaceholder: "Pesan untuk Inbox penghuni (opsional)",
      showCancelButton: true,
      cancelButtonText: "Batal",
    });
    if (!r.isConfirmed) return;
    pesan_inbox = (r.value || "").trim();
  }

  const res = await apiFetch(`/api/admin/keluar-kos/${p.id}`, {
    method: "PATCH",
    body: JSON.stringify({ aksi, pesan_inbox }),
  });
  if (!res.success) return gagal(res.message);
  await render();
  await layout();
  sukses(aksi === "setujui" ? "Akun dinonaktifkan" : "Pengajuan ditolak");
}

document.addEventListener("click", (e) => {
  const id = e.target.dataset.detail;
  if (!id) return;
  const h = cachePenghuni.find((x) => x.id === +id);
  if (!h) return;
  if (h.status_akun === "pengajuan_keluar") {
    aktifId = h.id;
    render();
  }
  const pay = pembayaranTerakhir(h.id);
  swalGelap({
    title: h.nama_lengkap,
    html: `Kamar ${esc(h.nomor_kamar)}<br>No. HP: ${esc(h.no_hp)}<br>Mulai huni: ${tanggal(h.tanggal_mulai_huni)}<br>Jatuh tempo: ${tanggal(h.tanggal_jatuh_tempo)}<br>Pembayaran terakhir: ${pay ? LABEL_BAYAR[pay.status] : "-"}<br>Status akun: ${esc(h.status_akun)}`,
  });
});

render();
