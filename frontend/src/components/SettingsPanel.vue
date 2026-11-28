<script setup>
import { computed, reactive, ref, watch } from "vue";
import { getRagStatus, indexProject, saveSettings } from "@/api/client";
import { useSettings } from "@/composables/useSettings";

const open = defineModel("open", { type: Boolean, default: false });
const { settings, loadSettings, setSettings, isProviderReady } = useSettings();

const loading = ref(false);
const saving = ref(false);
const error = ref("");
const status = ref("");

const form = reactive({
  chat: { provider: "", model: "" },
  coding: { provider: "", model: "" },
  tts: { engine: "", voice: "" },
});
const edits = reactive({}); // { [providerId]: { api_key, base_url, clear } }
const configuring = ref("anthropic");

const rag = reactive({ status: null, path: "", busy: false, error: "" });

const providers = computed(() => settings.value?.providers ?? {});
const providerIds = computed(() => Object.keys(providers.value));
const ttsEngines = computed(() => settings.value?.tts_engines ?? {});

function applyServer(data) {
  setSettings(data);
  form.chat = { ...data.chat };
  form.coding = { ...data.coding };
  form.tts = { ...data.tts };
  for (const id of Object.keys(edits)) delete edits[id];
  for (const [id, p] of Object.entries(data.providers)) {
    edits[id] = { api_key: "", base_url: p.base_url || "", clear: false };
  }
  configuring.value = data.chat.provider;
}

async function load() {
  loading.value = true;
  error.value = status.value = rag.error = "";
  const data = await loadSettings();
  if (data) applyServer(data);
  else error.value = "Tidak bisa memuat pengaturan. Pastikan backend Yuna sedang berjalan.";
  rag.status = await getRagStatus().catch(() => null);
  if (rag.status?.root) rag.path = rag.status.root;
  loading.value = false;
}

watch(open, (isOpen) => isOpen && load(), { immediate: true });

function onProviderChange(mode) {
  const m = form[mode];
  const p = providers.value[m.provider];
  if (p && !p.models.includes(m.model)) m.model = p.default_model || "";
  configuring.value = m.provider;
}

function onEngineChange() {
  form.tts.voice = ttsEngines.value[form.tts.engine]?.default_voice ?? "";
}

function keyStatus(id) {
  const p = providers.value[id];
  if (!p) return "";
  if (!p.key_configured) return p.needs_key ? "Belum ada key" : "Key opsional";
  return p.key_source === "env" ? `Dari env ${p.env_key} (${p.key_masked})` : `Tersimpan (${p.key_masked})`;
}

async function save() {
  saving.value = true;
  error.value = status.value = "";
  try {
    const providerPatch = {};
    const clear = [];
    for (const [id, e] of Object.entries(edits)) {
      const patch = {};
      if (e.api_key.trim()) patch.api_key = e.api_key.trim();
      if ((e.base_url || "") !== (providers.value[id].base_url || "")) patch.base_url = e.base_url.trim();
      if (Object.keys(patch).length) providerPatch[id] = patch;
      if (e.clear) clear.push(id);
    }
    applyServer(
      await saveSettings({
        chat: form.chat,
        coding: form.coding,
        tts: form.tts,
        providers: providerPatch,
        clear_keys: clear,
      }),
    );
    status.value = "Tersimpan ✓";
  } catch (e) {
    error.value = e.message;
  } finally {
    saving.value = false;
  }
}

async function runIndex() {
  if (!rag.path.trim()) return;
  rag.busy = true;
  rag.error = "";
  try {
    rag.status = await indexProject(rag.path.trim());
  } catch (e) {
    rag.error = e.message;
  } finally {
    rag.busy = false;
  }
}
</script>

