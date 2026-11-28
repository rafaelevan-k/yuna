import { computed, ref } from "vue";
import { getSettings } from "@/api/client";

// State bersama (singleton) supaya header, panel, dan chat membaca data yang sama.
const settings = ref(null);
const loadError = ref("");
const panelOpen = ref(false);

async function loadSettings() {
  try {
    settings.value = await getSettings();
    loadError.value = "";
  } catch (err) {
    loadError.value = err.message;
  }
  return settings.value;
}

function isProviderReady(id) {
  const p = settings.value?.providers?.[id];
  return Boolean(p && (p.key_configured || !p.needs_key) && (p.default_base_url || p.base_url));
}

export function useSettings() {
  return {
    settings,
    loadError,
    panelOpen,
    loadSettings,
    isProviderReady,
    setSettings: (s) => (settings.value = s),
    modelFor: (mode) => computed(() => settings.value?.[mode]?.model || ""),
  };
}
