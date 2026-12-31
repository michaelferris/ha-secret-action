# Secret action for Home Assistant

Keep an alarm or lock code out of your automations.

An automation that disarms an alarm usually has the code in it as plain text. Then everyone and everything that can read the automation can read the code: the editor, the trace viewer, a shared YAML snippet, or an AI assistant that helps you with your automations. `!secret` does not help, because the automation editor does not support it.

With this integration, the automation has only a name:

```yaml
action: secret_action.run
data:
  name: house_alarm
  action: alarm_control_panel.alarm_disarm
  entity_id: alarm_control_panel.home
```

The code itself is in `secrets.yaml`. The integration puts it in at the last moment.

## What it does for you

- The code is not in the automation, its trace, a state, a log or an error message.
- Each code works only for the actions and entities that you list. Nobody can send it to a notification to read it.
- A person, an app or a token cannot call the action directly. Only an automation can. So this does not become a way to disarm without the code.

## Install

You need Home Assistant 2026.12 or later.

**With the Home Assistant Marketplace (HACS):** add `https://github.com/michaelferris/ha-secret-action` as a custom repository of the type *Integration*, and download it.

**By hand:** copy the folder `custom_components/secret_action` into the folder `custom_components` beside your `configuration.yaml`.

Restart Home Assistant after you add the settings below.

## Settings

Put the code in `secrets.yaml`. Keep the quotation marks, because YAML reads `0123` without them as a different number:

```yaml
house_alarm_code: "1234"
```

Then add this to `configuration.yaml`:

```yaml
secret_action:
  house_alarm:
    value: !secret house_alarm_code
    field: code
    actions:
      - alarm_control_panel.alarm_arm_home
      - alarm_control_panel.alarm_disarm
    entities:
      - alarm_control_panel.home
```

| Setting | Meaning |
|---|---|
| `house_alarm` | The name that your automations use |
| `value` | The secret value |
| `field` | The field of the action that gets the value. For an alarm or a lock, it is `code` |
| `actions` | The only actions that can get the value |
| `entities` | The only entities that the action can control |

List only actions that control entities, such as the ones of an alarm or a lock. If a setting is not correct, the action does not exist, and the log says which setting to look at. It does not show the value.

## Use

| Field | Meaning |
|---|---|
| `name` | The name from your settings |
| `action` | The action to run |
| `entity_id` | One entity or a list |
| `data` | Optional. Other fields for the action |

**Test it on a demo alarm first.** Add this to `configuration.yaml`, list `alarm_control_panel.demo` in the settings, and restart:

```yaml
alarm_control_panel:
  - platform: manual
    name: demo
    unique_id: demo
    code: !secret house_alarm_code
    arming_time: 0
    delay_time: 0
```

Then change your real automations one at a time. After each one, run it and look at the alarm.

## Limits

Read these before you trust it with your home.

- **It is not a vault.** `secrets.yaml` is plain text, and so is each backup that has it.
- **The history database still gets the code.** Home Assistant records each action that runs, with its data, and keeps it for 10 days if you did not change that. This is the same without this integration. To stop it, add the lines below. The activity page then shows less about the cause of a change.

  ```yaml
  recorder:
    exclude:
      event_types:
        - call_service
  ```

- **Use it in automations, not in scripts.** Some parts of Home Assistant, such as a bridge to a different smart home system, can start a script without a user. They could then disarm with it.
- **A person who can start or write automations can still arm and disarm.** That is true without this integration too.
- **Your automations depend on it.** If an update of Home Assistant breaks it, they do not arm or disarm. The tests of this repository run for each new version of Home Assistant. Look at them before you update.

## Remove it

1. Put the original steps back in your automations, and test each one.
2. Delete `secret_action` from `configuration.yaml`, and the lines in `secrets.yaml` that nothing else uses.
3. Delete the folder `custom_components/secret_action`, and restart Home Assistant.

## Develop

You need [uv](https://docs.astral.sh/uv/). The tests start the real Home Assistant on `127.0.0.1` with an invented code.

```bash
uv sync --locked
uv run pytest --cov
uv run ruff check . && uv run ruff format --check . && uv run pyright
```

[AGENTS.md](AGENTS.md) has the rules for a change, and [docs/decisions](docs/decisions/) has the reasons.
