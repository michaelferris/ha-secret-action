"""Start the real Home Assistant one time per module, on 127.0.0.1, with invented codes."""

import logging
import socket
from pathlib import Path

import pytest_asyncio
from homeassistant import bootstrap, config_entries, core, core_config, loader
from homeassistant import config as ha_config
from homeassistant.helpers import recorder as recorder_helper
from homeassistant.setup import async_setup_component
from house import CODE, ECHO, SECRETS, WRONG, House, Records, configuration

COMPONENTS = Path(__file__).parent.parent / "custom_components"


@pytest_asyncio.fixture(scope="module")
async def house(tmp_path_factory):
    directory = tmp_path_factory.mktemp("house")
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    (directory / "custom_components").symlink_to(COMPONENTS)
    (directory / "configuration.yaml").write_text(configuration(port))
    (directory / "secrets.yaml").write_text(SECRETS)
    (directory / "automations.yaml").write_text("[]")

    records = Records()
    root = logging.getLogger()
    level = root.level
    root.addHandler(records)
    root.setLevel(logging.INFO)

    hass = core.HomeAssistant(str(directory))
    # Install nothing at run time: each package comes from uv.lock.
    hass.config.skip_pip = True
    loader.async_setup(hass)
    config = await ha_config.async_hass_config_yaml(hass)
    hass.config_entries = config_entries.ConfigEntries(hass, config)
    await bootstrap.async_load_base_functionality(hass)
    recorder_helper.async_initialize_recorder(hass)
    await core_config.async_process_ha_core_config(hass, config["homeassistant"] or {})
    # Only these parts, and not the default ones: they need packages that Home Assistant
    # installs at run time.
    for domain in dict.fromkeys(key.split()[0] for key in config):
        assert await async_setup_component(hass, domain, config), domain
    await hass.async_start()
    async with House(hass, f"127.0.0.1:{port}", records.lines) as running:
        yield running
    await hass.async_stop(force=True)
    root.removeHandler(records)
    root.setLevel(level)

    # What Home Assistant wrote, also when it stopped, such as the traces and the registries.
    for path in directory.rglob("*"):
        if path.is_file() and path.name != "secrets.yaml" and "custom_components" not in path.parts:
            content = path.read_bytes()
            if not path.name.startswith("home-assistant_v2.db"):  # see the test of the record
                for code in (CODE, WRONG, ECHO):
                    assert code.encode() not in content, path.name
