"""The action `secret_action.run` in the real Home Assistant. The order of the tests matters."""

import asyncio
import json
import sqlite3
import traceback
from contextlib import closing

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.translation import async_get_translations
from house import ALARM, ARM, CODE, ECHO, WRONG, House, run

PERSON = "A person cannot call this action. Use it in an automation."
NO_NAME = "There is no value with this name."
NOT_ACTION = "This value is not for this action."
NOT_ENTITY = "This value is not for this entity."
NOT_DATA = "The data must not have the field of the value or a target."


async def test_the_house_has_what_the_tests_need(house: House):
    needed = {"secret_action", "alarm_control_panel", "automation", "script", "trace", "recorder"}
    assert needed <= house.hass.config.components
    assert house.alarm() == "disarmed"


async def test_a_saved_automation_arms_and_disarms(house: House):
    assert await house.automation("arm", run(action=ARM)) is None
    assert house.alarm() == "armed_home"
    assert await house.automation("disarm", run()) is None
    assert house.alarm() == "disarmed"


async def test_more_data_goes_to_the_action(house: House):
    step = run(action="test.record", entity=[ALARM], data={"note": "demo"})
    assert await house.automation("more", step) is None
    assert house.recorded[-1] == {"note": "demo", "code": CODE, "entity_id": ALARM}


async def test_one_entity_goes_out_as_text_and_more_as_a_list(house: House):
    """An action that takes only one entity refuses a list, and then the alarm does not change."""
    for number, entity in enumerate((ALARM, [ALARM])):
        assert (
            await house.automation(f"one_{number}", run(action="test.only_one", entity=entity))
            is None
        )
        assert house.recorded[-1] == {"code": CODE, "entity_id": ALARM}
    both = [ALARM, "alarm_control_panel.second"]
    assert await house.automation("both", run(action="test.record", entity=both)) is None
    assert house.recorded[-1] == {"code": CODE, "entity_id": both}


async def refused(house: House, name: str, step: dict, sentence: str) -> None:
    await house.automation("arm", run(action=ARM))
    before = len(house.recorded)
    assert await house.automation(name, step) == sentence
    assert house.alarm() == "armed_home"
    assert len(house.recorded) == before


async def test_an_unknown_name_is_refused(house: House):
    await refused(house, "no_name", run("nope"), NO_NAME)


async def test_an_action_that_is_not_listed_is_refused(house: House):
    await refused(house, "not_action", run(action="persistent_notification.create"), NOT_ACTION)


async def test_an_entity_that_is_not_listed_is_refused(house: House):
    await refused(house, "not_entity", run(entity="alarm_control_panel.other"), NOT_ENTITY)
    both = run(entity=[ALARM, "alarm_control_panel.other"])
    await refused(house, "not_entity_too", both, NOT_ENTITY)


async def test_an_empty_list_of_entities_is_an_error(house: House):
    """Home Assistant itself does nothing then, and says nothing."""
    await house.automation("arm", run(action=ARM))
    error = await house.automation("empty", run(entity_id=[]))
    assert error is not None
    assert "entity_id" in error
    assert house.alarm() == "armed_home"


async def test_data_cannot_replace_the_value_or_the_target(house: House):
    """A target in `data` would reach entities that the settings do not list."""
    for field in ("code", "entity_id", "device_id", "area_id", "floor_id", "label_id"):
        await refused(house, f"data_{field}", run(data={field: "demo"}), NOT_DATA)


async def test_an_error_of_the_action_is_only_its_type(house: House):
    await house.automation("arm", run(action=ARM))
    error = await house.automation("wrong", run("demo_wrong"))
    assert error == "The action failed: ServiceValidationError."
    assert house.alarm() == "armed_home"
    # This action repeats the value in its own error, and that error stays inside.
    error = await house.automation("echo", run("demo_echo", "test.echo"))
    assert error == "The action failed: ValueError."
    error = await house.automation("missing", run("demo_echo", "test.missing"))
    assert error == "The action failed: ServiceNotFound."


async def test_the_error_of_the_action_does_not_travel_with_the_new_one(house: House):
    """A caller can log the complete error, with each error before it."""
    data = run("demo_echo", "test.echo")["data"]
    with pytest.raises(ServiceValidationError) as refused:
        await house.hass.services.async_call("secret_action", "run", data, blocking=True)
    assert ECHO not in "".join(traceback.format_exception(refused.value))
    # A call that nothing waits for: Home Assistant itself writes the traceback to its log.
    await house.hass.services.async_call("secret_action", "run", data, blocking=False)
    await house.hass.async_block_till_done()
    log = "\n".join(house.log)
    assert "Error executing service: <ServiceCall secret_action.run" in log
    assert ECHO not in log


