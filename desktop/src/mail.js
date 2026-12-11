/**
 * Kabar email terjadwal: setelah backend mengirim (atau gagal mengirim) email yang sudah disetujui,
 * Yuna Desktop mengabarkannya. Backend memberikan tiap kabar hanya sekali.
 */
export const POLL_MS = 20_000;

/** Kalimat yang diucapkan Yuna untuk satu email. */
export function mailLine({ status, to = [], subject = "" }, name = "Kak") {
  const who = to.length > 1 ? `${to[0]} dan ${to.length - 1} lainnya` : to[0] || "tujuannya";
  const what = subject ? ` "${subject}"` : "";
  if (status === "sent") return `${name}, email${what} ke ${who} sudah aku kirim ya!`;
  if (status === "missed")
    return `${name}, email${what} ke ${who} tidak jadi aku kirim karena tadi aku tidak menyala saat waktunya. Cek di Pengaturan → Email ya.`;
  return `${name}, maaf, email${what} ke ${who} gagal aku kirim. Cek alasannya di Pengaturan → Email ya.`;
}

async function claim(apiBase) {
  const res = await fetch(`${apiBase}/api/mail/notices`, { method: "POST" });
  if (!res.ok) throw new Error(`Server error (${res.status})`);
  return (await res.json()).emails ?? [];
}

/** Mulai menanyakan kabar email ke backend. onNotice(email) dipanggil untuk tiap email. Return fungsi stop. */
export function startMailNotices(apiBase, onNotice, { interval = POLL_MS } = {}) {
  let timer = null;
  let stopped = false;
  async function tick() {
    try {
      for (const email of await claim(apiBase)) onNotice(email);
    } catch {
      // backend belum siap / sedang dimulai ulang
    }
    if (!stopped) timer = setTimeout(tick, interval);
  }
  tick();
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
