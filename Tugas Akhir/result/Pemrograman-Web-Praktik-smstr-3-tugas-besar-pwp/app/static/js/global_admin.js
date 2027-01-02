const rupiah = (n) => "Rp " + Number(n || 0).toLocaleString("id-ID");

const tanggal = (s) => {
  if (!s) return "-";
  const raw = String(s);
  const d = /^\d{4}-\d{2}-\d{2}$/.test(raw)
    ? new Date(...raw.split("-").map((v, i) => (i === 1 ? +v - 1 : +v)))
    : new Date(raw);
  return isNaN(d)
    ? "-"
    : d.toLocaleDateString("id-ID", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      });
};

const bulan = (s) => {
  if (!s) return "-";
  const [y, m] = String(s).slice(0, 7).split("-");
  const d = new Date(Number(y), Number(m) - 1, 1);
  return isNaN(d)
    ? "-"
    : d.toLocaleDateString("id-ID", { month: "short", year: "numeric" });
};

const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );

const $ = (s) => document.querySelector(s);

const swalGelap = (opsi) =>
  Swal.fire({
    background: "#151F2D",
    color: "#F5F5F5",
    confirmButtonColor: "#E9543F",
    ...opsi,
  });

const sukses = (pesan) => swalGelap({ icon: "success", title: pesan });
const gagal = (pesan) => swalGelap({ icon: "error", title: pesan });

async function apiFetch(url, options = {}) {
  const opts = { credentials: "same-origin", ...options };
  if (typeof opts.body === "string") {
    opts.headers = {
      "Content-Type": "application/json",
      ...(opts.headers || {}),
    };
  }
  try {
    const res = await fetch(url, opts);
    if (res.status === 401) {
      window.location.href = "/login";
      return { success: false, message: "Sesi login berakhir." };
    }
    const json = await res.json();
    return json;
  } catch (err) {
    console.error("API error:", url, err);
    return { success: false, message: "Gagal terhubung ke server." };
  }
}

function renderShell(badge = {}) {
  const aktif = document.body.dataset.page;
  const menu = [
    ["dashboard", "Dashboard", "/dashboard"],
    ["kelola-kamar", "Kelola Kamar", "/admin/kamar"],
    ["token-registrasi", "Token Registrasi", "/admin/token"],
    ["pembayaran", "Pembayaran", "/admin/pembayaran"],
    ["keluhan", "Keluhan", "/admin/keluhan"],
    ["penghuni", "Penghuni", "/admin/penghuni"],
  ];

  const header = $("header");
  const aside = $("aside");
  if (header) {
    header.innerHTML = `<button class="btn" id="menuBtn" aria-label="Menu">☰</button>
      <div class="logo"><svg viewBox="0 0 24 24"><path d="M12 2l9 5v10l-9 5-9-5V7z"/><path d="M8.5 16v-5L12 8l3.5 3v5z"/></svg>E-KOS</div>
      <span class="role">ADMIN</span><span class="owner">Pemilik Kos</span><button class="btn" id="logout">Logout</button>`;
  }
  if (aside) {
    aside.innerHTML = menu
      .map(
        ([key, label, url]) =>
          `<a href="${url}" class="${key === aktif ? "active" : ""}">${label}${badge[key] ? `<span class="badge">${badge[key]}</span>` : ""}</a>`,
      )
      .join("");
  }

  const menuBtn = $("#menuBtn");
  const logoutBtn = $("#logout");
  if (menuBtn && aside) menuBtn.onclick = () => aside.classList.toggle("open");
  if (logoutBtn) {
    logoutBtn.onclick = async () => {
      const r = await swalGelap({
        title: "Keluar dari admin?",
        showCancelButton: true,
        cancelButtonText: "Batal",
      });
      if (r.isConfirmed) window.location.href = "/logout";
    };
  }
}

async function layout() {
  renderShell();
  const json = await apiFetch("/api/admin/dashboard");
  if (!json.success || !json.data) return;
  renderShell({
    pembayaran: json.data.pembayaran_diproses || 0,
    keluhan: json.data.keluhan_aktif || 0,
    penghuni: (json.data.daftar_jatuh_tempo || []).filter(
      (p) => p.status_akun === "pengajuan_keluar",
    ).length,
  });
}

layout();
