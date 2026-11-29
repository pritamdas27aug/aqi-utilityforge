// Extracted from app.js during ES module split.
import { $, $$ } from './dom.js';
import { state } from './state.js';
import { APP_TITLE } from './config.js';
import { renderTopbar } from './topbar.js';
import { renderCurrentPage } from './router.js';

function openAccountMenu() {
  const menu = $('#account-dropdown');
  if (!menu) return;
  menu.hidden = false;
  $('#account-button')?.setAttribute('aria-expanded', 'true');
  menu.querySelector('button')?.focus();
}

function closeAccountMenu({ returnFocus = false } = {}) {
  const menu = $('#account-dropdown');
  if (!menu) return;
  const wasOpen = !menu.hidden;
  menu.hidden = true;
  $('#account-button')?.setAttribute('aria-expanded', 'false');
  if (returnFocus && wasOpen) $('#account-button')?.focus();
}

$('#account-button')?.addEventListener('click', () => {
  const menu = $('#account-dropdown');
  if (menu.hidden) openAccountMenu();
  else closeAccountMenu();
});
$('#account-settings')?.addEventListener('click', () => {
  closeAccountMenu();
  navigate('settings');
});
$('#account-menu')?.addEventListener('focusout', (event) => {
  if (!$('#account-menu').contains(event.relatedTarget)) closeAccountMenu();
});
$('#account-dropdown')?.addEventListener('keydown', (event) => {
  const items = $$('[role="menuitem"]', event.currentTarget);
  if (!items.length) return;
  const index = items.indexOf(document.activeElement);
  let next = null;
  if (event.key === 'ArrowDown') next = items[(index + 1 + items.length) % items.length];
  else if (event.key === 'ArrowUp') next = items[(index - 1 + items.length) % items.length];
  else if (event.key === 'Home') next = items[0];
  else if (event.key === 'End') next = items[items.length - 1];
  if (next) {
    event.preventDefault();
    next.focus();
  }
});
document.addEventListener('click', (event) => {
  if (!$('#account-menu').contains(event.target)) closeAccountMenu();
});
function navigate(page, updateHash = true) {
  const allowed = ['overview', 'chat', 'air-quality', 'destination', 'planner', 'indoor', 'family', 'notifications', 'settings'];
  state.activePage = allowed.includes(page) ? page : 'overview';
  $$('.nav-link').forEach((button) => button.classList.toggle('active', button.dataset.page === state.activePage || (state.activePage === 'family' && button.dataset.page === 'family')));
  if (updateHash) history.replaceState(null, '', `#${state.activePage}`);
  document.title = APP_TITLE;
  closeMobileNav();
  closeAccountMenu();
  renderTopbar();
  renderCurrentPage({ focusHeading: true });
}

function isCompactLayout() {
  return window.matchMedia('(max-width: 900px)').matches;
}

function syncSidebarAccessibility() {
  const sidebar = $('#sidebar');
  if (!sidebar) return;
  if (isCompactLayout() && !sidebar.classList.contains('open')) {
    sidebar.setAttribute('inert', '');
    sidebar.setAttribute('aria-hidden', 'true');
  } else {
    sidebar.removeAttribute('inert');
    sidebar.removeAttribute('aria-hidden');
  }
}

function openMobileNav() {
  const sidebar = $('#sidebar');
  if (!sidebar) return;
  sidebar.classList.add('open');
  $('#mobile-scrim')?.classList.add('visible');
  syncSidebarAccessibility();
  $('#mobile-menu')?.setAttribute('aria-expanded', 'true');
  sidebar.querySelector('.nav-link')?.focus();
}

function closeMobileNav({ returnFocus = false } = {}) {
  const sidebar = $('#sidebar');
  if (!sidebar) return;
  const wasOpen = sidebar.classList.contains('open');
  sidebar.classList.remove('open');
  $('#mobile-scrim')?.classList.remove('visible');
  syncSidebarAccessibility();
  $('#mobile-menu')?.setAttribute('aria-expanded', 'false');
  if (returnFocus && wasOpen) $('#mobile-menu')?.focus();
}
$$('.nav-link').forEach((button) => button.addEventListener('click', () => navigate(button.dataset.page)));
$('#mobile-menu')?.addEventListener('click', () => {
  if ($('#sidebar').classList.contains('open')) closeMobileNav({ returnFocus: true });
  else openMobileNav();
});
$('#mobile-scrim')?.addEventListener('click', () => closeMobileNav({ returnFocus: true }));
$('#topbar-location-button')?.addEventListener('click', () => navigate('air-quality'));

document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') {
    if (!$('#account-dropdown').hidden) {
      closeAccountMenu({ returnFocus: true });
      event.preventDefault();
      return;
    }
    if ($('#sidebar').classList.contains('open')) {
      closeMobileNav({ returnFocus: true });
      event.preventDefault();
    }
    return;
  }
  if (event.key !== 'Tab') return;
  const sidebar = $('#sidebar');
  if (!sidebar?.classList.contains('open')) return;
  const focusable = $$('a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])', sidebar);
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault();
    first.focus();
  }
});

window.addEventListener('resize', () => {
  syncSidebarAccessibility();
  renderTopbar();
});
syncSidebarAccessibility();

export { openAccountMenu, closeAccountMenu, navigate, isCompactLayout, syncSidebarAccessibility, openMobileNav, closeMobileNav };
