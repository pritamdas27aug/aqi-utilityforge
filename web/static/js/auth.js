// Extracted from app.js during ES module split.
import { $, $$ } from './dom.js';
import { state, getSigningOut, setSigningOut } from './state.js';
import { APP_TITLE } from './config.js';
import { api } from './api.js';
import { toast, clearToasts, setBusy } from './ui.js';
import { renderProfileSelector } from './profiles.js';
import { closeMobileNav, closeAccountMenu, navigate } from './navigation.js';
import { stopAutoRefresh } from './air-quality.js';
import { stopHourlyNotifications } from './notifications.js';
import { startSignedInSession } from './session.js';

function showAuthMessage(message, success = false) {
  const box = $('#auth-message');
  box.textContent = message;
  box.classList.remove('hidden', 'success');
  if (success) box.classList.add('success');
}

function clearAuthMessage() {
  $('#auth-message').classList.add('hidden');
}
function setAuthTab(tab) {
  const isLogin = tab === 'login';
  const isForgot = tab === 'forgot';
  const isReset = tab === 'reset';
  const isRegister = tab === 'register';
  const loginTabActive = isLogin || isForgot || isReset;
  $('#login-tab').classList.toggle('active', loginTabActive);
  $('#register-tab').classList.toggle('active', isRegister);
  $('#login-tab').setAttribute('aria-pressed', String(loginTabActive));
  $('#register-tab').setAttribute('aria-pressed', String(isRegister));
  $('#login-form').classList.toggle('hidden', !isLogin);
  $('#forgot-password-form').classList.toggle('hidden', !isForgot);
  $('#reset-password-form').classList.toggle('hidden', !isReset);
  $('#register-form').classList.toggle('hidden', !isRegister);
  $('#auth-title').textContent = isForgot ? 'Recover your password' : isReset ? 'Answer your recovery question' : isLogin ? 'Welcome back' : 'Create your household account';
  $('#auth-subtitle').textContent = isForgot
    ? 'Enter your username to see your recovery question.'
    : isReset
      ? 'Answer correctly, then choose a strong new password.'
      : isLogin
        ? 'Sign in to continue to your household dashboard.'
        : 'Set up your profile first. You can add family members later.';
  clearAuthMessage();
  if (!isReset) {
    const questionBox = $('#reset-question');
    if (questionBox) {
      questionBox.textContent = '';
      questionBox.classList.add('hidden');
    }
    const tokenInput = $('#reset-token');
    if (tokenInput) tokenInput.value = '';
  }
}

function clearAuthForms() {
  ['#login-form', '#forgot-password-form', '#reset-password-form', '#register-form'].forEach((selector) => $(selector)?.reset());
  const tokenInput = $('#reset-token');
  if (tokenInput) tokenInput.value = '';
  const questionBox = $('#reset-question');
  if (questionBox) {
    questionBox.textContent = '';
    questionBox.classList.add('hidden');
  }
  $$('[data-toggle-password]').forEach((button) => {
    const input = document.getElementById(button.dataset.togglePassword);
    if (input) input.type = 'password';
    button.textContent = 'Show password';
  });
}

function showApp() {
  $('#auth-screen').classList.add('hidden');
  $('#app-shell').classList.remove('hidden');
  $('#sidebar-user-name').textContent = state.user.display_name;
  $('#sidebar-avatar').textContent = (state.user.display_name || 'U').trim().slice(0, 1).toUpperCase();
  renderProfileSelector();
  closeAccountMenu();
  navigate(state.activePage, false);
}

function showAuth() {
  closeMobileNav();
  closeAccountMenu();
  $('#app-shell').classList.add('hidden');
  $('#auth-screen').classList.remove('hidden');
  document.title = APP_TITLE;
  setAuthTab('login');
}
$('#login-tab').addEventListener('click', () => setAuthTab('login'));
$('#register-tab').addEventListener('click', () => setAuthTab('register'));

$$('[data-toggle-password]').forEach((button) => {
  button.addEventListener('click', () => {
    const input = document.getElementById(button.dataset.togglePassword);
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    button.textContent = show ? 'Hide password' : 'Show password';
  });
});

$('#login-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  clearAuthMessage();
  const button = $('button[type="submit"]', event.currentTarget);
  setBusy(button, true, 'Signing in');
  const form = new FormData(event.currentTarget);
  try {
    const result = await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({
        username: form.get('username'),
        password: form.get('password'),
        remember_me: $('#remember-me').checked,
      }),
    });
    await startSignedInSession(result.user);
    toast('Welcome back to UtilityForge.', 'success');
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    setBusy(button, false);
  }
});

