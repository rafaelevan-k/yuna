import { ref, watchEffect } from "vue";

const STORAGE_KEY = "yuna_dark";
const isDark = ref(localStorage.getItem(STORAGE_KEY) !== "false");

watchEffect(() => {
  document.documentElement.classList.toggle("dark", isDark.value);
  localStorage.setItem(STORAGE_KEY, String(isDark.value));
});

export function useTheme() {
  const toggleTheme = () => (isDark.value = !isDark.value);
  return { isDark, toggleTheme };
}
