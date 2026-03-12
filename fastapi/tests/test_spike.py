import pytest


@pytest.mark.asyncio
async def test_spike_dashboard_returns_200(client):
    response = await client.get("/spike/dashboard")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_spike_dashboard_returns_html(client):
    response = await client.get("/spike/dashboard")
    content_type = response.headers.get("content-type", "")
    assert "text/html" in content_type


@pytest.mark.asyncio
async def test_spike_html_contains_listener(client):
    response = await client.get("/spike/dashboard")
    assert "appContext" in response.text


@pytest.mark.asyncio
async def test_spike_html_contains_fetch_info(client):
    response = await client.get("/spike/dashboard")
    assert "chatwoot-dashboard-app:fetch-info" in response.text


@pytest.mark.asyncio
async def test_spike_html_contains_viewport_css(client):
    response = await client.get("/spike/dashboard")
    assert "100vh" in response.text
