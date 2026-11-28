from pathlib import Path


PROJECT = Path(__file__).resolve().parents[1]


def test_browser_location_and_last_reading_are_persisted_per_account():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "utilityforge:last-location:v1:${state.user?.id" in app_js
    assert "localStorage.setItem(locationStorageKey()" in app_js
    assert "saved.snapshot" in app_js
    assert "restoreCachedLocationState();" in app_js
    assert "preserveCachedOnEmpty: true" in app_js
    assert "label: 'Your saved device location', preserveCachedOnEmpty: true" in app_js
    assert "loadSnapshot(city, region, { force: true, preserveCachedOnEmpty: true })" in app_js
    assert "Saved estimate · updating" in app_js


def test_dark_theme_is_available_across_auth_and_app_pages():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert html.count("data-theme-toggle") >= 2
    assert "THEME_STORAGE_KEY = 'utilityforge:theme:v1'" in app_js
    assert "prefers-color-scheme: dark" in app_js
    assert "applyTheme(storedTheme());" in app_js
    assert "<strong>Appearance</strong>" in app_js
    assert '[data-theme="dark"] {' in css
    assert "--bg: #0a101c;" in css
    assert '[data-theme="dark"] .auth-hero' in css
    assert '[data-theme="dark"] .chat-bubble' in css
    assert '[data-theme="dark"] .aqi-condition-banner.good' in css


def test_auto_refresh_updates_results_while_editing_a_location_field():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "if (editing && state.activePage === 'air-quality')" in app_js
    assert "if (target && state.snapshot) target.innerHTML = sourceSnapshot(state.snapshot);" in app_js
    assert "state.autoRefreshTimer = window.setInterval(runAutoRefresh, AUTO_REFRESH_MS);" in app_js


def test_assistant_uses_destination_check_location():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "function activeChatDestination()" in app_js
    assert "state.chatLocationOverride = 'destination';" in app_js
    assert "const destination = activeChatDestination();" in app_js
    assert "const city = destination?.city || guidanceProfile?.city || '';" in app_js
    assert "const coordinates = destination ? null : await ensureChatLocation();" in app_js
    assert "data-ask-destination" in app_js
    assert "Using the destination check for ${label} by default." in app_js


def test_family_modal_has_gender_control_and_sends_value():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'id="profile-gender"' in html
    assert "gender: $('#profile-gender').value" in app_js


def test_ui_has_visible_aqi_severity_and_indoor_car_recording():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    assert "aqi-condition-banner.bad" in css
    assert "aqi-condition-banner.warn" in css
    assert "'Car'" in app_js
    assert "Record a reading" in app_js
    assert "Live smart-device readings" in app_js
    backend = (PROJECT / "backend.py").read_text(encoding="utf-8")
    assert "HOME_ASSISTANT_SENSOR_MAP" in backend


def test_topbar_uses_right_aligned_grid_layout():
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    assert ".topbar { position: sticky; top: 0; z-index: 30; display: grid; grid-template-columns: minmax(0,1fr) auto;" in css
    assert ".topbar-right { margin-left: auto; display: flex; align-items: center; justify-content: flex-end;" in css


def test_family_navigation_has_one_family_entry():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    assert html.count('data-page="family"') == 1
    assert "Health Profiles</button>" not in html
    assert '<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">' in html


def test_chat_uses_current_location_without_city_fields():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'id="chat-city"' not in app_js
    assert 'id="chat-state"' not in app_js
    assert 'id="chat-location-error"' not in app_js
    assert "function findLocationConflict" not in app_js
    assert 'class="chat-location-summary"' in app_js
    assert "Mention a city in your question to check that city instead." in app_js
    assert "function ensureChatLocation()" in app_js
    assert "if (state.activePage === 'chat') ensureChatLocation();" in app_js
    assert "input.value = button.dataset.prompt" in app_js
    assert 'data-prompt="What air-quality information should I check before travelling tomorrow morning?"' in app_js