async def test_a_direct_rest_call_of_an_administrator_is_refused(house: House):
    await house.automation("arm", run(action=ARM))
    status, text = await house.rest("POST", "/api/services/secret_action/run", run()["data"])
    assert status == 400
    assert json.loads(text)["message"] == PERSON
    assert house.alarm() == "armed_home"


async def test_a_direct_websocket_call_and_a_run_of_steps_are_refused(house: House):
    call = {"type": "call_service", "domain": "secret_action", "service": "run"}
    answer = await house.ws({**call, "service_data": run()["data"]})
    assert answer["success"] is False
    assert answer["error"]["message"] == f"Validation error: {PERSON}"
    # "Run actions" in an editor of Home Assistant runs the steps as the person.
    answer = await house.ws({"type": "execute_script", "sequence": [run()]})
    assert answer["success"] is False
    assert house.alarm() == "armed_home"


async def test_a_script_that_a_person_starts_is_refused(house: House):
    status, _ = await house.rest("POST", "/api/services/script/demo", {})
    assert status == 400
    assert house.alarm() == "armed_home"


async def test_a_script_that_an_automation_starts_works(house: House):
    assert await house.automation("by_script", {"action": "script.demo"}) is None
    assert house.alarm() == "disarmed"


async def test_an_automation_that_a_person_started_with_a_helper_works(house: House):
    """The automation makes its own context. It has no user, also if a person was the cause."""
    await house.automation("arm", run(action=ARM))
    trigger = {"trigger": "state", "entity_id": "input_boolean.demo", "to": "on"}
    await house.save("by_helper", run(), triggers=[trigger])
    house.events.clear()
    status, _ = await house.rest(
        "POST", "/api/services/input_boolean/turn_on", {"entity_id": "input_boolean.demo"}
    )
    assert status == 200
    for _ in range(100):
        if house.alarm() == "disarmed":
            break
        await asyncio.sleep(0.05)
    assert house.alarm() == "disarmed"
    users = {event.data["domain"]: event.context.user_id for event in house.events}
    assert users["input_boolean"] is not None
    assert users["secret_action"] is None


async def test_the_editor_gets_a_name_and_a_description_for_each_field(house: House):
    _, text = await house.rest("GET", "/api/services")
    domain = next(one for one in json.loads(text) if one["domain"] == "secret_action")
    fields = domain["services"]["run"]["fields"]
    assert set(fields) == {"name", "action", "entity_id", "data"}
    words = await async_get_translations(house.hass, "en", "services", ["secret_action"])
    for key in ("name", "description", *(f"fields.{one}.name" for one in fields)):
        assert words[f"component.secret_action.services.run.{key}"]
    for one in fields:
        assert words[f"component.secret_action.services.run.fields.{one}.description"]


async def test_the_value_cannot_be_read_back(house: House):
    everything = await house.everything_readable()
    everything += house.config_file("automations.yaml")
    log = "\n".join(house.log)
    everything += log
    # Each part holds what the test is about, so an empty answer cannot pass.
    assert "demo_alarm" in everything
    assert "armed_home" in everything
    assert "The action failed: ValueError." in log
    for code in (CODE, WRONG, ECHO):
        assert code not in everything


async def test_the_record_of_home_assistant_keeps_the_inner_call(house: House):
    """A limit, not a wish: see "Limits" in README.md. It is the same for a code as plain text."""
    await get_instance(house.hass).async_block_till_done()
    query = (
        "SELECT t.event_type, d.shared_data FROM events e"
        " JOIN event_types t USING (event_type_id) JOIN event_data d USING (data_id)"
    )
    with closing(sqlite3.connect(house.database())) as database:
        rows = database.execute(query).fetchall()
        states = database.execute("SELECT shared_attrs FROM state_attributes").fetchall()
    with_code = {(kind, json.loads(data)["domain"]) for kind, data in rows if CODE in data}
    assert with_code == {("call_service", "alarm_control_panel"), ("call_service", "test")}
    assert not any(CODE in attributes for (attributes,) in states)
