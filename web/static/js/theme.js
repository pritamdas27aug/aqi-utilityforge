// Extracted from app.js during ES module split.
import { THEME_STORAGE_KEY } from './config.js';
import { $, $$ } from './dom.js';

function storedTheme() {
  try {
    return localStorage.getItem(THEME_STORAGE_KEY);
  } catch (_error) {
    return null;
  }
}
function applyTheme(value, persist = false) {
  const systemDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches === true;
  const theme = value === 'dark' || value === 'light' ? value : systemDark ? 'dark' : 'light';
  document.documentElement.dataset.theme = theme;
  const themeMeta = $('meta[name="theme-color"]');
  if (themeMeta) themeMeta.content = theme === 'dark' ? '#0a101c' : '#faf8ff';
  const next = theme === 'dark' ? 'light' : 'dark';
  const label = `Switch to ${next} mode`;
  $$('[data-theme-toggle]').forEach((button) => {
    button.setAttribute('aria-label', label);
    button.setAttribute('title', label);
    button.setAttribute('aria-pressed', String(theme === 'dark'));
    const labelNode = $('[data-theme-toggle-label]', button);
    if (labelNode) labelNode.textContent = label;
    const iconNode = $('.material-symbols-outlined', button);
    if (iconNode) iconNode.textContent = theme === 'dark' ? 'light_mode' : 'dark_mode';
  });
  if (persist) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch (_error) {}
  }
}
applyTheme(storedTheme());

export { storedTheme, applyTheme };
