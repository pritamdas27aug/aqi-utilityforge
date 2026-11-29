import re
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
WEB = PROJECT / "web"
STATIC = WEB / "static"


def frontend_source():
    """All frontend source files, so contract checks survive ES module splits."""
    sources = [STATIC / "app.js", *sorted((STATIC / "js").glob("**/*.js"))]
    sources += [WEB / "index.html", STATIC / "styles.css", WEB / "sw.js"]
    return "\n".join(path.read_text(encoding="utf-8") for path in sources)


def module_source(name):
    return (STATIC / "js" / name).read_text(encoding="utf-8")


def backend_source():
    """Backend source may be split between the shim and packaged modules."""
    paths = [PROJECT / name for name in ("backend.py", "database.py", "security.py")]
    paths += sorted((PROJECT / "app").glob("**/*.py"))
    paths += sorted((PROJECT / "services").glob("**/*.py"))
    return "\n".join(path.read_text(encoding="utf-8") for path in paths if path.is_file())


def collapsed(source):
    return " ".join(source.split())


def python_literals(source):
    """Join adjacent Python string literals used for long UI copy."""
    literals = re.findall(r'"([^"\n]*)"|\'([^\'\n]*)\'', source)
    return "".join(first or second for first, second in literals)


def test_browser_location_and_last_reading_are_persisted_per_account():
    source = frontend_source()
    assert "utilityforge:last-location:v1:${state.user?.id" in source
    assert "localStorage.setItem(locationStorageKey()" in source
    assert "saved.snapshot" in source
    assert "restoreCachedLocationState();" in source
    assert "preserveCachedOnEmpty: true" in source
    assert "label: 'Your saved device location', preserveCachedOnEmpty: true" in source
    assert "loadSnapshot(city, region, { force: true, preserveCachedOnEmpty: true })" in source
    assert "Saved estimate · updating" in source


def test_dark_theme_is_available_across_auth_and_app_pages():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    source = frontend_source()
    assert html.count("data-theme-toggle") >= 2
    assert "THEME_STORAGE_KEY = 'utilityforge:theme:v1'" in source
    assert "prefers-color-scheme: dark" in source
    assert "applyTheme(storedTheme());" in source
    assert "<strong>Appearance</strong>" in source
    assert '[data-theme="dark"] {' in css
    assert "--bg: #0a101c;" in css
    assert '[data-theme="dark"] .auth-hero' in css
    assert '[data-theme="dark"] .chat-bubble' in css
    assert '[data-theme="dark"] .aqi-condition-banner.good' in css


def test_auto_refresh_updates_results_while_editing_a_location_field():
    source = frontend_source()
    assert "if (editing && state.activePage === 'air-quality')" in source
    assert "if (target && state.snapshot) target.innerHTML = sourceSnapshot(state.snapshot);" in source
    assert "state.autoRefreshTimer = window.setInterval(runAutoRefresh, AUTO_REFRESH_MS);" in source


def test_assistant_uses_destination_check_location():
    source = frontend_source()
    assert "function activeChatDestination()" in source
    assert "state.chatLocationOverride = 'destination';" in source
    assert "const destination = activeChatDestination();" in source
    assert "const city = destination?.city || guidanceProfile?.city || '';" in source
    assert "const coordinates = destination ? null : await ensureChatLocation();" in source
    assert "data-ask-destination" in source
    assert "Using the destination check for ${label} by default." in source


def test_family_modal_has_gender_control_and_sends_value():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    source = frontend_source()
    assert 'id="profile-gender"' in html
    assert "gender: $('#profile-gender').value" in source


def test_ui_has_visible_aqi_severity_and_indoor_car_recording():
    source = frontend_source()
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    assert "aqi-condition-banner.bad" in css
    assert "aqi-condition-banner.warn" in css
    assert "'Car'" in source
    assert "Record a reading" in source
    assert "Live smart-device readings" in source
    backend = backend_source()
    assert "HOME_ASSISTANT_SENSOR_MAP" in backend


def test_topbar_uses_right_aligned_grid_layout():
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    assert (
        ".topbar { position: sticky; top: 0; z-index: 30; display: grid; grid-template-columns: minmax(0,1fr) auto;"
        in css
    )
    assert ".topbar-right { margin-left: auto; display: flex; align-items: center; justify-content: flex-end;" in css


def test_family_navigation_has_one_family_entry():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    assert html.count('data-page="family"') == 1
    assert "Health Profiles</button>" not in html
    assert '<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">' in html


