"""A mistake in the settings. Home Assistant would write the value at the wrong place to its log."""

import logging
from pathlib import Path

import pytest
from homeassistant import bootstrap, config_entries, core, core_config, loader
from homeassistant import config as ha_config
from homeassistant.setup import async_setup_component
from house import CODE, Records

NOT_CORRECT = "The settings of secret_action are not correct"
COMPONENTS = Path(__file__).parent.parent / "custom_components"

REST = "field: code\n    actions: [a.b]\n    entities: a.b"


@pytest.mark.parametrize(
    "settings",
    [
        "demo:\n    value: x\n    field: code\n    actions: [a.b]\n    entities: !secret c",
        "demo:\n    value: x\n    field: code\n    actions: !secret c\n    entities: a.b",
        "demo: !secret c",
        f"demo:\n    value: [!secret c]\n    {REST}",
        f"demo:\n    valeu: !secret c\n    {REST}",
        "!secret c",
        f"demo:\n    value: 0123\n    {REST}",
        "demo:\n    value: x\n    field: code\n    actions: [a.b]\n    entities: []",
    ],
)
async def test_a_mistake_does_not_put_the_value_in_the_log(tmp_path, settings):
    (tmp_path / "custom_components").symlink_to(COMPONENTS)
    (tmp_path / "configuration.yaml").write_text(f"homeassistant:\nsecret_action:\n  {settings}\n")
    (tmp_path / "secrets.yaml").write_text(f'c: "{CODE}"\n')
    records = Records()
    logging.getLogger().addHandler(records)
    hass = core.HomeAssistant(str(tmp_path))
    try:
        hass.config.skip_pip = True
        loader.async_setup(hass)
        config = await ha_config.async_hass_config_yaml(hass)
        hass.config_entries = config_entries.ConfigEntries(hass, config)
        await bootstrap.async_load_base_functionality(hass)
        await core_config.async_process_ha_core_config(hass, {})
        assert not await async_setup_component(hass, "secret_action", config)
        await hass.async_block_till_done()
        assert not hass.services.has_service("secret_action", "run")
    finally:
        await hass.async_stop(force=True)
        logging.getLogger().removeHandler(records)
    log = "\n".join(records.lines)
    assert NOT_CORRECT in log
    assert CODE not in log
