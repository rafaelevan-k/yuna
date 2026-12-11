import { ref } from "vue";
import { getProfile, saveProfile } from "@/api/client";

// State bersama: nama panggilan pengguna (dari backend, sama dengan Yuna Desktop).
const name = ref("");
const loaded = ref(false);

async function loadProfile() {
  try {
    name.value = (await getProfile()).name;
    loaded.value = true;
  } catch {
    // Backend mati: jangan tampilkan perkenalan, nanti dicoba lagi saat halaman dibuka ulang
  }
}

/** Simpan nama panggilan. Melempar ApiError (pesannya siap ditampilkan) kalau ditolak. */
async function setName(raw) {
  name.value = (await saveProfile({ name: raw })).name;
  return name.value;
}

export function useProfile() {
  return { name, loaded, loadProfile, setName };
}
