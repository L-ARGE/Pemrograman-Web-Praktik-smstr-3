let dipilih = null;
let cacheToken = [];
let cacheKamar = [];

const GAYA_TOKEN = { Aktif: "outline", Terpakai: "white", Kedaluwarsa: "acc" };

function statusToken(t) {
  if (t.digunakan) return "Terpakai";
  if (t.kedaluwarsa) return "Kedaluwarsa";
  return "Aktif";
}

async function render() {
  const [resKamar, resToken] = await Promise.all([
    apiFetch("/api/kamar?status=kosong"),
    apiFetch("/api/token"),
  ]);

  cacheKamar = resKamar.data || [];
  cacheToken = resToken.data || [];

  $("#kamar").innerHTML =
    cacheKamar
      .map(
        (k) =>
          `<option value="${k.id}">${esc(k.nomor_kamar)} · ${rupiah(k.harga)}</option>`,
      )
      .join("") || '<option value="">Tidak ada kamar kosong</option>';

  const m = cacheToken.find((t) => t.token === dipilih) || cacheToken[0];
  $("#mail").innerHTML = m
    ? `<div><span>Kamar</span><span>${esc(m.nomor_kamar)}</span></div>
       <div><span>Status</span><span>${statusToken(m)}</span></div><hr>
       <p>Gunakan token berikut untuk registrasi kamar ${esc(m.nomor_kamar)}:</p>
       <strong>${esc(m.token)}</strong>
       <p>Berlaku sampai ${tanggal(m.berlaku_sampai)}. Token hanya dapat dipakai satu kali.</p>`
    : "Belum ada token.";

  const hasEmailCol = document.querySelectorAll("thead th").length >= 7;
  const aksiMap = {
    Aktif: ["salin", "Salin Token", ""],
    Kedaluwarsa: ["baru", "Buat Baru", "acc"],
  };

  $("#rows").innerHTML =
    cacheToken
      .map((t) => {
        const st = statusToken(t);
        const aksi = aksiMap[st];
        return `<tr>
          <td><button class="btn" style="border:0;padding:0" data-aksi="detail" data-kode="${esc(t.token)}">${esc(t.token)}</button></td>
          ${hasEmailCol ? "<td>-</td>" : ""}
          <td>${esc(t.nomor_kamar)}</td>
          <td>${tanggal(t.dibuat_pada)}</td>
          <td>${tanggal(t.berlaku_sampai)}</td>
          <td><span class="btn ${GAYA_TOKEN[st]}">${st}</span></td>
          <td>${aksi ? `<button class="btn ${aksi[2]}" data-aksi="${aksi[0]}" data-kode="${esc(t.token)}">${aksi[1]}</button>` : "-"}</td>
        </tr>`;
      })
      .join("") ||
    `<tr><td colspan="${hasEmailCol ? 7 : 6}">Belum ada token di database.</td></tr>`;
}

document.addEventListener("click", async (e) => {
  const btn = e.target.closest("[data-aksi]");
  if (!btn) return;
  const { aksi, kode } = btn.dataset;
  const t = cacheToken.find((x) => x.token === kode);
  if (!t) return;

  dipilih = kode;
  const st = statusToken(t);

  if (aksi === "salin") {
    try {
      await navigator.clipboard.writeText(t.token);
      sukses(`Token ${t.token} disalin`);
    } catch {
      swalGelap({ title: t.token, text: "Salin kode token di atas." });
    }
    return;
  }

  if (aksi === "baru") {
    if (cacheKamar.some((k) => k.id === t.kamar_id)) {
      $("#kamar").value = String(t.kamar_id);
    }
    $("#kamar").focus();
    return;
  }

  if (aksi === "detail") {
    await swalGelap({
      title: t.token,
      text: `Kamar ${t.nomor_kamar} · ${st} · berlaku s/d ${tanggal(t.berlaku_sampai)}`,
    });
    render();
  }
});

$("#form").onsubmit = async (e) => {
  e.preventDefault();
  const kamar_id = Number($("#kamar").value);
  const durasi_jam = Number($("#masa").value) * 24;
  if (!kamar_id) return gagal("Pilih kamar kosong");

  const res = await apiFetch("/api/token", {
    method: "POST",
    body: JSON.stringify({ kamar_id, durasi_jam }),
  });
  if (!res.success) return gagal(res.message);

  dipilih = res.data.token;
  await render();
  sukses(`Token ${res.data.token} berhasil dibuat`);
};

render();
