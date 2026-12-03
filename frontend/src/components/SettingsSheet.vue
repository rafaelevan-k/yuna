<script setup>
import { Check, Trash2, X } from "lucide-vue-next";
import { AnimatePresence, motion } from "motion-v";
import { computed, nextTick, reactive, ref, watch } from "vue";
import { useEventListener } from "@vueuse/core";
import { saveSettings } from "@/api/client";
import ConfirmDialog from "@/components/ConfirmDialog.vue";
import { useSettings } from "@/composables/useSettings";

const open = defineModel("open", { type: Boolean, default: false });
const { settings, loadSettings, setSettings, isProviderReady } = useSettings();

const loading = ref(false);
const saving = ref(false);
const error = ref("");
const saved = ref(false);
const panel = ref(null);

const form = reactive({
  model: { provider: "", model: "" },
  auto_compact: true,
  tts: { engine: "", voice: "" },
  persona: { chat: "", coding: "" },
});
const edits = reactive({}); // { [providerId]: { api_key, base_url, context_tokens } }
const configuring = ref("anthropic");
const personaMode = ref("chat");
const PERSONA_MAX = 8000;

const providers = computed(() => settings.value?.providers ?? {});
const providerIds = computed(() => Object.keys(providers.value));
const ttsEngines = computed(() => settings.value?.tts_engines ?? {});
const current = computed(() => providers.value[configuring.value]);

function applyServer(data) {
  setSettings(data);
  form.model = { ...data.model };
  form.auto_compact = data.auto_compact;
  form.tts = { ...data.tts };
  // Kosong di server = memakai bawaan; tampilkan teks bawaannya supaya bisa langsung diedit
  form.persona = {
    chat: data.persona?.chat || data.persona_defaults?.chat || "",
    coding: data.persona?.coding || data.persona_defaults?.coding || "",
  };
  for (const id of Object.keys(edits)) delete edits[id];
  for (const [id, p] of Object.entries(data.providers)) {
    edits[id] = { api_key: "", base_url: p.base_url || "", context_tokens: p.context_tokens || "" };
  }
}

async function load() {
  loading.value = true;
  error.value = "";
  saved.value = false;
  const data = await loadSettings();
  if (data) {
    applyServer(data);
    configuring.value = data.model.provider;
  } else {
    error.value = "Backend Yuna belum bisa dihubungi. Jalankan backend dulu, lalu buka pengaturan lagi.";
  }
  loading.value = false;
}

watch(
  open,
  async (isOpen) => {
    if (!isOpen) return;
    await load();
    await nextTick();
    const el = panel.value?.$el ?? panel.value; // komponen motion → elemen DOM
    el?.querySelector?.("section select")?.focus();
  },
  { immediate: true },
);

function onProviderChange() {
  const m = form.model;
  const p = providers.value[m.provider];
  if (p && !p.models.includes(m.model)) m.model = p.default_model || "";
  configuring.value = m.provider;
}

function onEngineChange() {
  const engine = ttsEngines.value[form.tts.engine];
  // AivisSpeech: default = suara pertama yang terpasang di aplikasinya
  form.tts.voice = engine?.default_voice || engine?.voices?.[0] || "";
}

const personaDefaults = computed(() => settings.value?.persona_defaults ?? {});
const personaIsDefault = computed(
  () => form.persona[personaMode.value].trim() === (personaDefaults.value[personaMode.value] ?? ""),
);
function resetPersona() {
  form.persona[personaMode.value] = personaDefaults.value[personaMode.value] ?? "";
}

const voiceLabel = (v) => ttsEngines.value[form.tts.engine]?.voice_labels?.[v] ?? v;
const aivisOffline = computed(() => form.tts.engine === "aivis" && !ttsEngines.value.aivis?.available);
const checkingVoices = ref(false);

