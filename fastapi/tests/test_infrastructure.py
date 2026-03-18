"""Infrastructure-as-code tests.

Parses config files directly to verify critical Traefik routing, ACME TLS, security
headers, CORS configuration, and removal of Nginx — without requiring a running stack.
Also validates GitHub Actions CI workflow, Inter typography, and type-check script.
Catches configuration drift early in CI.
"""
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DOCKER_COMPOSE = ROOT / "docker-compose.yml"
MAIN_PY = ROOT / "fastapi" / "main.py"
ENV_EXAMPLE = ROOT / "aictx.env.example"


def _load_compose() -> dict:
    return yaml.safe_load(DOCKER_COMPOSE.read_text())


def _all_labels(service_config: dict) -> list[str]:
    return service_config.get("labels", [])


def test_traefik_service_exists():
    """docker-compose.yml has a traefik service with image traefik:v3.6."""
    compose = _load_compose()
    assert "traefik" in compose["services"], "traefik service not found in docker-compose.yml"
    traefik_image = compose["services"]["traefik"]["image"]
    assert "traefik:v3.6" in traefik_image, (
        f"Expected traefik:v3.6, got: {traefik_image}"
    )


def test_traefik_acme_config():
    """Traefik command args contain ACME httpchallenge configuration."""
    compose = _load_compose()
    command_args = compose["services"]["traefik"]["command"]
    # Join list to a single string for easy substring search
    args_str = "\n".join(str(a) for a in command_args)
    assert "certificatesresolvers.letsencrypt.acme.httpchallenge=true" in args_str, (
        "Traefik ACME httpchallenge not configured. "
        "Expected: --certificatesresolvers.letsencrypt.acme.httpchallenge=true"
    )
    assert "certificatesresolvers.letsencrypt.acme.storage=/letsencrypt/acme.json" in args_str, (
        "Traefik ACME storage path not configured."
    )


def test_security_headers_middleware():
    """Traefik service labels define sec-headers middleware with HSTS, frameDeny, contentTypeNosniff, CSP."""
    compose = _load_compose()
    traefik_labels = _all_labels(compose["services"]["traefik"])
    labels_str = "\n".join(traefik_labels)

    assert "sec-headers.headers.forceSTSHeader=true" in labels_str, (
        "Missing HSTS forceSTSHeader in sec-headers middleware"
    )
    assert "sec-headers.headers.frameDeny=true" in labels_str, (
        "Missing frameDeny in sec-headers middleware"
    )
    assert "sec-headers.headers.contentTypeNosniff=true" in labels_str, (
        "Missing contentTypeNosniff in sec-headers middleware"
    )
    assert "sec-headers.headers.contentSecurityPolicy=" in labels_str, (
        "Missing contentSecurityPolicy in sec-headers middleware"
    )


def test_aictx_routing_labels():
    """aictx service labels contain Traefik router rule with PathPrefix for /api, /health, /spike."""
    compose = _load_compose()
    aictx_labels = _all_labels(compose["services"]["aictx"])
    labels_str = "\n".join(aictx_labels)

    assert "traefik.http.routers.aictx.rule=" in labels_str, (
        "aictx service missing traefik.http.routers.aictx.rule label"
    )
    assert "PathPrefix(`/api`)" in labels_str, (
        "aictx router rule missing PathPrefix('/api')"
    )
    assert "PathPrefix(`/health`)" in labels_str, (
        "aictx router rule missing PathPrefix('/health')"
    )
    assert "PathPrefix(`/spike`)" in labels_str, (
        "aictx router rule missing PathPrefix('/spike')"
    )


def test_dashboard_routing_labels():
    """dashboard service labels contain PathPrefix for /widget, /dashboard, /_next and strip-widget middleware."""
    compose = _load_compose()
    dashboard_labels = _all_labels(compose["services"]["dashboard"])
    labels_str = "\n".join(dashboard_labels)

    assert "PathPrefix(`/widget`)" in labels_str, (
        "dashboard router rule missing PathPrefix('/widget')"
    )
    assert "PathPrefix(`/dashboard`)" in labels_str, (
        "dashboard router rule missing PathPrefix('/dashboard')"
    )
    assert "PathPrefix(`/_next`)" in labels_str, (
        "dashboard router rule missing PathPrefix('/_next')"
    )
    assert "strip-widget" in labels_str, (
        "dashboard service missing strip-widget middleware reference"
    )
    assert "strip-widget.stripprefixregex.regex=/widget" in labels_str, (
        "strip-widget middleware regex not configured to strip /widget prefix"
    )


def test_chatwoot_catch_all_priority():
    """chatwoot service labels contain catch-all router with priority=1."""
    compose = _load_compose()
    chatwoot_labels = _all_labels(compose["services"]["chatwoot"])
    labels_str = "\n".join(chatwoot_labels)

    assert "traefik.http.routers.chatwoot.rule=" in labels_str, (
        "chatwoot service missing traefik router rule label"
    )
    assert "traefik.http.routers.chatwoot.priority=1" in labels_str, (
        "chatwoot catch-all router must have priority=1 to not override more specific routes"
    )


