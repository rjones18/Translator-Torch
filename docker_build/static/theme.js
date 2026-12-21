// Loaded before first paint (not deferred) so a saved light/dark choice never flashes.
// "system" (no data-theme) follows the OS setting.
try {
  const theme = localStorage.getItem("translator-torch-theme");
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
} catch { /* storage blocked: follow the system */ }
