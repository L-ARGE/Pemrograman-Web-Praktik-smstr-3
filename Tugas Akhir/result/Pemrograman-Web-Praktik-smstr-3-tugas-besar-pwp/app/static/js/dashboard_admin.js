const LABEL_KELUHAN = {
  belum_diperbaiki: "Belum Diperbaiki",
  proses: "Proses",
  selesai: "Selesai",
};
const GAYA_KELUHAN = {
  proses: "outline",
  belum_diperbaiki: "acc",
  selesai: "white",
};

let cacheBayar = [];
let cacheKeluhan = [];

async function render() {
  const [resDash, resKamar, resBayar, resKeluhan] = await Promise.all([
    apiFetch("/api/admin/dashboard"),
    apiFetch("/api/kamar"),
    apiFetch("/api/admin/pembayaran"),
    apiFetch("/api/admin/keluhan"),
  ]);

  const dash = resDash.data || {};
  const semuaKamar = resKamar.data || [];
  cacheBayar = resBayar.data || [];
  cacheKeluhan = resKeluhan.data || [];

  const kosong = semuaKamar.filter((k) => k.status === "kosong");
  const tunggu = cacheBayar.filter((p) => p.status === "diproses");
  const belum = cacheKeluhan.filter(
    (k) => k.status === "belum_diperbaiki",
  ).length;
  const pengajuan = (dash.daftar_jatuh_tempo || []).filter(
    (p) => p.status_akun === "pengajuan_keluar",
  );

  $("#stats").innerHTML = [
    [
      "Kamar kosong",
      `${kosong.length} / ${semuaKamar.length}`,
      "Tampil di halaman publik",
    ],
    ["Menunggu verifikasi", tunggu.length, "Bukti bayar baru"],
    ["Keluhan belum ditangani", belum, "Perlu diproses"],
    ["Pengajuan keluar kos", pengajuan.length, "Menunggu penutupan akun"],
  ]
    .map(
      ([a, b, c], i) =>
        `<div class="stat"><small>${a}</small><b class="${i === 2 ? "hot" : ""}">${b}</b>${c}</div>`,
    )
    .join("");

  $("#bayar").innerHTML =
    tunggu
      .map(
        (p) => `<tr>
          <td>${esc(p.nama_penghuni)}</td>
          <td>${esc(p.nomor_kamar)}</td>
          <td>${bulan(p.periode_bulan)} · ${rupiah(p.jumlah)}</td>
          <td><button class="btn" data-aksi="bukti" data-id="${p.id}">Lihat Bukti</button></td>
          <td>
            <button class="btn white" data-aksi="setuju" data-id="${p.id}">Setujui</button>
            <button class="btn danger" data-aksi="tolak" data-id="${p.id}">Tolak</button>
          </td>
        </tr>`,
      )
      .join("") ||
    '<tr><td colspan="5">Tidak ada pembayaran yang perlu diverifikasi.</td></tr>';

  const f = $("#filter").value;
  const tampilKeluhan = cacheKeluhan.filter(
    (k) => !f || LABEL_KELUHAN[k.status] === f,
  );

  $("#keluhan").innerHTML =
    tampilKeluhan
      .map((k) => {
        const jmlFoto = [k.foto1, k.foto2, k.foto3].filter(Boolean).length;
        const next = {
          belum_diperbaiki: ["Proses", "proses", "acc"],
          proses: ["Selesai", "selesai", "white"],
        }[k.status];
        return `<tr>
          <td>${esc(k.nomor_kamar)}</td>
          <td>${esc(k.judul)}</td>
          <td>${jmlFoto} foto</td>
          <td><span class="btn ${GAYA_KELUHAN[k.status] || ""}">${LABEL_KELUHAN[k.status] || esc(k.status)}</span></td>
          <td>${
            next
              ? `<button class="btn ${next[2]}" data-aksi="maju" data-id="${k.id}" data-next="${next[1]}">${next[0]}</button>`
              : `<button class="btn" data-aksi="detail" data-id="${k.id}">Detail</button>`
          }</td>
        </tr>`;
      })
      .join("") || '<tr><td colspan="5">Tidak ada data keluhan.</td></tr>';

  $("#rooms").innerHTML =
    semuaKamar
      .map(
        (k) =>
          `<div class="room ${esc(k.status)}">${esc(k.nomor_kamar)}<small>${esc(k.status.toUpperCase())}</small></div>`,
      )
      .join("") || '<p class="empty">Belum ada data kamar.</p>';

  $("#kamar").innerHTML =
    '<option value="">Kamar (kosong)</option>' +
    kosong
      .map(
        (k) =>
          `<option value="${k.id}">${esc(k.nomor_kamar)} · ${rupiah(k.harga)}</option>`,
      )
      .join("");

  $("#keluar").innerHTML = pengajuan
    .map(
      (p) =>
        `<div class="exit">${esc(p.nama_lengkap)} (${esc(p.nomor_kamar)}) mengajukan keluar kos<button class="btn danger" data-aksi="hapus" data-id="${p.id}" data-nama="${esc(p.nama_lengkap)}">Setujui Keluar</button></div>`,
    )
    .join("");
}

