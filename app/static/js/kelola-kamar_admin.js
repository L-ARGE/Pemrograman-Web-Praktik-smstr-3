let halaman = 1;
let editId = null;
let cacheKamar = [];
const PER = 12;

async function render() {
  const [resKamar, resPenghuni] = await Promise.all([
    apiFetch("/api/kamar"),
    apiFetch("/api/admin/penghuni"),
  ]);

  cacheKamar = resKamar.data || [];
  const penghuniByKamar = {};
  (resPenghuni.data || [])
    .filter((p) => p.status_akun !== "nonaktif")
    .forEach((p) => {
      penghuniByKamar[p.nomor_kamar] = p.nama_lengkap;
    });

  const kosong = cacheKamar.filter((k) => k.status === "kosong").length;
  const tarifUnik = new Set(cacheKamar.map((k) => k.harga)).size;
  $("#stats").innerHTML = [
    ["Total kamar", cacheKamar.length, "Satu lokasi kos"],
    ["Kosong", kosong, "Tampil di halaman publik"],
    ["Terisi", cacheKamar.length - kosong, "Dihuni satu akun aktif"],
    ["Variasi harga", tarifUnik, "Tarif sewa berbeda"],
  ]
    .map(
      ([a, b, c]) =>
        `<div class="stat"><small>${a}</small><b>${b}</b>${c}</div>`,
    )
    .join("");

  const total = Math.ceil(cacheKamar.length / PER) || 1;
  halaman = Math.min(halaman, total);
  const tampil = cacheKamar.slice((halaman - 1) * PER, halaman * PER);

  $("#rows").innerHTML =
    tampil
      .map(
        (k) => `<tr>
          <td>${esc(k.nomor_kamar)}</td>
          <td>${esc(k.fasilitas || "-")}</td>
          <td>${rupiah(k.harga)}</td>
          <td><span class="btn ${k.status === "kosong" ? "white" : "outline"}">${k.status === "kosong" ? "Kosong" : "Terisi"}</span></td>
          <td>${esc(penghuniByKamar[k.nomor_kamar] || "-")}</td>
          <td>
            <button class="btn" data-ubah="${k.id}">Ubah Status</button>
            <button class="btn acc" data-edit="${k.id}">Edit</button>
          </td>
        </tr>`,
      )
      .join("") || '<tr><td colspan="6">Belum ada data kamar.</td></tr>';

  $("#info").textContent =
    `Menampilkan ${tampil.length} dari ${cacheKamar.length} kamar`;
  $("#pages").innerHTML = Array.from(
    { length: total },
    (_, i) =>
      `<button class="${i + 1 === halaman ? "on" : ""}" data-hal="${i + 1}">${i + 1}</button>`,
  ).join("");
}

function batal() {
  editId = null;
  $("#form").reset();
  $("#kode").readOnly = false;
  $("#hapus").hidden = true;
}

document.addEventListener("click", async (e) => {
  const { ubah, edit, hal } = e.target.dataset;
  if (hal) {
    halaman = +hal;
    render();
    return;
  }

  if (ubah) {
    const k = cacheKamar.find((x) => x.id === +ubah);
    if (!k) return;
    const statusBaru = k.status === "kosong" ? "terisi" : "kosong";
    const res = await apiFetch(`/api/kamar/${k.id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: statusBaru }),
    });
    if (!res.success) return gagal(res.message);
    batal();
    await render();
    await layout();
    sukses("Status kamar diperbarui");
    return;
  }

  if (edit) {
    const k = cacheKamar.find((x) => x.id === +edit);
    if (!k) return;
    editId = k.id;
    $("#kode").value = k.nomor_kamar;
    $("#harga").value = k.harga;
    const fasEl = $("#fasilitas");
    if (fasEl) fasEl.value = k.fasilitas || "";
    const statusEl = $("#status");
    const opt = Array.from(statusEl.options).find(
      (o) => o.value.toLowerCase() === k.status,
    );
    if (opt) statusEl.value = opt.value;
    $("#kode").readOnly = true;
    $("#hapus").hidden = false;
    $("#form").scrollIntoView({ behavior: "smooth" });
  }
});

$("#batal").onclick = batal;

$("#hapus").onclick = async () => {
  if (!editId) return;
  const k = cacheKamar.find((x) => x.id === editId);
  const r = await swalGelap({
    title: `Hapus kamar ${k?.nomor_kamar || ""}?`,
    showCancelButton: true,
    cancelButtonText: "Batal",
  });
  if (!r.isConfirmed) return;

  const res = await apiFetch(`/api/kamar/${editId}`, { method: "DELETE" });
  if (!res.success) return gagal(res.message);
  batal();
  await render();
  await layout();
  sukses(res.message || "Kamar dihapus");
};

const tipeEl = $("#tipe");
if (tipeEl) {
  tipeEl.onchange = (e) => {
    $("#harga").value = { Hemat: 700000, Standar: 1000000, Nyaman: 1400000 }[
      e.target.value
    ];
  };
}

$("#form").onsubmit = async (e) => {
  e.preventDefault();
  const nomor_kamar = $("#kode").value.trim().toUpperCase();
  const harga = parseInt($("#harga").value, 10);
  const status = $("#status").value.trim().toLowerCase();
  const fasEl = $("#fasilitas");
  const fasilitas = fasEl
    ? fasEl.value.trim() || null
    : tipeEl
      ? `Tipe ${tipeEl.value}`
      : null;

  if (!nomor_kamar) return gagal("Kode kamar wajib diisi");
  if (!Number.isInteger(harga) || harga <= 0)
    return gagal("Harga wajib berupa angka positif");

  const payload = { nomor_kamar, harga, status, fasilitas };
  const res = editId
    ? await apiFetch(`/api/kamar/${editId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      })
    : await apiFetch("/api/kamar", {
        method: "POST",
        body: JSON.stringify(payload),
      });

  if (!res.success) return gagal(res.message);
  batal();
  await render();
  await layout();
  sukses(res.message || "Kamar disimpan");
};

render();