<template>
  <div
    v-if="open"
    class="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/45 backdrop-blur-sm"
    @click.self="open = false"
  >
    <div
      class="w-full max-w-lg rounded-3xl p-6 shadow-2xl max-h-[90vh] overflow-y-auto bg-[var(--bg-color)] text-[var(--text-main)] border border-[var(--glass-border)]"
      role="dialog"
      aria-modal="true"
      aria-label="Pengaturan Yuna"
    >
      <div class="flex items-center justify-between mb-5">
        <h2 class="text-lg font-bold">⚙️ Pengaturan</h2>
        <button class="text-sm opacity-60 hover:opacity-100" aria-label="Tutup" @click="open = false">✕</button>
      </div>

      <p v-if="loading" class="text-sm opacity-60">Memuat…</p>
      <p v-else-if="!providerIds.length" class="text-xs text-red-500">{{ error }}</p>

      <template v-else>
        <!-- MODEL PER MODE -->
        <section v-for="mode in ['chat', 'coding']" :key="mode" class="mb-5">
          <h3 class="section-title">Mode {{ mode === "chat" ? "Chat" : "Coding" }}</h3>
          <div class="grid grid-cols-2 gap-2">
            <label class="flex flex-col gap-1 text-xs">
              Provider
              <select v-model="form[mode].provider" class="field" @change="onProviderChange(mode)">
                <option v-for="id in providerIds" :key="id" :value="id">
                  {{ providers[id].label }}{{ isProviderReady(id) ? "" : " ⚠️" }}
                </option>
              </select>
            </label>
            <label class="flex flex-col gap-1 text-xs">
              Model
              <input
                v-model="form[mode].model"
                :list="`models-${form[mode].provider}`"
                :placeholder="providers[form[mode].provider]?.models.length ? '' : 'ketik nama model'"
                class="field"
                spellcheck="false"
              />
            </label>
          </div>
          <p v-if="!isProviderReady(form[mode].provider)" class="text-[11px] text-amber-500 mt-1">
            {{ providers[form[mode].provider]?.label }} belum siap: isi API key{{
              form[mode].provider === "custom" ? " / Base URL" : ""
            }}
            di bawah.
          </p>
        </section>

        <datalist v-for="id in providerIds" :id="`models-${id}`" :key="id">
          <option v-for="m in providers[id].models" :key="m" :value="m" />
        </datalist>

        <!-- API KEY & BASE URL -->
        <section class="mb-5">
          <h3 class="section-title">API Key & Base URL</h3>
          <div class="flex flex-wrap gap-1.5 mb-3">
            <button
              v-for="id in providerIds"
              :key="id"
              class="chip text-[11px] px-2.5 py-1 rounded-full"
              :class="{ active: configuring === id }"
              @click="configuring = id"
            >
              {{ isProviderReady(id) ? "● " : "○ " }}{{ providers[id].label }}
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
                :placeholder="
                  providers[configuring].key_configured
                    ? 'Kosongkan untuk tetap memakai key lama'
                    : 'Tempel API key di sini'
                "
                class="field"
              />
            </label>
            <label
              v-if="providers[configuring].key_source === 'saved'"
              class="flex items-center gap-2 text-[11px] -mt-2 opacity-70"
            >
              <input v-model="edits[configuring].clear" type="checkbox" /> Hapus key yang tersimpan
            </label>
            <label class="flex flex-col gap-1 text-xs">
              <span>Base URL {{ providers[configuring].default_base_url ? "(opsional)" : "(wajib)" }}</span>
              <input
                v-model="edits[configuring].base_url"
                spellcheck="false"
                :placeholder="providers[configuring].default_base_url || 'https://api.contoh.com/v1'"
                class="field"
              />
              <span class="text-[10px] opacity-50">
                Kosongkan untuk memakai default{{
                  providers[configuring].default_base_url ? `: ${providers[configuring].default_base_url}` : ""
                }}. Wajib https:// kecuali localhost.
              </span>
            </label>
          </div>
          <p class="text-[11px] opacity-50 leading-relaxed mt-3">
            Key disimpan di PC kamu (<code>backend/data/settings.json</code>) dan hanya dikirim ke Base URL
            provider-nya.
          </p>
        </section>

        <!-- TTS -->
        <section class="mb-5">
          <h3 class="section-title">Suara (TTS)</h3>
          <div class="grid grid-cols-2 gap-2">
            <label class="flex flex-col gap-1 text-xs">
              Engine
              <select v-model="form.tts.engine" class="field" @change="onEngineChange">
                <option v-for="(e, id) in ttsEngines" :key="id" :value="id">{{ e.label }}</option>
              </select>
            </label>
            <label class="flex flex-col gap-1 text-xs">
              Suara
              <select v-model="form.tts.voice" class="field">
                <option v-for="v in ttsEngines[form.tts.engine]?.voices ?? []" :key="v" :value="v">{{ v }}</option>
              </select>
            </label>
          </div>
          <p class="text-[11px] opacity-50 mt-1">{{ ttsEngines[form.tts.engine]?.note }}</p>
        </section>

        <p v-if="error" class="text-xs text-red-500 mb-3">{{ error }}</p>
        <div class="flex items-center justify-end gap-3 mb-6">
          <span v-if="status" class="text-xs text-emerald-500">{{ status }}</span>
          <button
            class="primary-btn px-4 py-2 rounded-xl text-sm font-semibold disabled:opacity-50"
            :disabled="saving"
            @click="save"
          >
            {{ saving ? "Menyimpan…" : "Simpan" }}
          </button>
        </div>

        <!-- RAG -->
        <section class="pt-4 border-t border-[var(--glass-border)]">
          <h3 class="section-title">Project untuk Mode Coding</h3>
          <p class="text-[11px] opacity-60 mb-2">
            <template v-if="rag.status?.indexed">
              Ter-index: <code>{{ rag.status.root }}</code> ({{ rag.status.files }} file,
              {{ rag.status.chunks }} potongan)
            </template>
            <template v-else>Belum ada project yang di-index. Yuna akan menjawab tanpa konteks kode.</template>
          </p>
          <div class="flex gap-2">
            <input
              v-model="rag.path"
              class="field flex-1"
              spellcheck="false"
              placeholder="E:\Project\AppKamu"
              @keyup.enter="runIndex"
            />
            <button
              class="chip px-3 rounded-xl text-xs disabled:opacity-50"
              :disabled="rag.busy || !rag.path.trim()"
              @click="runIndex"
            >
              {{ rag.busy ? "Meng-index…" : rag.status?.indexed ? "Index ulang" : "Index" }}
            </button>
          </div>
          <p v-if="rag.error" class="text-xs text-red-500 mt-2">{{ rag.error }}</p>
          <p class="text-[10px] opacity-50 mt-2">
            Potongan kode yang relevan akan ikut dikirim ke model saat kamu bertanya di mode Coding.
          </p>
        </section>
      </template>
    </div>
  </div>
</template>