$('#forgot-password-link')?.addEventListener('click', () => {
  setAuthTab('forgot');
  $('#forgot-username')?.focus();
});
$('#forgot-back')?.addEventListener('click', () => setAuthTab('login'));
$('#reset-back')?.addEventListener('click', () => setAuthTab('login'));

$('#forgot-password-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  clearAuthMessage();
  const formElement = event.currentTarget;
  const button = $('button[type="submit"]', formElement);
  const username = new FormData(formElement).get('username');
  setBusy(button, true, 'Finding question');
  try {
    const result = await api('/api/auth/recovery-question', {
      method: 'POST',
      body: JSON.stringify({ username }),
    });
    formElement.reset();
    $('#reset-token').value = result.reset_token;
    const questionBox = $('#reset-question');
    if (questionBox) {
      questionBox.textContent = `Recovery question: ${result.question}`;
      questionBox.classList.remove('hidden');
    }
    setAuthTab('reset');
    showAuthMessage(result.message, true);
    $('#reset-answer')?.focus();
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    setBusy(button, false);
  }
});

$('#reset-password-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  clearAuthMessage();
  const button = $('button[type="submit"]', event.currentTarget);
  const form = new FormData(event.currentTarget);
  const password = String(form.get('password') || '');
  const answer = String(form.get('answer') || '');
  const token = String($('#reset-token')?.value || '');
  if (password !== String(form.get('confirm_password') || '')) {
    showAuthMessage('The passwords do not match. Please check both fields.');
    return;
  }
  if (!token) {
    showAuthMessage('This reset session is missing. Return to sign in and try again.');
    return;
  }
  setBusy(button, true, 'Saving password');
  try {
    const result = await api('/api/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ token, answer, password, confirm_password: form.get('confirm_password') }),
    });
    clearAuthForms();
    setAuthTab('login');
    showAuthMessage(result.message, true);
    $('#login-username')?.focus();
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    setBusy(button?.isConnected ? button : null, false);
  }
});

$('#register-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  clearAuthMessage();
  const button = $('button[type="submit"]', event.currentTarget);
  const form = new FormData(event.currentTarget);
  const password = String(form.get('password') || '');
  if (password !== String(form.get('confirm_password') || '')) {
    showAuthMessage('The passwords do not match. Please check both fields.');
    return;
  }
  setBusy(button, true, 'Creating account');
  try {
    const result = await api('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        display_name: form.get('display_name'),
        username: form.get('username'),
        password,
        confirm_password: form.get('confirm_password'),
        age: Number(form.get('age')),
        city: form.get('city'),
        state: form.get('state'),
        medical_notes: form.get('medical_notes'),
        recovery_question: form.get('recovery_question'),
        recovery_answer: form.get('recovery_answer'),
      }),
    });
    await startSignedInSession(result.user);
    toast('Your UtilityForge account is ready.', 'success');
  } catch (error) {
    showAuthMessage(error.message);
  } finally {
    setBusy(button, false);
  }
});
async function signOut() {
  if (getSigningOut()) return;
  setSigningOut(true);
  closeAccountMenu();
  try {
    await api('/api/auth/logout', { method: 'POST', body: '{}' });
  } catch (error) {
    toast(error.message, 'error');
  }
  stopAutoRefresh();
  stopHourlyNotifications();
  state.user = null;
  state.profiles = [];
  state.activeProfileId = null;
  state.snapshot = null;
  state.snapshotIsCached = false;
  state.snapshotCachedAt = null;
  state.snapshotLocation = '';
  state.snapshotLocationLabel = '';
  state.topbarStatus = 'No air data yet';
  state.topbarTone = 'neutral';
  state.topbarBusy = false;
  state.topbarMeta = '';
  state.currentCoordinates = null;
  state.locationSelection = null;
  state.destinationResult = null;
  state.chatLocationOverride = null;
  state.chat = [];
  state.activePage = 'overview';
  clearAuthForms();
  clearToasts();
  showAuth();
  toast('You have signed out.', 'success');
  setSigningOut(false);
  $('#login-username')?.focus();
}
$('#account-signout')?.addEventListener('click', signOut);

export { showAuthMessage, clearAuthMessage, setAuthTab, clearAuthForms, showApp, showAuth, signOut };