def test_identity_copy_distinguishes_account_owner():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    assert "function isSelfProfile(profile = activeProfile())" in app_js
    assert "'Guidance for: select a household profile'" in app_js
    assert "function updateChatIdentityCopy()" in app_js
    assert "id=\"chat-profile-label\"" in app_js
    assert "id=\"chat-privacy-owner\"" in app_js
    assert "id=\"chat-consent-text\"" in app_js
    assert "$('#chat-profile')?.addEventListener('change', updateChatIdentityCopy)" in app_js
    assert "isSelfProfile(guidanceProfile)" in app_js
    assert "Account owner" in html
    assert "Household manager" not in html


def test_assistant_renderer_preserves_section_headings():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    assert "const ASSISTANT_SECTION_LABELS = new Set([" in app_js
    assert "function isAssistantTableSeparator(line)" in app_js
    assert "function normalizeAssistantLines(lines)" in app_js
    assert "'how to check'" in app_js
    assert "'remember'" in app_js
    assert "ASSISTANT_SECTION_LABELS.has(label.toLowerCase())" in app_js
    assert "const numbered = line.match(" in app_js
    assert 'class="assistant-steps"' in app_js
    assert ".chat-bubble ol > li > strong" in css


def test_sign_out_clears_login_and_password_toggle():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "function clearAuthForms()" in app_js
    assert "['#login-form', '#forgot-password-form', '#reset-password-form', '#register-form'].forEach(selector => $(selector)?.reset());" in app_js
    assert "if (input) input.type = 'password';" in app_js
    assert "clearAuthForms();" in app_js
    assert "$('#login-username')?.focus();" in app_js


def test_login_page_has_recovery_question_password_reset_flow():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    backend = (PROJECT / "backend.py").read_text(encoding="utf-8")
    assert 'id="forgot-password-link"' in html
    assert "Forgot your password?" in html
    assert 'id="forgot-password-form"' in html
    assert 'id="forgot-username"' in html
    assert 'id="reset-password-form"' in html
    assert 'id="reset-token"' in html
    assert 'id="reset-question"' in html
    assert 'id="reset-answer"' in html
    assert 'id="register-recovery-question"' in html
    assert 'id="register-recovery-answer"' in html
    assert "api('/api/auth/recovery-question'" in app_js
    assert "api('/api/auth/reset-password'" in app_js
    assert "api('/api/account/recovery-question'" in app_js
    assert 'id="recovery-question-form"' in app_js
    assert "Password recovery" in app_js
    assert "needs a recovery question saved" in html
    assert "const formElement = event.currentTarget;" in app_js
    assert "formElement.reset();" in app_js
    assert "event.currentTarget.reset();" not in app_js
    assert "email: form.get('email')" not in app_js
    assert "api('/api/auth/forgot-password'" not in app_js
    assert "auth-dev-link" not in html
    assert "SMTP" not in html
    assert "class RecoveryQuestionInput" in backend
    assert "class ResetPasswordInput" in backend
    assert "class RecoveryAnswerInput" in backend
    assert "def save_recovery_question" in backend
    assert "def forgot_password" not in backend


def test_failed_login_keeps_password_reset_option():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert html.index('id="login-password"') < html.index('id="forgot-password-link"')
    assert html.index('id="forgot-password-link"') < html.index('id="remember-me"')

    start = app_js.index("$('#login-form').addEventListener")
    end = app_js.index("$('#forgot-password-link')?.addEventListener")
    login_handler = app_js[start:end]
    assert "showAuthMessage(error.message);" in login_handler
    assert "setAuthTab" not in login_handler
    assert "$('#login-form').classList" not in login_handler


