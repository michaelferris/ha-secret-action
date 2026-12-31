"""The action `secret_action.run`: it runs a different action with a stored value in one field.

An automation then has only the name of the value. See README.md in the repository.
"""

import logging

import probatio as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

DOMAIN = "secret_action"
_LOGGER = logging.getLogger(__name__)
NOT_CORRECT = "The settings of secret_action are not correct"

# An empty list would do nothing, and nobody would hear that the alarm did not change.
ENTITIES = vol.All(cv.entity_ids, vol.Length(min=1))
ONE_VALUE_FIELDS = ("value", "field", "actions", "entities")
ONE_VALUE = vol.Schema(
    {
        # A number is a mistake: YAML reads 0123 without quotation marks as 83.
        vol.Required("value"): str,
        vol.Required("field"): cv.string,
        vol.Required("actions"): vol.All(cv.ensure_list, [cv.service]),
        vol.Required("entities"): ENTITIES,
    }
)
SETTINGS = vol.Schema({cv.slug: ONE_VALUE})
# The settings are checked in async_setup. A mistake that Home Assistant finds goes to its log
# with the text at that place, and that text can be the value.
CONFIG_SCHEMA = vol.Schema({DOMAIN: cv.match_all}, extra=vol.ALLOW_EXTRA)
# Not "secret": a tool that hides secrets can hide a field with that name, and here it is only a name.
CALL_SCHEMA = vol.Schema(
    {
        vol.Required("name"): cv.slug,
        vol.Required("action"): cv.service,
        vol.Required("entity_id"): ENTITIES,
        vol.Optional("data", default=dict): dict,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    try:
        values = SETTINGS(config[DOMAIN])
    except vol.Invalid as error:
        fields = [str(part) for part in error.path if str(part) in ONE_VALUE_FIELDS]
        _LOGGER.error("%s. Look at: %s", NOT_CORRECT, ", ".join(fields) or "the structure")
        return False

    async def run(call: ServiceCall) -> None:
        # A person, an app or a token has a user. An automation makes a context without one.
        if call.context.user_id is not None:
            raise ServiceValidationError(
                "A person cannot call this action. Use it in an automation."
            )
        one = values.get(call.data["name"])
        if one is None:
            raise ServiceValidationError("There is no value with this name.")
        action, entities, data = call.data["action"], call.data["entity_id"], call.data["data"]
        if action not in one["actions"]:
            raise ServiceValidationError("This value is not for this action.")
        if not set(entities) <= set(one["entities"]):
            raise ServiceValidationError("This value is not for this entity.")
        # An area, a device or a label in the data would reach entities that are not listed.
        if {one["field"], *cv.TARGET_ID_KEYS} & set(data):
            raise ServiceValidationError(
                "The data must not have the field of the value or a target."
            )
        domain, service = action.split(".", 1)
        # Some actions take only one entity as text, and refuse a list with one entity in it.
        target = entities[0] if len(entities) == 1 else entities
        inner = {**data, one["field"]: one["value"], "entity_id": target}
        try:
            await hass.services.async_call(
                domain, service, inner, blocking=True, context=call.context
            )
        except Exception as error:
            # The text of the error can repeat the value, so only its type leaves.
            raise ServiceValidationError(f"The action failed: {type(error).__name__}.") from None

    hass.services.async_register(DOMAIN, "run", run, CALL_SCHEMA)
    return True
