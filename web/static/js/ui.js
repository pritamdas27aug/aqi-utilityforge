// Extracted from app.js during ES module split.
import { $ } from './dom.js';
import { toastTimers } from './state.js';
import { escapeHtml } from './formatters.js';

function toast(message, type = 'info') {
  const region = $('#toast-region');
  const item = document.createElement('div');
  item.className = `toast ${type}`;
  item.textContent = message;
  region.appendChild(item);
  const timer = window.setTimeout(() => {
    toastTimers.delete(timer);
    item.remove();
  }, 4300);
  toastTimers.add(timer);
}

function clearToasts() {
  toastTimers.forEach((timer) => window.clearTimeout(timer));
  toastTimers.clear();
  const region = $('#toast-region');
  if (region) region.replaceChildren();
}

function setBusy(button, busy, label = 'Please wait…') {
  if (!button) return;
  if (busy) {
    button.dataset.hadFocus = document.activeElement === button ? 'true' : '';
    button.dataset.originalText = button.innerHTML;
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    button.innerHTML = `<span class="spinner"></span><span>${escapeHtml(label)}</span>`;
  } else {
    button.disabled = false;
    button.removeAttribute('aria-busy');
    if (button.dataset.originalText) button.innerHTML = button.dataset.originalText;
    if (button.dataset.hadFocus === 'true' && button.isConnected) {
      button.focus({ preventScroll: true });
    }
    delete button.dataset.hadFocus;
  }
}
function pageHeader(kicker, title, subtitle, action = '') {
  return `<div class="page-heading"><div class="page-heading-copy"><span class="eyebrow">${escapeHtml(kicker)}</span><h1>${escapeHtml(title)}</h1><p>${escapeHtml(subtitle)}</p></div>${action ? `<div class="heading-actions">${action}</div>` : ''}</div>`;
}
function scrollChatToBottom() {
  const messages = $('#chat-messages');
  if (messages) messages.scrollTop = messages.scrollHeight;
}

export { toast, clearToasts, setBusy, pageHeader, scrollChatToBottom };