/** Muat ulang daftar suara (mis. setelah AivisSpeech dibuka) tanpa mengubah isian form. */
async function refreshVoices() {
  checkingVoices.value = true;
  const data = await loadSettings();
  checkingVoices.value = false;
  if (!data) return;
  setSettings(data);
  const engine = data.tts_engines[form.tts.engine];
  if (engine?.voices.length && !engine.voices.includes(form.tts.voice)) form.tts.voice = engine.voices[0];
}

function keyStatus(id) {
  const p = providers.value[id];
  if (!p) return "";
  if (!p.key_configured) return p.needs_key ? "Belum ada API key" : "API key opsional";
  return p.key_source === "env" ? `Dari env ${p.env_key}` : `Tersimpan (${p.key_masked})`;
}

// Key yang tersimpan harus dihapus dulu sebelum bisa diganti
const keyLocked = computed(() => current.value?.key_source === "saved");
const pendingKeyDelete = ref(null); // id provider yang menunggu konfirmasi
const deletingKey = ref(false);

/** Hapus key tersimpan langsung (tanpa tombol Simpan), isian form lain tidak ikut berubah. */
async function confirmKeyDelete() {
  const id = pendingKeyDelete.value;
  pendingKeyDelete.value = null;
  if (!id) return;
  deletingKey.value = true;
  error.value = "";
  saved.value = false;
  try {
    setSettings(await saveSettings({ clear_keys: [id] }));
    edits[id].api_key = "";
    await nextTick();
    document.getElementById("api-key-input")?.focus();
  } catch (e) {
    error.value = e.message;
  } finally {
    deletingKey.value = false;
  }
}

async function save() {
  saving.value = true;
  error.value = "";
  saved.value = false;
  try {
    const providerPatch = {};
    for (const [id, e] of Object.entries(edits)) {
      const patch = {};
      if (e.api_key.trim()) patch.api_key = e.api_key.trim();
      if ((e.base_url || "") !== (providers.value[id].base_url || "")) patch.base_url = e.base_url.trim();
      const ctx = Number(e.context_tokens) || 0;
      if (ctx !== (providers.value[id].context_tokens || 0)) patch.context_tokens = ctx;
      if (Object.keys(patch).length) providerPatch[id] = patch;
    }
    applyServer(
      await saveSettings({
        model: form.model,
        auto_compact: form.auto_compact,
        tts: form.tts,
        persona: form.persona,
        providers: providerPatch,
      }),
    );
    saved.value = true;
  } catch (e) {
    error.value = e.message;
  } finally {
    saving.value = false;
  }
}

useEventListener(window, "keydown", (e) => {
  // Escape saat dialog konfirmasi terbuka hanya menutup dialognya
  if (open.value && e.key === "Escape" && !pendingKeyDelete.value) open.value = false;
});

const ease = [0.22, 1, 0.36, 1];
</script>

