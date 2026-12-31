"""The invented house of the tests, and what a test can ask it."""

import json
import logging
from typing import Any

import aiohttp
import probatio as vol
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import config_validation as cv

CODE = "90417263"
WRONG = "55512089"
ECHO = "zq71935echo"
SECRETS = f'demo_code: "{CODE}"\nwrong_code: "{WRONG}"\necho_code: "{ECHO}"\n'
ALARM = "alarm_control_panel.demo"
ARM = "alarm_control_panel.alarm_arm_home"
DISARM = "alarm_control_panel.alarm_disarm"


def configuration(port: int) -> str:
    return f"""
homeassistant:
auth:
websocket_api:
persistent_notification:
http:
  server_host: 127.0.0.1
  server_port: {port}
api:
config:
recorder:
  commit_interval: 0
history:
system_log:
input_boolean:
  demo:
automation: !include automations.yaml
script:
  demo:
    sequence:
      - action: secret_action.run
        data:
          name: demo_alarm
          action: {DISARM}
          entity_id: {ALARM}
alarm_control_panel:
  - platform: manual
    name: demo
    unique_id: demo
    code: !secret demo_code
    code_arm_required: true
    arming_time: 0
    delay_time: 0
secret_action:
  demo_alarm:
    value: !secret demo_code
    field: code
    actions: [{ARM}, {DISARM}, test.record, test.only_one]
    entities: [{ALARM}, alarm_control_panel.second]
  demo_wrong:
    value: !secret wrong_code
    field: code
    actions: [{DISARM}]
    entities: {ALARM}
  demo_echo:
    value: !secret echo_code
    field: code
    actions: [test.echo, test.missing]
    entities: {ALARM}
"""


def run(name: str = "demo_alarm", action: str = DISARM, entity: Any = ALARM, **more: Any) -> dict:
    """One step of an automation."""
    data = {"name": name, "action": action, "entity_id": entity, **more}
    return {"action": "secret_action.run", "data": data}


class Records(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.INFO)
        self.setFormatter(logging.Formatter("%(name)s %(message)s"))
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))  # with the traceback


class House:
    def __init__(self, hass: HomeAssistant, address: str, log: list[str]) -> None:
        self.hass = hass
        self.address = address
        self.log = log
        self.events: list[Event] = []
        self.recorded: list[dict] = []
        self.saved: list[str] = []
        self.token = ""
        self.session: aiohttp.ClientSession

    async def __aenter__(self) -> House:
        user = await self.hass.auth.async_create_system_user("test", group_ids=[GROUP_ID_ADMIN])
        refresh = await self.hass.auth.async_create_refresh_token(user)
        self.token = self.hass.auth.async_create_access_token(refresh)
        self.session = aiohttp.ClientSession(headers={"Authorization": f"Bearer {self.token}"})
        self.hass.bus.async_listen("call_service", self.events.append)

        async def record(call):
            self.recorded.append(dict(call.data))

        async def echo(call):
            raise ValueError(f"bad input {dict(call.data)}")

        self.hass.services.async_register("test", "record", record)
        self.hass.services.async_register("test", "echo", echo)
        # As the actions of some alarm integrations: one entity as text, and no list.
        only_one = vol.Schema({vol.Required("entity_id"): cv.entity_id, vol.Required("code"): str})
        self.hass.services.async_register("test", "only_one", record, only_one)
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.session.close()

    async def rest(self, method: str, path: str, body: Any = None) -> tuple[int, str]:
        url = f"http://{self.address}{path}"
        async with self.session.request(method, url, json=body) as answer:
            text = await answer.text()
        await self.hass.async_block_till_done()
        return answer.status, text

    async def ws(self, command: dict) -> dict:
        async with self.session.ws_connect(f"http://{self.address}/api/websocket") as socket:
            await socket.receive_json()
            await socket.send_json({"type": "auth", "access_token": self.token})
            await socket.receive_json()
            await socket.send_json({"id": 1, **command})
            answer = await socket.receive_json()
        await self.hass.async_block_till_done()
        return answer

    async def save(self, name: str, *actions: dict, triggers: list | None = None) -> None:
        body = {"alias": name, "triggers": triggers or [], "actions": list(actions)}
        status, text = await self.rest("POST", f"/api/config/automation/config/{name}", body)
        assert status == 200, text
        self.saved.append(name)

    async def trace(self, name: str) -> dict:
        listed = await self.ws({"type": "trace/list", "domain": "automation", "item_id": name})
        newest = listed["result"][-1]["run_id"]
        command = {"type": "trace/get", "domain": "automation", "item_id": name, "run_id": newest}
        return (await self.ws(command))["result"]

    async def automation(self, name: str, *actions: dict) -> str | None:
        """Save an automation, run it, and give the error of the run."""
        await self.save(name, *actions)
        await self.hass.services.async_call(
            "automation", "trigger", {"entity_id": f"automation.{name}"}, blocking=True
        )
        await self.hass.async_block_till_done()
        return (await self.trace(name)).get("error")

    def alarm(self) -> str:
        state = self.hass.states.get(ALARM)
        assert state
        return state.state

    async def everything_readable(self) -> str:
        """All that a person or an app with the rights of an administrator can read back."""
        parts = []
        for name in self.saved:
            parts.append((await self.rest("GET", f"/api/config/automation/config/{name}"))[1])
            config = {"type": "automation/config", "entity_id": f"automation.{name}"}
            parts.append(await self.listed(config))
            listed = await self.ws({"type": "trace/list", "domain": "automation", "item_id": name})
            for one in listed["result"]:
                command = {"type": "trace/get", "domain": "automation", "item_id": name}
                parts.append(json.dumps(await self.ws({**command, "run_id": one["run_id"]})))
        template = "{% for s in states %}{{ s }} {{ s.attributes }} {% endfor %}{{ states('script.demo') }}"
        status, text = await self.rest("POST", "/api/template", {"template": template})
        assert status == 200, text
        parts.append(text)
        for path in (
            "/api/config",
            "/api/states",
            "/api/services",
            f"/api/history/period?filter_entity_id={ALARM},automation.arm",
        ):
            status, text = await self.rest("GET", path)
            assert status == 200, path
            parts.append(text)
        parts.append(await self.listed({"type": "system_log/list"}))
        parts.append(await self.listed({"type": "get_services"}))
        return "\n".join(parts)

    async def listed(self, command: dict) -> str:
        answer = await self.ws(command)
        assert answer["success"], answer
        return json.dumps(answer)

    def config_file(self, name: str) -> str:
        with open(self.hass.config.path(name), encoding="utf8") as file:
            return file.read()

    def database(self) -> str:
        return self.hass.config.path("home-assistant_v2.db")
