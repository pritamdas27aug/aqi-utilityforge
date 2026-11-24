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