def test_nginx_service_removed():
    """docker-compose.yml does NOT have an nginx service key."""
    compose = _load_compose()
    assert "nginx" not in compose["services"], (
        "nginx service must be removed from docker-compose.yml. "
        "Two reverse proxies on ports 80/443 will conflict."
    )


def test_cors_not_wildcard():
    """fastapi/main.py uses CORS_ORIGINS env var and does NOT use wildcard allow_origins."""
    content = MAIN_PY.read_text()

    assert "CORS_ORIGINS" in content, (
        "main.py must read CORS_ORIGINS from environment for the CORS allowlist"
    )
    assert 'allow_origins=["*"]' not in content, (
        "main.py must not use wildcard allow_origins=[\"*\"]. "
        "Wildcard + allow_credentials=True is rejected by browsers."
    )


def test_env_example_has_traefik_vars():
    """aictx.env.example contains DOMAIN, ACME_EMAIL, and CORS_ORIGINS variables."""
    content = ENV_EXAMPLE.read_text()

    assert "DOMAIN=" in content, "aictx.env.example missing DOMAIN= variable"
    assert "ACME_EMAIL=" in content, "aictx.env.example missing ACME_EMAIL= variable"
    assert "CORS_ORIGINS=" in content, "aictx.env.example missing CORS_ORIGINS= variable"


def test_loki_service_exists():
    """docker-compose.yml has Loki service with correct image."""
    compose = _load_compose()
    assert "loki" in compose["services"]
    assert "grafana/loki:3.6.7" in compose["services"]["loki"]["image"]


def test_alloy_service_exists():
    """docker-compose.yml has Alloy service."""
    compose = _load_compose()
    assert "alloy" in compose["services"]
    assert "grafana/alloy" in compose["services"]["alloy"]["image"]


def test_grafana_service_exists():
    """docker-compose.yml has Grafana service."""
    compose = _load_compose()
    assert "grafana" in compose["services"]
    assert "grafana/grafana:12.4.0" in compose["services"]["grafana"]["image"]


def test_alloy_config_exists():
    """alloy/config.alloy HCL file exists and references Loki endpoint."""
    alloy_path = Path(__file__).resolve().parents[2] / "alloy" / "config.alloy"
    assert alloy_path.exists(), f"alloy/config.alloy not found at {alloy_path}"
    content = alloy_path.read_text()
    assert "loki.source.docker" in content
    assert "http://loki:3100/loki/api/v1/push" in content


def test_loki_config_exists():
    """data/loki/loki-config.yaml exists with auth disabled."""
    loki_path = Path(__file__).resolve().parents[2] / "data" / "loki" / "loki-config.yaml"
    assert loki_path.exists()
    content = loki_path.read_text()
    assert "auth_enabled: false" in content


def test_grafana_loki_datasource():
    """Grafana provisioning has Loki datasource auto-configured."""
    ds_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "grafana"
        / "provisioning"
        / "datasources"
        / "loki.yaml"
    )
    assert ds_path.exists()
    content = ds_path.read_text()
    assert "type: loki" in content
    assert "http://loki:3100" in content


# ---------------------------------------------------------------------------
# CICD-01, CICD-02: GitHub Actions CI workflow
# ---------------------------------------------------------------------------


def test_ci_workflow_exists():
    """GitHub Actions CI workflow exists with backend and frontend jobs."""
    ci_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists(), f"CI workflow not found at {ci_path}"
    content = ci_path.read_text()
    ci = yaml.safe_load(content)
    assert "backend" in ci["jobs"]
    assert "frontend" in ci["jobs"]


def test_ci_backend_runs_pytest():
    """Backend CI job runs pytest."""
    ci_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"
    content = ci_path.read_text()
    assert "pytest" in content


def test_ci_docker_build_job():
    """CI has docker-build job that pushes to GHCR on main."""
    ci_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"
    content = ci_path.read_text()
    ci = yaml.safe_load(content)
    assert "docker-build" in ci["jobs"]
    assert "ghcr.io" in content


def test_typography_uses_inter():
    """widget/app/layout.tsx uses Inter font, not Geist Sans."""
    layout_path = Path(__file__).resolve().parents[2] / "widget" / "app" / "layout.tsx"
    assert layout_path.exists()
    content = layout_path.read_text()
    assert "Inter" in content, "layout.tsx must import Inter font"
    assert 'variable: "--font-sans"' in content or "variable: '--font-sans'" in content


def test_widget_type_check_script():
    """widget/package.json has type-check script."""
    pkg_path = Path(__file__).resolve().parents[2] / "widget" / "package.json"
    content = pkg_path.read_text()
    pkg = json.loads(content)
    assert "type-check" in pkg.get("scripts", {}), "widget/package.json missing type-check script"
