/**
 * Pengingat dari backend ("ingatkan aku meeting jam 3"). Yuna Desktop menanyakan pengingat yang
 * sudah waktunya setiap beberapa detik; backend memberikan tiap pengingat hanya sekali.
 */
export const POLL_MS = 15_000;
const LATE_S = 120; // lebih dari ini: Yuna bilang bahwa pengingatnya terlambat (mis. PC tadi tidur)

/** Kalimat yang diucapkan Yuna untuk satu pengingat. */
export function reminderLine({ text = "", due_at: dueAt, late_seconds: late = 0 }, name = "Kak") {
  const what = text.trim();
  if (late > LATE_S) {
    const due = new Date(dueAt);
    const time = Number.isNaN(due.getTime())
      ? "tadi"
      : `tadi jam ${String(due.getHours()).padStart(2, "0")}.${String(due.getMinutes()).padStart(2, "0")}`;
    return what
      ? `${name}, maaf telat! ${time[0].toUpperCase()}${time.slice(1)} kamu minta diingatkan: ${what}.`
      : `${name}, maaf telat! Ada pengingat dari ${time}.`;
  }
  return what ? `${name}, waktunya ${what}!` : `${name}, ini pengingat yang kamu minta tadi!`;
}

async function claim(apiBase) {
  const res = await fetch(`${apiBase}/api/reminders/claim`, { method: "POST" });
  if (!res.ok) throw new Error(`Server error (${res.status})`);
  return (await res.json()).reminders ?? [];
}

/**
 * Mulai menanyakan pengingat ke backend di apiBase. onDue(reminder) dipanggil untuk setiap pengingat yang jatuh tempo.
 * Backend mati sebentar tidak apa-apa: dicoba lagi di putaran berikutnya.
 */
export function startReminders(apiBase, onDue, { interval = POLL_MS } = {}) {
  let timer = null;
  let stopped = false;
  async function tick() {
    try {
      for (const reminder of await claim(apiBase)) onDue(reminder);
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
