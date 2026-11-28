import { computed, ref, watch } from "vue";
import { deleteSession, listSessions, renameSession } from "@/api/client";

const DAY = 24 * 60 * 60 * 1000;

/** Kelompok waktu untuk sidebar: Hari ini, Kemarin, 7 hari terakhir, Lebih lama. */
export function groupByRecency(sessions, now = new Date()) {
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const buckets = [
    { label: "Hari ini", from: startOfToday },
    { label: "Kemarin", from: startOfToday - DAY },
    { label: "7 hari terakhir", from: startOfToday - 7 * DAY },
    { label: "Lebih lama", from: -Infinity },
  ].map((b) => ({ ...b, items: [] }));

  for (const s of sessions) {
    const t = new Date(s.updated_at).getTime();
    buckets.find((b) => t >= b.from).items.push(s);
  }
  return buckets.filter((b) => b.items.length).map(({ label, items }) => ({ label, items }));
}

export function useSessions(mode) {
  const sessions = ref([]);
  const loaded = ref(false);
  let timers = [];

  async function refresh() {
    try {
      const requested = mode.value;
      const { sessions: list } = await listSessions(requested);
      if (mode.value === requested) sessions.value = list;
    } catch {
      // backend belum jalan: daftar tetap seperti sebelumnya
    } finally {
      loaded.value = true;
    }
  }

  /**
   * Setelah Yuna menjawab: judul smart dibuat di background, jadi daftar
   * dimuat ulang beberapa kali sampai judulnya tidak lagi sementara.
   */
  function refreshAfterReply(sessionId) {
    timers.forEach(clearTimeout);
    refresh();
    timers = [2500, 6000, 12000].map((ms) =>
      setTimeout(() => {
        const s = sessions.value.find((x) => x.id === sessionId);
        if (!s || s.title_source === "auto") refresh();
      }, ms),
    );
  }

  async function rename(id, title) {
    const updated = await renameSession(id, title);
    sessions.value = sessions.value.map((s) => (s.id === id ? { ...s, ...updated } : s));
  }

  async function remove(id) {
    await deleteSession(id);
    sessions.value = sessions.value.filter((s) => s.id !== id);
  }

  watch(mode, () => {
    sessions.value = [];
    refresh();
  });

  const groups = computed(() => groupByRecency(sessions.value));

  return { sessions, groups, loaded, refresh, refreshAfterReply, rename, remove };
}
