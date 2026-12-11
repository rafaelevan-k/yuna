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

// ------------------------------------------------------------------ email penting yang baru masuk
export const INBOX_POLL_MS = 150_000; // backend sendiri mengecek Gmail paling sering tiap 2 menit

/** Kalimat Yuna untuk email penting yang baru masuk (satu atau beberapa sekaligus). */
export function inboxLine(emails, name = "Kak") {
  const who = (m) => (m.from_name || m.from || "seseorang").trim();
  if (emails.length === 1) {
    const [m] = emails;
    return `${name}, ada email penting dari ${who(m)}: ${m.subject}. Mau aku ringkas? Bilang "ringkas emailnya".`;
  }
  const senders = [...new Set(emails.map(who))];
  const list =
    senders.length > 3
      ? `${senders.slice(0, 3).join(", ")}, dan lainnya`
      : senders.length > 1
        ? `${senders.slice(0, -1).join(", ")} dan ${senders.at(-1)}`
        : senders[0];
  return `${name}, ada ${emails.length} email penting baru, dari ${list}. Bilang "ringkas nomor 1" kalau mau aku ringkas.`;
}

/**
 * Mulai menanyakan email penting baru. onEmails(list) dipanggil sekali per kelompok email baru.
 * sessionId: sesi chat Yuna Desktop, supaya "ringkas emailnya" merujuk email yang dikabarkan.
 */
export function startInboxNotices(apiBase, sessionId, onEmails, { interval = INBOX_POLL_MS } = {}) {
  let timer = null;
  let stopped = false;
  async function tick() {
    try {
      const res = await fetch(`${apiBase}/api/mail/inbox/notices?session_id=${encodeURIComponent(sessionId())}`, {
        method: "POST",
      });
      if (res.ok) {
        const { emails = [] } = await res.json();
        if (emails.length) onEmails(emails);
      }
    } catch {
      // backend belum siap / offline
    }
    if (!stopped) timer = setTimeout(tick, interval);
  }
  tick();
  return () => {
    stopped = true;
    clearTimeout(timer);
  };
}
