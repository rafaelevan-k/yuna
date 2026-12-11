/**
 * Acara Google Calendar yang segera mulai: Yuna Desktop menanyakannya ke backend tiap menit,
 * dan backend memberikan tiap acara hanya sekali.
 */
export const POLL_MS = 60_000;

/** Kalimat yang diucapkan Yuna untuk satu acara. */
export function eventLine({ title = "", minutes_left: minutes = 0, location = "" }, name = "Kak") {
  const what = title.trim() || "acara di kalendermu";
  const when = minutes >= 60 && minutes % 60 === 0 ? `${minutes / 60} jam lagi` : `${Math.max(1, minutes)} menit lagi`;
  const where = location.trim() ? ` di ${location.trim()}` : "";
  return `${name}, ${when} ada ${what}${where}!`;
}

async function claim(apiBase) {
  const res = await fetch(`${apiBase}/api/calendar/notices`, { method: "POST" });
  if (!res.ok) throw new Error(`Server error (${res.status})`);
  return (await res.json()).events ?? [];
}

/** Mulai menanyakan acara ke backend. onEvent(event) dipanggil untuk tiap acara. Return fungsi stop. */
export function startCalendarNotices(apiBase, onEvent, { interval = POLL_MS } = {}) {
  let timer = null;
  let stopped = false;
  async function tick() {
    try {
      for (const event of await claim(apiBase)) onEvent(event);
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
