"""Infrastructure-as-code tests.

Parses config files directly to verify critical routing and infrastructure
configuration without requiring a running stack. Catches configuration drift
early in CI.
"""
from pathlib import Path


def test_nginx_webhook_location():
    """nginx.conf contains a location block for /api/v1/webhooks/ proxying to fastapi_app."""
    nginx_conf_path = Path(__file__).resolve().parents[2] / "nginx" / "nginx.conf"
    assert nginx_conf_path.exists(), f"nginx.conf not found at {nginx_conf_path}"

    content = nginx_conf_path.read_text()

    assert "location /api/v1/webhooks/" in content, (
        "nginx.conf is missing the /api/v1/webhooks/ location block. "
        "Webhook POSTs will fall through to Chatwoot Rails instead of FastAPI."
    )
    assert "proxy_pass http://fastapi_app" in content, (
        "nginx.conf /api/v1/webhooks/ block must proxy_pass to http://fastapi_app"
    )
