import { ref, watchEffect } from "vue";

const STORAGE_KEY = "yuna_dark";
const stored = localStorage.getItem(STORAGE_KEY);
// Belum pernah memilih → ikuti setting sistem
const isDark = ref(stored === null ? window.matchMedia?.("(prefers-color-scheme: dark)").matches : stored === "true");

watchEffect(() => {
  document.documentElement.classList.toggle("dark", isDark.value);
});

export function useTheme() {
  const toggleTheme = () => {
    isDark.value = !isDark.value;
    localStorage.setItem(STORAGE_KEY, String(isDark.value));
  };
  return { isDark, toggleTheme };
}