<template>
  <AnimatePresence>
    <!-- Wrapper motion supaya exit anak-anaknya sempat dimainkan sebelum dilepas -->
    <motion.div
      v-if="open"
      key="settings"
      class="fixed inset-0 z-50"
      :exit="{ opacity: 1, transition: { duration: 0.45 } }"
    >
      <motion.div
        class="absolute inset-0 bg-ink/25 backdrop-blur-[2px]"
        :initial="{ opacity: 0 }"
        :animate="{ opacity: 1 }"
        :exit="{ opacity: 0 }"
        :transition="{ duration: 0.25 }"
        @click="open = false"
      />
      <motion.aside
        ref="panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-title"
        class="clay thin-scroll absolute inset-y-2 right-2 flex w-[calc(100%-1rem)] flex-col overflow-y-auto rounded-[28px] sm:w-[440px]"
        :initial="{ x: '100%' }"
        :animate="{ x: 0 }"
        :exit="{ x: '100%' }"
        :transition="{ duration: 0.45, ease }"
        data-lenis-prevent
      >
        <header
          class="sticky top-0 z-10 flex items-center justify-between rounded-t-[28px] bg-surface/90 px-6 py-5 backdrop-blur"
        >
          <h2 id="settings-title" class="font-serif text-[24px] font-medium tracking-[-0.01em]">Pengaturan</h2>
          <button
            class="clay-sm grid h-9 w-9 place-items-center rounded-full text-muted hover:text-ink"
            aria-label="Tutup pengaturan"
            @click="open = false"
          >
            <X :size="18" />
          </button>
        </header>

        <p v-if="loading" class="px-6 text-sm text-muted">Memuat…</p>
        <p v-else-if="!providerIds.length" class="px-6 text-sm text-danger">{{ error }}</p>

        <div v-else class="flex flex-1 flex-col gap-9 px-6 pb-8">
          <!-- Model (dipakai di mode Chat dan Coding) -->
          <section aria-labelledby="s-model">
            <h3 id="s-model" class="section-title">Model</h3>
            <p class="section-hint">Dipakai untuk mode Chat dan Coding.</p>
            <div class="mt-4 grid grid-cols-2 gap-2">
              <select v-model="form.model.provider" class="field" aria-label="Provider" @change="onProviderChange">
                <option v-for="id in providerIds" :key="id" :value="id">{{ providers[id].label }}</option>
              </select>
              <input
                v-model="form.model.model"
                :list="`models-${form.model.provider}`"
                :placeholder="providers[form.model.provider]?.models.length ? '' : 'Nama model'"
                aria-label="Nama model"
                class="field"
                spellcheck="false"
              />
              <p v-if="!isProviderReady(form.model.provider)" class="col-span-2 text-[12.5px] text-danger">
                {{ providers[form.model.provider]?.label }} belum punya API key.
                <button class="underline underline-offset-2" @click="configuring = form.model.provider">
                  Isi sekarang
                </button>
              </p>
            </div>
            <datalist v-for="id in providerIds" :id="`models-${id}`" :key="id">
              <option v-for="model in providers[id].models" :key="model" :value="model" />
            </datalist>

            <label class="mt-5 flex cursor-pointer items-start justify-between gap-4">
              <span>
                <span class="block text-[14px]">Ringkas percakapan panjang otomatis</span>
                <span class="mt-0.5 block text-[12.5px] text-muted">
                  Pesan lama dirangkum supaya hemat token. Tiga giliran terakhir selalu dikirim utuh, dan semua pesan
                  tetap tampil di layar.
                </span>
              </span>
              <input v-model="form.auto_compact" type="checkbox" role="switch" class="peer sr-only" />
              <span
                class="clay-press relative mt-0.5 h-7 w-12 shrink-0 rounded-full transition-colors duration-300 peer-checked:bg-accent peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-accent after:absolute after:top-1 after:left-1 after:h-5 after:w-5 after:rounded-full after:bg-surface after:shadow-[0_3px_6px_-2px_var(--clay-drop),inset_1px_1px_2px_var(--clay-hi),inset_-2px_-2px_3px_var(--clay-lo)] after:transition-transform after:duration-300 peer-checked:after:translate-x-5"
                aria-hidden="true"
              />
            </label>
          </section>

          <!-- Provider -->
          <section aria-labelledby="s-provider">
            <h3 id="s-provider" class="section-title">Provider & API key</h3>
            <p class="section-hint">Key disimpan di PC kamu dan hanya dikirim ke provider-nya.</p>
            <div class="mt-4 flex flex-col gap-3">
              <select v-model="configuring" class="field" aria-label="Provider yang diatur">
                <option v-for="id in providerIds" :key="id" :value="id">
                  {{ providers[id].label }}{{ isProviderReady(id) ? " (siap)" : "" }}
                </option>
              </select>

              <template v-if="current && edits[configuring]">
                <div class="flex flex-col gap-1.5">
                  <span class="flex justify-between text-[13px]">
                    <label for="api-key-input">API key</label>
                    <span class="text-muted">{{ keyStatus(configuring) }}</span>
                  </span>
                  <div class="flex gap-2">
                    <input
                      id="api-key-input"
                      v-model="edits[configuring].api_key"
                      type="password"
                      autocomplete="off"
                      spellcheck="false"
                      :disabled="keyLocked"
                      :placeholder="
                        keyLocked
                          ? 'Klik Hapus untuk mengganti'
                          : current.key_configured
                            ? 'Kosongkan untuk memakai key dari env'
                            : 'Tempel API key'
                      "
                      class="field min-w-0 flex-1 disabled:cursor-not-allowed"
                    />
                    <button
                      v-if="keyLocked"
                      type="button"
                      class="field flex !w-auto shrink-0 items-center gap-1.5 px-3 text-danger"
                      :disabled="deletingKey"
                      :aria-label="`Hapus API key ${current.label}`"
                      @click="pendingKeyDelete = configuring"
                    >
                      <Trash2 :size="15" :stroke-width="1.75" />
                      {{ deletingKey ? "Menghapus…" : "Hapus" }}
                    </button>
                  </div>
                </div>
                <label class="flex flex-col gap-1.5">
                  <span class="text-[13px]">Base URL{{ current.default_base_url ? "" : " (wajib)" }}</span>
                  <input
                    v-model="edits[configuring].base_url"
                    spellcheck="false"
                    :placeholder="current.default_base_url || 'https://api.contoh.com/v1'"
                    class="field"
                  />
                  <span class="text-[12px] text-muted">
                    Kosongkan untuk memakai alamat bawaan. Harus https, kecuali localhost.
                  </span>
                </label>
                <label class="flex flex-col gap-1.5">
                  <span class="text-[13px]">Batas konteks (token)</span>
                  <input
                    v-model.number="edits[configuring].context_tokens"
                    type="number"
                    min="0"
                    step="1024"
                    inputmode="numeric"
                    :placeholder="current.default_context_tokens.toLocaleString('id-ID')"
                    class="field"
                  />
                  <span class="text-[12px] text-muted">
                    Ukuran konteks model yang kamu pakai. Riwayat dan file dipangkas supaya muat. Kosongkan untuk
                    memakai bawaan.
                  </span>
                </label>
              </template>
            </div>
          </section>

          <!-- Persona -->
          <section aria-labelledby="s-persona">
            <h3 id="s-persona" class="section-title">Persona Yuna</h3>
            <p class="section-hint">
              Sifat, gaya bicara, dan aturan Yuna. Berlaku mulai pesan berikutnya, juga di Yuna Desktop.
            </p>
            <div class="mt-4 flex flex-col gap-2">
              <div class="flex items-center justify-between gap-3">
                <div class="clay-press flex rounded-full p-1" role="radiogroup" aria-label="Mode persona">
                  <button
                    v-for="m in ['chat', 'coding']"
                    :key="m"
                    type="button"
                    role="radio"
                    :aria-checked="personaMode === m"
                    class="rounded-full px-4 py-1 text-[13px] font-medium transition-colors duration-300"
                    :class="personaMode === m ? 'clay-accent text-accent-ink' : 'text-muted hover:text-ink'"
                    @click="personaMode = m"
                  >
                    {{ m === "chat" ? "Chat" : "Coding" }}
                  </button>
                </div>
                <button
                  type="button"
                  class="text-[12.5px] text-muted underline underline-offset-2 hover:text-ink disabled:no-underline disabled:opacity-50"
                  :disabled="personaIsDefault"
                  @click="resetPersona"
                >
                  {{ personaIsDefault ? "Memakai bawaan" : "Kembalikan ke bawaan" }}
                </button>
              </div>
              <textarea
                v-model="form.persona[personaMode]"
                :aria-label="`Persona mode ${personaMode === 'chat' ? 'Chat' : 'Coding'}`"
                :maxlength="PERSONA_MAX"
                rows="12"
                spellcheck="false"
                class="field thin-scroll min-h-[180px] resize-y font-mono !text-[12.5px] leading-relaxed"
              />
              <p class="flex justify-between text-[12px] text-muted">
                <span>Aturan soal membuka aplikasi selalu ditambahkan sistem.</span>
                <span>{{ form.persona[personaMode].length.toLocaleString("id-ID") }}/{{ PERSONA_MAX.toLocaleString("id-ID") }}</span>
              </p>
            </div>
          </section>

          <!-- Suara -->
          <section aria-labelledby="s-voice">
            <h3 id="s-voice" class="section-title">Suara</h3>
            <p class="section-hint">{{ ttsEngines[form.tts.engine]?.note }}</p>
            <div class="mt-4 grid grid-cols-2 gap-2">
              <select v-model="form.tts.engine" class="field" aria-label="Engine suara" @change="onEngineChange">
                <option v-for="(e, id) in ttsEngines" :key="id" :value="id">{{ e.label }}</option>
              </select>
              <select
                v-model="form.tts.voice"
                class="field"
                aria-label="Pilihan suara"
                :disabled="!ttsEngines[form.tts.engine]?.voices?.length"
              >
                <option v-if="!ttsEngines[form.tts.engine]?.voices?.length" value="">Belum ada suara</option>
                <option v-for="v in ttsEngines[form.tts.engine]?.voices ?? []" :key="v" :value="v">
                  {{ voiceLabel(v) }}
                </option>
              </select>
            </div>
            <div v-if="aivisOffline" class="mt-3 flex items-start gap-3 text-[13px] text-muted">
              <p class="flex-1">
                AivisSpeech belum berjalan, jadi Yuna sementara bicara pakai Edge TTS. Install gratis dari
                <a href="https://aivis-project.com/" target="_blank" rel="noopener" class="text-accent underline">
                  aivis-project.com</a
                >, buka aplikasinya, lalu cek lagi.
              </p>
              <button
                type="button"
                class="field shrink-0 !w-auto px-3"
                :disabled="checkingVoices"
                @click="refreshVoices"
              >
                {{ checkingVoices ? "Mengecek…" : "Cek lagi" }}
              </button>
            </div>
          </section>

          <div class="flex items-center justify-end gap-3">
            <p v-if="error" class="mr-auto text-[13px] text-danger">{{ error }}</p>
            <AnimatePresence>
              <motion.span
                v-if="saved"
                class="accent-transition flex items-center gap-1 text-[13px] text-accent"
                :initial="{ opacity: 0, x: 6 }"
                :animate="{ opacity: 1, x: 0 }"
                :exit="{ opacity: 0 }"
              >
                <Check :size="15" /> Tersimpan
              </motion.span>
            </AnimatePresence>
            <button
              class="clay-accent rounded-full px-6 py-2.5 text-[14px] font-medium disabled:opacity-60"
              :disabled="saving"
              @click="save"
            >
              {{ saving ? "Menyimpan…" : "Simpan pengaturan" }}
            </button>
          </div>
        </div>
      </motion.aside>
    </motion.div>
  </AnimatePresence>

  <ConfirmDialog
    :open="!!pendingKeyDelete"
    :title="`Hapus API key ${providers[pendingKeyDelete]?.label ?? ''}?`"
    :message="
      pendingKeyDelete
        ? `Key ${providers[pendingKeyDelete]?.key_masked} dihapus dari komputer ini. Setelah itu kamu bisa memasukkan key baru.`
        : ''
    "
    confirm-label="Hapus key"
    @confirm="confirmKeyDelete"
    @cancel="pendingKeyDelete = null"
  />
</template>

<style scoped>
.section-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--ink);
}
.section-hint {
  margin-top: 2px;
  font-size: 13px;
  color: var(--muted);
}
</style>
