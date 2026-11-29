from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]


def _read(name: str) -> str:
    return (PROJECT / name).read_text(encoding="utf-8")


def test_dockerfile_runs_one_non_root_worker_with_health_check():
    dockerfile = _read("Dockerfile")
    assert "FROM python:3.12-slim" in dockerfile
    assert "ARG APP_USER=appuser" in dockerfile
    assert "USER ${APP_USER}" in dockerfile
    assert '"--workers", "1"' in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "/api/health" in dockerfile
    assert '"--host", "0.0.0.0"' in dockerfile
    assert "EXPOSE 8000" in dockerfile


def test_docker_and_git_ignore_keep_secrets_and_data_out():
    dockerignore = _read(".dockerignore")
    gitignore = _read(".gitignore")
    for name in (".env", ".env.*", "data", "*.db", ".venv", "__pycache__", "node_modules"):
        assert name in dockerignore
    for name in (".env", ".env.*", "!.env.example", "data/", "*.db", ".venv/", "__pycache__/"):
        assert name in gitignore


def test_compose_uses_https_proxy_and_persistent_data_volume():
    compose = _read("compose.yaml")
    assert "build: ." in compose
    assert "env_file: .env" in compose
    assert "ALLOWED_HOSTS: ${PUBLIC_HOST" in compose
    assert "ALLOWED_ORIGINS: ${PUBLIC_ORIGIN" in compose
    assert 'COOKIE_SECURE: "true"' in compose
    assert "- app-data:/app/data" in compose
    assert '"8000:8000"' not in compose
    assert '- "80:80"' in compose
    assert '- "443:443"' in compose
    assert "image: caddy:2-alpine" in compose


def test_caddyfile_uses_runtime_domain_and_certificate_email():
    caddyfile = _read("Caddyfile")
    assert "{$PUBLIC_HOST}" in caddyfile
    assert "{$CADDY_EMAIL}" in caddyfile
    assert "reverse_proxy app:8000" in caddyfile


def test_deployment_env_template_is_safe_to_commit():
    template = _read("deploy.env.example")
    assert "PUBLIC_HOST=air.example.com" in template
    assert "PUBLIC_ORIGIN=https://air.example.com" in template
    assert "CADDY_EMAIL=admin@example.com" in template
    assert "APP_ENCRYPTION_KEY=" in template
    assert "LLM_PROVIDER=groq" in template
    assert "COOKIE_SECURE=true" in template
    assert "api_key=<" not in template.lower()


def test_fly_config_mounts_persistent_data_and_hides_secrets():
    fly_config = _read("fly.toml")
    assert "app = 'aqi-utilityforge'" in fly_config
    assert "APP_USER = 'root'" in fly_config
    assert "source = 'utilityforge_data'" in fly_config
    assert "destination = '/app/data'" in fly_config
    assert "ALLOWED_HOSTS = 'aqi-utilityforge.fly.dev'" in fly_config
    assert "ALLOWED_ORIGINS = 'https://aqi-utilityforge.fly.dev'" in fly_config
    assert "COOKIE_SECURE = 'true'" in fly_config
    assert "path = '/api/health'" in fly_config
    assert "port = 443" in fly_config
    assert "APP_ENCRYPTION_KEY" not in fly_config
    assert "NVIDIA_API_KEY" not in fly_config


def test_ci_runs_all_quality_gates_on_python_312():
    workflow = _read(".github/workflows/ci.yml")
    assert 'python-version: "3.12"' in workflow
    assert "ruff check ." in workflow
    assert "ruff format --check ." in workflow
    assert "mypy" in workflow
    assert "python -m pytest -q" in workflow


def test_ci_runs_frontend_lint_and_format_gates():
    workflow = _read(".github/workflows/ci.yml")
    assert "actions/setup-node@" in workflow
    assert 'node-version: "22"' in workflow
    assert "npm ci" in workflow
    assert "npm run lint" in workflow
    assert "npm run format:check" in workflow


def test_single_python_quality_config_is_active():
    assert not (PROJECT / "ruff.toml").exists()
    assert not (PROJECT / "pytest.ini").exists()
    config = _read("pyproject.toml")
    assert 'target-version = "py312"' in config
    for rule in ('"I"', '"B"', '"F"', '"PLE"', '"PERF"', '"RUF"'):
        assert rule in config
    assert "--cov=app" in config
    assert "--cov=backend" in config
    assert "--cov-fail-under=85" in config
    assert "magic-trailing-comma" not in config


def test_pre_commit_uses_installed_tools_and_skips_tests_for_mypy():
    hooks = _read(".pre-commit-config.yaml")
    assert "language: system" in hooks
    assert "--unsafe-fixes" not in hooks
    assert "^(app/|backend\\.py|database\\.py|security\\.py|services/)" in hooks
