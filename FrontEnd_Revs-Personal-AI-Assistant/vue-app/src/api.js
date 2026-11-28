// Alamat backend Yuna. Bisa di-override lewat .env: VITE_API_BASE=http://127.0.0.1:8000
export const API_BASE = (import.meta.env.VITE_API_BASE || "http://127.0.0.1:8000").replace(/\/$/, "");

export async function getSettings() {
  const res = await fetch(`${API_BASE}/settings`);
  if (!res.ok) throw new Error(`Gagal memuat pengaturan (${res.status})`);
  return res.json();
}

export async function saveSettings(patch) {
  const res = await fetch(`${API_BASE}/settings`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(", ") : data.detail;
    throw new Error(detail || `Gagal menyimpan (${res.status})`);
  }
  return data;
}
