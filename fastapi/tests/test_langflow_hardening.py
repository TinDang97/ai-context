"""Infrastructure-as-code tests for Langflow hardening configuration.

These tests verify that the Langflow hardening decisions are correctly
reflected in docker-compose.yml, langflow.env.example, and nginx/nginx.conf.
They catch configuration drift without needing a running stack.

Project root is resolved from: fastapi/tests/ -> fastapi/ -> project root
"""

from pathlib import Path
from packaging.version import Version

import yaml

PROJECT_ROOT = Path(__file__).parent.parent.parent


def _load_compose() -> dict:
    """Load and parse docker-compose.yml from project root."""
    compose_path = PROJECT_ROOT / "docker-compose.yml"
    with compose_path.open() as f:
        return yaml.safe_load(f)


def _read_langflow_env_example() -> str:
    """Read langflow.env.example as raw text."""
    env_path = PROJECT_ROOT / "langflow.env.example"
    return env_path.read_text()


def _read_nginx_conf() -> str:
    """Read nginx/nginx.conf as raw text."""
    nginx_path = PROJECT_ROOT / "nginx" / "nginx.conf"
    return nginx_path.read_text()


# ─────────────────────────────────────────────────────────────────────────────
# Port isolation tests
# ─────────────────────────────────────────────────────────────────────────────


def test_langflow_has_no_exposed_ports():
    """Langflow container must not expose any ports to the host."""
    compose = _load_compose()
    langflow_service = compose["services"]["langflow"]
    assert "ports" not in langflow_service, (
        "Langflow service must not have a 'ports' key — "
        "it should only be reachable via the internal Docker network"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Network isolation tests
# ─────────────────────────────────────────────────────────────────────────────


def test_langflow_only_on_internal_network():
    """Langflow must only be on the 'internal' network, not 'proxy'."""
    compose = _load_compose()
    langflow_service = compose["services"]["langflow"]
    networks = langflow_service.get("networks", [])

    # networks can be a list or dict in docker-compose syntax
    if isinstance(networks, dict):
        network_names = list(networks.keys())
    else:
        network_names = list(networks)

    assert "internal" in network_names, (
        "Langflow must be on the 'internal' network to be reachable by FastAPI"
    )
    assert "proxy" not in network_names, (
        "Langflow must NOT be on the 'proxy' network — "
        "it should not be accessible from the Nginx gateway"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Auth configuration tests
# ─────────────────────────────────────────────────────────────────────────────


def test_langflow_auto_login_disabled():
    """LANGFLOW_AUTO_LOGIN must be set to False in langflow.env.example."""
    env_content = _read_langflow_env_example()
    assert "LANGFLOW_AUTO_LOGIN=False" in env_content, (
        "langflow.env.example must contain LANGFLOW_AUTO_LOGIN=False "
        "to prevent unauthenticated access to the Langflow UI"
    )


def test_langflow_uses_postgresql_backend():
    """LANGFLOW_DATABASE_URL must use postgresql:// (not sqlite) in langflow.env.example."""
    env_content = _read_langflow_env_example()
    # Find the DATABASE_URL line and verify it starts with postgresql://
    for line in env_content.splitlines():
        if line.startswith("LANGFLOW_DATABASE_URL="):
            url = line.split("=", 1)[1]
            assert url.startswith("postgresql://"), (
                f"LANGFLOW_DATABASE_URL must use postgresql:// backend, got: {url}"
            )
            return
    raise AssertionError(
        "LANGFLOW_DATABASE_URL not found in langflow.env.example"
    )


def test_langflow_secret_key_configured():
    """LANGFLOW_SECRET_KEY must be present in langflow.env.example."""
    env_content = _read_langflow_env_example()
    has_secret_key = any(
        line.startswith("LANGFLOW_SECRET_KEY=")
        for line in env_content.splitlines()
    )
    assert has_secret_key, (
        "langflow.env.example must contain LANGFLOW_SECRET_KEY "
        "for JWT token signing"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Image version (CVE-2025-3248) tests
# ─────────────────────────────────────────────────────────────────────────────


def test_langflow_image_version_patched():
    """Langflow image version must be >= 1.3.0 (CVE-2025-3248 patch boundary)."""
    compose = _load_compose()
    langflow_service = compose["services"]["langflow"]
    image = langflow_service.get("image", "")

    assert "langflowai/langflow:" in image, (
        f"Expected langflowai/langflow image, got: {image}"
    )

    tag = image.split(":")[-1]
    # Handle tags like "1.8.0" or "1.8.0-rc1"
    # Extract numeric version prefix for packaging.version comparison
    version_str = tag.split("-")[0]
    current_version = Version(version_str)
    minimum_version = Version("1.3.0")

    assert current_version >= minimum_version, (
        f"Langflow image version {tag} is below 1.3.0 — "
        f"CVE-2025-3248 (RCE via code execution) is unpatched. "
        f"Update to >= 1.3.0 immediately."
    )


# ─────────────────────────────────────────────────────────────────────────────
# Nginx routing tests
# ─────────────────────────────────────────────────────────────────────────────


def test_nginx_does_not_route_to_langflow():
    """nginx/nginx.conf must not contain any route to Langflow."""
    nginx_conf = _read_nginx_conf()
    assert "langflow" not in nginx_conf.lower(), (
        "nginx.conf must not contain any reference to 'langflow' — "
        "Langflow must only be accessible via the internal Docker network, "
        "never through the public Nginx gateway"
    )


# ─────────────────────────────────────────────────────────────────────────────
# Chatwoot / Sidekiq version parity tests
# ─────────────────────────────────────────────────────────────────────────────


def test_chatwoot_sidekiq_image_version_parity():
    """chatwoot and chatwoot-sidekiq services in docker-compose.yml must use identical image tags.

    Running different Chatwoot versions between the web and sidekiq services
    causes job schema mismatches and silent data corruption.
    """
    compose = _load_compose()
    services = compose.get("services", {})

    chatwoot_image = services.get("chatwoot", {}).get("image", "")
    sidekiq_image = services.get("chatwoot-sidekiq", {}).get("image", "")

    assert chatwoot_image, "chatwoot service must have an 'image' key in docker-compose.yml"
    assert sidekiq_image, "chatwoot-sidekiq service must have an 'image' key in docker-compose.yml"

    assert chatwoot_image == sidekiq_image, (
        f"chatwoot and chatwoot-sidekiq must use identical image tags to avoid "
        f"job schema mismatches. Got: chatwoot='{chatwoot_image}', "
        f"chatwoot-sidekiq='{sidekiq_image}'"
    )
