import { computed, onScopeDispose, ref, watch } from "vue";
import { getSessionProject, listProjects, reindexProject, setSessionProject } from "@/api/client";

/**
 * Project (folder kode) untuk sesi coding yang sedang aktif, seperti Claude desktop:
 * - setiap sesi punya project sendiri;
 * - sesi baru otomatis memakai project terakhir (bisa diganti sebelum pesan pertama);
 * - setelah ada percakapan, project sesi itu dikunci.
 */
export function useProject(sessionId, mode, messages) {
  const project = ref(null); // { root, name, state, files, chunks, error }
  const recent = ref([]);
  const loading = ref(false);
  const locked = computed(() => messages.value.some((m) => m.role === "user"));
  let timer = null;

  function stopPolling() {
    clearInterval(timer);
    timer = null;
  }

  /** Selama index dibuat di background, cek statusnya berkala. */
  function followIndexing() {
    stopPolling();
    if (project.value?.state !== "indexing") return;
    const id = sessionId.value;
    timer = setInterval(async () => {
      const p = await getSessionProject(id).catch(() => null);
      if (sessionId.value !== id) return stopPolling();
      if (p) project.value = p;
      if (p?.state !== "indexing") stopPolling();
    }, 1200);
  }

  async function refreshRecent() {
    recent.value = await listProjects().catch(() => []);
    return recent.value;
  }

  async function load() {
    stopPolling();
    project.value = null;
    if (mode.value !== "coding") return;
    const id = sessionId.value;
    loading.value = true;
    try {
      let p = await getSessionProject(id);
      if (!p) {
        // Sesi tanpa project: pakai project terakhir supaya tidak perlu memilih ulang
        const last = (await refreshRecent()).find((x) => x.state !== "missing");
        if (last && sessionId.value === id) p = await setSessionProject(id, last.root);
      }
      if (sessionId.value !== id) return;
      project.value = p;
      followIndexing();
    } catch {
      // backend belum jalan
    } finally {
      loading.value = false;
    }
  }

  /** Pakai folder ini untuk sesi aktif. Error (path salah) dilempar ke pemanggil. */
  async function choose(path) {
    const p = await setSessionProject(sessionId.value, path);
    project.value = p;
    followIndexing();
    refreshRecent();
    return p;
  }

  async function reindex() {
    if (!project.value) return;
    project.value = await reindexProject(project.value.root);
    followIndexing();
  }

  watch([sessionId, mode], load, { immediate: true });
  onScopeDispose(stopPolling);

  return { project, recent, loading, locked, choose, reindex, refreshRecent, reload: load };
}