def test_chat_uses_current_location_without_city_fields():
    source = frontend_source()
    assert 'id="chat-city"' not in source
    assert 'id="chat-state"' not in source
    assert 'id="chat-location-error"' not in source
    assert "function findLocationConflict" not in source
    assert 'class="chat-location-summary"' in source
    assert 'id="chat-location-text"' in source
    assert "$('#chat-location-text')" in source
    assert "Mention a city in your question to check that city instead." in source
    assert "function ensureChatLocation()" in source
    assert "if (state.activePage === 'chat') ensureChatLocation();" in source
    assert "input.value = button.dataset.prompt" in source
    assert 'data-prompt="What air-quality information should I check before travelling tomorrow morning?"' in source


def test_material_icon_names_are_supported():
    source = frontend_source()
    assert "chat_spark" not in source
    assert "icon('auto_awesome')" in source


def test_identity_copy_distinguishes_account_owner():
    source = frontend_source()
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    assert "function isSelfProfile(profile = activeProfile())" in source
    assert "'Guidance for: select a household profile'" in source
    assert "function updateChatIdentityCopy()" in source
    assert 'id="chat-profile-label"' in source
    assert 'id="chat-privacy-owner"' in source
    assert 'id="chat-consent-text"' in source
    assert "$('#chat-profile')?.addEventListener('change', updateChatIdentityCopy)" in source
    assert "isSelfProfile(guidanceProfile)" in source
    assert "Account owner" in html
    assert "Household manager" not in html


def test_assistant_renderer_preserves_section_headings():
    source = frontend_source()
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    assert "const ASSISTANT_SECTION_LABELS = new Set([" in source
    assert "function isAssistantTableSeparator(line)" in source
    assert "function normalizeAssistantLines(lines)" in source
    assert "'how to check'" in source
    assert "'remember'" in source
    assert "ASSISTANT_SECTION_LABELS.has(label.toLowerCase())" in source
    assert "const numbered = line.match(" in source
    assert 'class="assistant-steps"' in source
    assert ".chat-bubble ol > li > strong" in css


def test_sign_out_clears_login_and_password_toggle():
    source = frontend_source()
    assert "function clearAuthForms()" in source
    assert (
        "['#login-form', '#forgot-password-form', '#reset-password-form', '#register-form'].forEach((selector) => $(selector)?.reset());"
        in source
    )
    assert "if (input) input.type = 'password';" in source
    assert "clearAuthForms();" in source
    assert "$('#login-username')?.focus();" in source


def test_login_page_has_recovery_question_password_reset_flow():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    source = frontend_source()
    backend = backend_source()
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
    assert "api('/api/auth/recovery-question'" in source
    assert "api('/api/auth/reset-password'" in source
    assert "api('/api/account/recovery-question'" in source
    assert 'id="recovery-question-form"' in source
    assert "Password recovery" in source
    assert "needs a recovery question saved" in html
    assert "const formElement = event.currentTarget;" in source
    assert "formElement.reset();" in source
    assert "event.currentTarget.reset();" not in source
    assert "email: form.get('email')" not in source
    assert "api('/api/auth/forgot-password'" not in source
    assert "auth-dev-link" not in html
    assert "SMTP" not in html
    assert "class RecoveryQuestionInput" in backend
    assert "class ResetPasswordInput" in backend
    assert "class RecoveryAnswerInput" in backend
    assert "def save_recovery_question" in backend
    assert "def forgot_password" not in backend


def test_failed_login_keeps_password_reset_option():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    auth = module_source("auth.js")
    assert html.index('id="login-password"') < html.index('id="forgot-password-link"')
    assert html.index('id="forgot-password-link"') < html.index('id="remember-me"')

    start = auth.index("$('#login-form').addEventListener")
    end = auth.index("$('#forgot-password-link')?.addEventListener")
    login_handler = auth[start:end]
    assert "showAuthMessage(error.message);" in login_handler
    assert "setAuthTab" not in login_handler
    assert "$('#login-form').classList" not in login_handler