def test_hourly_refresh_has_live_countdown():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    assert "const AUTO_REFRESH_MS = 60 * 60 * 1000;" in app_js
    assert "function formatCountdown(milliseconds)" in app_js
    assert "? `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`" in app_js
    assert "Air quality refreshes automatically every hour" in app_js
    assert "function refreshCountdownText()" in app_js
    assert "function ensureAutoRefresh()" in app_js
    assert "async function runAutoRefresh()" in app_js
    assert "await refreshSelectedAirQuality({ quiet: true });" in app_js
    assert "ensureAutoRefresh();" in app_js
    assert "stopAutoRefresh();" in app_js
    assert 'id="aqi-refresh-countdown"' in html
    assert "next update in" in app_js


def test_hourly_notifications_use_browser_prompt_and_ai_endpoint():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    sw = (PROJECT / "web" / "sw.js").read_text(encoding="utf-8")
    assert "const NOTIFICATION_INTERVAL_MS = 60 * 60 * 1000;" in app_js
    assert "function notificationPermission()" in app_js
    assert "async function registerNotificationWorker()" in app_js
    assert "await Notification.requestPermission();" in app_js
    assert "registration.showNotification(title, options)" in app_js
    assert "async function generateHourlyNotification(options = {})" in app_js
    assert "api('/api/notifications/check'" in app_js
    assert "api('/api/notifications'" in app_js
    assert "id=\"enable-notifications\"" in app_js
    assert "id=\"send-test-notification\"" in app_js
    assert "Health notes are never included in notifications." in app_js
    assert "notificationclick" in sw
    assert "utilityforge:open-notifications" in sw


def test_ui_copy_is_provider_neutral():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    backend = (PROJECT / "backend.py").read_text(encoding="utf-8")
    assert "AI-powered" in app_js
    assert "sent to an AI model for monitoring and analysis" in app_js
    assert "sent to an AI model for monitoring and analysis" in backend
    assert "Configured provider:" not in app_js
    assert "gemini" not in app_js.casefold()
    assert "gemini" not in html.casefold()
    assert "function providerLabel(value)" in app_js
    assert "Local fallback" in app_js


def test_product_branding_copy():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    readme = (PROJECT / "README.md").read_text(encoding="utf-8")
    assert '<title>UtilityForge | Urban Air Quality Assistant</title>' in html
    assert '<meta name="description" content="Urban Air Quality Assistant">' in html
    assert html.count('<strong>UtilityForge</strong><small>Urban Air Quality Assistant</small>') == 2
    assert 'APP_TITLE = \'UtilityForge | Urban Air Quality Assistant\'' in app_js
    assert '<h1>Breathe smarter. Live healthier.</h1>' in app_js
    assert '<h3 class="card-title">Upcoming air-quality outlook</h3>' in app_js
    assert "escapeHtml(model.model_domain || 'CAMS model')" in app_js
    assert "pageHeader('UtilityForge AI'" in app_js
    assert '<strong>UtilityForge AI</strong>' in app_js
    assert "'UtilityForge AI'" in app_js
    assert '# UtilityForge — Urban Air Quality Assistant' in readme


def test_ai_requests_allow_for_slow_model_responses():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "const API_TIMEOUT_MS = 45000;" in app_js
    assert "const AI_REQUEST_TIMEOUT_MS = 6 * 60 * 1000;" in app_js
    assert app_js.count("timeout: AI_REQUEST_TIMEOUT_MS") == 2
    assert "api('/api/chat', { method: 'POST', timeout: AI_REQUEST_TIMEOUT_MS," in app_js
    assert "api('/api/notifications/check', {" in app_js


def test_frontend_handles_stale_cache_and_stale_renders():
    app_js = (PROJECT / "web" / "static" / "app.js").read_text(encoding="utf-8")
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    assert "const CACHED_SNAPSHOT_MAX_AGE_MS = 6 * 60 * 60 * 1000;" in app_js
    assert "state.snapshotCachedAt = new Date(savedAt).toISOString();" in app_js
    assert "const generation = ++state.renderGeneration;" in app_js
    assert "if (generation !== state.renderGeneration || page !== state.activePage) return;" in app_js
    assert "if (options.transient) {" in app_js
    assert "transient: true" in app_js
    assert "class=\"skip-link\"" in html
    assert ".skip-link:focus" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