document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-aksi]");
  if (!b) return;
  const { aksi, id, next, nama } = b.dataset;
  const tanya = async (title, text) =>
    (
      await swalGelap({
        title,
        text,
        showCancelButton: true,
        cancelButtonText: "Batal",
      })
    ).isConfirmed;

  if (aksi === "bukti") {
    const p = cacheBayar.find((x) => x.id === +id);
    if (!p) return;
    await swalGelap({
      title: `${p.nama_penghuni} · ${p.nomor_kamar}`,
      text: `${p.metode_pembayaran}, ${bulan(p.periode_bulan)}, ${rupiah(p.jumlah)}`,
      imageUrl: p.bukti_pembayaran
        ? `/static/uploads/pembayaran/${encodeURIComponent(p.bukti_pembayaran)}`
        : undefined,
      imageAlt: "Bukti Pembayaran",
    });
    return;
  }

  if (aksi === "setuju") {
    const p = cacheBayar.find((x) => x.id === +id);
    if (!p || !(await tanya("Setujui pembayaran?", p.nama_penghuni))) return;
    const res = await apiFetch(`/api/admin/pembayaran/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: "diterima" }),
    });
    if (!res.success) return gagal(res.message);
    sukses("Pembayaran diterima");
  }

  if (aksi === "tolak") {
    const r = await swalGelap({
      title: "Alasan penolakan",
      input: "text",
      showCancelButton: true,
      cancelButtonText: "Batal",
      inputValidator: (v) => !v.trim() && "Alasan wajib diisi",
    });
    if (!r.isConfirmed) return;
    const res = await apiFetch(`/api/admin/pembayaran/${id}`, {
      method: "PATCH",
      body: JSON.stringify({
        status: "ditolak",
        alasan_penolakan: r.value.trim(),
      }),
    });
    if (!res.success) return gagal(res.message);
    sukses("Pembayaran ditolak");
  }

  if (aksi === "maju") {
    const label = LABEL_KELUHAN[next] || next;
    if (!(await tanya(`Ubah ke ${label}?`, "Status tidak bisa dikembalikan.")))
      return;
    const res = await apiFetch(`/api/admin/keluhan/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: next }),
    });
    if (!res.success) return gagal(res.message);
    sukses(`Status diubah ke ${label}`);
  }

  if (aksi === "detail") {
    const k = cacheKeluhan.find((x) => x.id === +id);
    if (!k) return;
    await swalGelap({
      title: k.judul,
      text: `Kamar ${k.nomor_kamar}, ${tanggal(k.dibuat_pada)}, ${LABEL_KELUHAN[k.status]}. ${k.isi_keluhan || ""}`,
    });
    return;
  }

  if (aksi === "hapus") {
    if (
      !(await tanya(
        `Setujui keluar kos ${nama}?`,
        "Akun dinonaktifkan dan kamar kembali Kosong.",
      ))
    )
      return;
    const res = await apiFetch(`/api/admin/keluar-kos/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ aksi: "setujui" }),
    });
    if (!res.success) return gagal(res.message);
    sukses("Akun dinonaktifkan");
  }

  await render();
  await layout();
});

$("#filter").onchange = render;

$("#formToken").onsubmit = async (e) => {
  e.preventDefault();
  const kamar_id = Number($("#kamar").value);
  const durasi_jam = Number($("#masa").value) * 24;
  if (!kamar_id) return gagal("Pilih kamar kosong");

  const res = await apiFetch("/api/token", {
    method: "POST",
    body: JSON.stringify({ kamar_id, durasi_jam }),
  });
  if (!res.success) return gagal(res.message);

  e.target.reset();
  await render();
  sukses(`Token ${res.data.token} berhasil dibuat`);
};

render();