def test_hourly_refresh_has_live_countdown():
    source = frontend_source()
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    assert "const AUTO_REFRESH_MS = 60 * 60 * 1000;" in source
    assert "function formatCountdown(milliseconds)" in source
    assert "? `${hours}:${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`" in source
    assert "Air quality refreshes automatically every hour" in source
    assert "function refreshCountdownText()" in source
    assert "function ensureAutoRefresh()" in source
    assert "async function runAutoRefresh()" in source
    assert "await refreshSelectedAirQuality({ quiet: true });" in source
    assert "ensureAutoRefresh();" in source
    assert "stopAutoRefresh();" in source
    assert 'id="aqi-refresh-countdown"' in html
    assert "next update in" in source


def test_hourly_notifications_use_browser_prompt_and_ai_endpoint():
    source = frontend_source()
    sw = (PROJECT / "web" / "sw.js").read_text(encoding="utf-8")
    assert "const NOTIFICATION_INTERVAL_MS = 60 * 60 * 1000;" in source
    assert "function notificationPermission()" in source
    assert "async function registerNotificationWorker()" in source
    assert "await Notification.requestPermission();" in source
    assert "registration.showNotification(title, options)" in source
    assert "async function generateHourlyNotification(options = {})" in source
    assert "api('/api/notifications/check'" in source
    assert "api('/api/notifications'" in source
    assert 'id="enable-notifications"' in source
    assert 'id="send-test-notification"' in source
    assert "Health notes are never included in notifications." in source
    assert "notificationclick" in sw
    assert "utilityforge:open-notifications" in sw


def test_ui_copy_is_provider_neutral():
    source = frontend_source()
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    backend = backend_source()
    assert "AI-powered" in source
    assert "sent to an AI model for monitoring and analysis" in source
    assert "sent to an AI model for monitoring and analysis" in python_literals(backend)
    assert "Configured provider:" not in source
    assert "gemini" not in source.casefold()
    assert "gemini" not in html.casefold()
    # Ignore external font URLs; no AI provider may be named in visible UI copy.
    copy_without_urls = re.sub(r'https?://[^\s"\'<>]+', "", source)
    for provider in ("gemini", "google", "hugging face", "huggingface", "grok", "nvidia"):
        assert provider not in copy_without_urls.casefold()
    assert "function providerLabel(value)" in source
    assert "Local fallback" in source


def test_product_branding_copy():
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    source = frontend_source()
    readme = (PROJECT / "README.md").read_text(encoding="utf-8")
    assert "<title>UtilityForge | Urban Air Quality Assistant</title>" in html
    assert '<meta name="description" content="Urban Air Quality Assistant">' in html
    assert html.count("<strong>UtilityForge</strong><small>Urban Air Quality Assistant</small>") == 2
    assert "APP_TITLE = 'UtilityForge | Urban Air Quality Assistant'" in source
    assert "<h1>Breathe smarter. Live healthier.</h1>" in source
    assert '<h3 class="card-title">Upcoming air-quality outlook</h3>' in source
    assert "escapeHtml(model.model_domain || 'CAMS model')" in source
    assert "pageHeader('UtilityForge AI'" in source
    assert "<strong>UtilityForge AI</strong>" in source
    assert "'UtilityForge AI'" in source
    assert "# UtilityForge — Urban Air Quality Assistant" in readme


def test_ai_requests_allow_for_slow_model_responses():
    source = frontend_source()
    assert "const API_TIMEOUT_MS = 45000;" in source
    assert "const AI_REQUEST_TIMEOUT_MS = 6 * 60 * 1000;" in source
    assert source.count("timeout: AI_REQUEST_TIMEOUT_MS") == 2
    chat_call_start = source.index("api('/api/chat', {")
    chat_call = source[chat_call_start : chat_call_start + 200]
    assert "method: 'POST'" in chat_call
    assert "timeout: AI_REQUEST_TIMEOUT_MS" in chat_call
    assert "api('/api/notifications/check', {" in source


def test_frontend_handles_stale_cache_and_stale_renders():
    source = frontend_source()
    css = (PROJECT / "web" / "static" / "styles.css").read_text(encoding="utf-8")
    html = (PROJECT / "web" / "index.html").read_text(encoding="utf-8")
    assert "const CACHED_SNAPSHOT_MAX_AGE_MS = 6 * 60 * 60 * 1000;" in source
    assert "state.snapshotCachedAt = new Date(savedAt).toISOString();" in source
    assert "const generation = ++state.renderGeneration;" in source
    assert "if (generation !== state.renderGeneration || page !== state.activePage) return;" in source
    assert "if (options.transient) {" in source
    assert "transient: true" in source
    assert 'class="skip-link"' in html
    assert ".skip-link:focus" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
