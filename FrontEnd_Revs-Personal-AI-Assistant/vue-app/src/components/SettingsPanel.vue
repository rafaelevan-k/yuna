<script setup>
import { ref, reactive, computed, watch } from "vue";
import { getSettings, saveSettings } from "../api.js";

const props = defineProps({ open: Boolean });
const emit = defineEmits(["close", "saved"]);

const loading = ref(false);
const saving = ref(false);
const error = ref("");
const status = ref("");

// Daftar provider datang dari backend (ai_core/provider_presets.py)
const providers = ref({});
const providerIds = computed(() => Object.keys(providers.value));

const form = reactive({
  chat: { provider: "anthropic", model: "" },
  coding: { provider: "anthropic", model: "" },
});
// Edit per provider: { [id]: { api_key, base_url, clear } }
const edits = reactive({});
const configuring = ref("anthropic");

function applyServer(data) {
  providers.value = data.providers;
  form.chat = { ...data.chat };
  form.coding = { ...data.coding };
  for (const id of Object.keys(edits)) delete edits[id];
  for (const [id, p] of Object.entries(data.providers)) {
    edits[id] = { api_key: "", base_url: p.base_url || "", clear: false };
  }
  configuring.value = form.chat.provider;
}

async function load() {
  loading.value = true;
  error.value = "";
  status.value = "";
  try {
    applyServer(await getSettings());
  } catch (e) {
    error.value = `${e.message}. Pastikan backend Yuna sedang berjalan.`;
  } finally {
    loading.value = false;
  }
}

watch(() => props.open, (isOpen) => { if (isOpen) load(); });

function onProviderChange(mode) {
  const m = form[mode];
  const p = providers.value[m.provider];
  // Ganti ke model default provider baru kalau model lama bukan miliknya
  if (p && !p.models.includes(m.model)) m.model = p.default_model || "";
  configuring.value = m.provider; // langsung tampilkan pengaturan key-nya
}

function keyStatus(id) {
  const p = providers.value[id];
  if (!p) return "";
  if (!p.key_configured) return p.needs_key ? "Belum ada key" : "Key opsional";
  return p.key_source === "env" ? `Dari env ${p.env_key} (${p.key_masked})` : `Tersimpan (${p.key_masked})`;
}

function isReady(id) {
  const p = providers.value[id];
  return p && (p.key_configured || !p.needs_key) && (p.default_base_url || p.base_url);
}

