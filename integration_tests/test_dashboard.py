"""Verify that the frontend receives the bundled module."""

from pathlib import Path

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL, UrlManager
from homeassistant.loader import async_get_integration
from homeassistant.setup import async_setup_component

from custom_components.elco_aerotop.const import DOMAIN
from custom_components.elco_aerotop.dashboard import CARD_FILE, CARD_URL, async_register_card


async def test_registered_module_is_served(hass, hass_client):
    assert await async_setup_component(hass, "http", {})
    hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *_: None, [])
    await async_register_card(hass, "frontend")
    integration = await async_get_integration(hass, DOMAIN)
    url = f"{CARD_URL}?v={integration.version}"
    assert url in hass.data[DATA_EXTRA_MODULE_URL].urls
    client = await hass_client()
    response = await client.get(url)
    assert response.status == 200
    asset = Path(__file__).parents[1] / "custom_components" / DOMAIN / "frontend" / CARD_FILE
    assert await response.read() == asset.read_bytes()