async function save() {
  saving.value = true;
  error.value = "";
  status.value = "";
  try {
    const providerPatch = {};
    const clear = [];
    for (const [id, e] of Object.entries(edits)) {
      const p = providers.value[id];
      const patch = {};
      if (e.api_key.trim()) patch.api_key = e.api_key.trim();
      if ((e.base_url || "") !== (p.base_url || "")) patch.base_url = e.base_url.trim();
      if (Object.keys(patch).length) providerPatch[id] = patch;
      if (e.clear) clear.push(id);
    }
    const data = await saveSettings({
      chat: form.chat,
      coding: form.coding,
      providers: providerPatch,
      clear_keys: clear,
    });
    applyServer(data);
    status.value = "Tersimpan ✓";
    emit("saved", data);
  } catch (e) {
    error.value = e.message;
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <div v-if="open" class="fixed inset-0 z-50 flex items-center justify-center p-4 settings-backdrop" @click.self="emit('close')">
    <div class="settings-card w-full max-w-lg rounded-3xl p-6 shadow-2xl max-h-[90vh] overflow-y-auto" role="dialog" aria-label="Pengaturan Yuna">
      <div class="flex items-center justify-between mb-5">
        <h2 class="text-lg font-bold">⚙️ Pengaturan Model</h2>
        <button class="text-sm opacity-60 hover:opacity-100" @click="emit('close')" aria-label="Tutup">✕</button>
      </div>

      <p v-if="loading" class="text-sm opacity-60">Memuat…</p>

      <template v-else-if="providerIds.length">
        <!-- MODEL PER MODE -->
        <section v-for="mode in ['chat', 'coding']" :key="mode" class="mb-5">
          <h3 class="text-xs font-bold uppercase tracking-widest mb-2 opacity-60">
            Mode {{ mode === "chat" ? "Chat" : "Coding" }}
          </h3>
          <div class="grid grid-cols-2 gap-2">
            <label class="flex flex-col gap-1 text-xs">
              Provider
              <select v-model="form[mode].provider" @change="onProviderChange(mode)" class="settings-input">
                <option v-for="id in providerIds" :key="id" :value="id">
                  {{ providers[id].label }}{{ isReady(id) ? "" : " ⚠️" }}
                </option>
              </select>
            </label>
            <label class="flex flex-col gap-1 text-xs">
              Model
              <input
                v-model="form[mode].model"
                :list="`models-${form[mode].provider}`"
                :placeholder="providers[form[mode].provider]?.models.length ? '' : 'ketik nama model'"
                class="settings-input"
                spellcheck="false"
              />
            </label>
          </div>
          <p v-if="!isReady(form[mode].provider)" class="text-[11px] text-amber-500 mt-1">
            {{ providers[form[mode].provider].label }} belum siap: isi API key{{ form[mode].provider === "custom" ? " / Base URL" : "" }} di bawah.
          </p>
        </section>

        <datalist v-for="id in providerIds" :id="`models-${id}`" :key="id">
          <option v-for="m in providers[id].models" :key="m" :value="m" />
        </datalist>

        <!-- PROVIDER: API KEY & BASE URL -->
        <section class="mb-4">
          <h3 class="text-xs font-bold uppercase tracking-widest mb-2 opacity-60">API Key & Base URL</h3>

          <div class="flex flex-wrap gap-1.5 mb-3">
            <button
              v-for="id in providerIds"
              :key="id"
              @click="configuring = id"
              class="provider-chip text-[11px] px-2.5 py-1 rounded-full"
              :class="{ active: configuring === id }"
            >
              {{ isReady(id) ? "● " : "○ " }}{{ providers[id].label }}
            </button>
          </div>

          <div v-if="edits[configuring]" class="flex flex-col gap-3">
            <label class="flex flex-col gap-1 text-xs">
              <span class="flex justify-between">
                <span>API key {{ providers[configuring].needs_key ? "" : "(opsional)" }}</span>
                <span class="opacity-60">{{ keyStatus(configuring) }}</span>
              </span>
              <input
                v-model="edits[configuring].api_key"
                type="password"
                autocomplete="off"
                spellcheck="false"
                :placeholder="providers[configuring].key_configured ? 'Kosongkan untuk tetap memakai key lama' : 'Tempel API key di sini'"
                class="settings-input"
              />
            </label>
            <label v-if="providers[configuring].key_source === 'saved'" class="flex items-center gap-2 text-[11px] -mt-2 opacity-70">
              <input type="checkbox" v-model="edits[configuring].clear" /> Hapus key yang tersimpan
            </label>

            <label class="flex flex-col gap-1 text-xs">
              <span>Base URL {{ providers[configuring].default_base_url ? "(opsional)" : "(wajib)" }}</span>
              <input
                v-model="edits[configuring].base_url"
                spellcheck="false"
                :placeholder="providers[configuring].default_base_url || 'https://api.contoh.com/v1'"
                class="settings-input"
              />
              <span class="text-[10px] opacity-50">
                Kosongkan untuk memakai default{{ providers[configuring].default_base_url ? `: ${providers[configuring].default_base_url}` : "" }}.
                Wajib https:// kecuali localhost.
              </span>
            </label>
          </div>

          <p class="text-[11px] opacity-50 leading-relaxed mt-3">
            Key disimpan di PC kamu (<code>data/settings.json</code> di backend) dan hanya dikirim ke Base URL provider-nya.
            Frontend tidak pernah menerima key utuh.
          </p>
        </section>

        <p v-if="error" class="text-xs text-red-500 mb-3">{{ error }}</p>

        <div class="flex items-center justify-end gap-3">
          <span v-if="status" class="text-xs text-emerald-500">{{ status }}</span>
          <button class="px-4 py-2 rounded-xl text-sm opacity-70 hover:opacity-100" @click="emit('close')">Tutup</button>
          <button class="send-btn px-4 py-2 rounded-xl text-sm font-semibold disabled:opacity-50" :disabled="saving" @click="save">
            {{ saving ? "Menyimpan…" : "Simpan" }}
          </button>
        </div>
      </template>

      <p v-else-if="error" class="text-xs text-red-500">{{ error }}</p>
    </div>
  </div>
</template>

<style>
.settings-backdrop { background: rgba(0, 0, 0, 0.45); backdrop-filter: blur(4px); }
.settings-card { background: var(--bg-color); color: var(--text-main); border: 1px solid var(--glass-border); }
.settings-input {
  background: var(--yuna-bubble-bg);
  border: 1px solid var(--glass-border);
  color: var(--text-main);
  border-radius: 10px;
  padding: 8px 10px;
  font-size: 13px;
  outline: none;
}
.settings-input:focus { border-color: #2563eb; }
.provider-chip { border: 1px solid var(--glass-border); color: var(--text-sub); }
.provider-chip.active { background: #2563eb; border-color: #2563eb; color: #fff; }
</style>
