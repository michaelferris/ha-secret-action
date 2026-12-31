# 0001. An action puts the value in

Date: 2026-12-30
Status: Accepted

## Context

An automation that arms or disarms an alarm has the code as plain text. The editor of Home Assistant does not support `!secret` in an automation, and a trace shows the code.

## Decision

One action, `secret_action.run`, runs a different action and puts a stored value in one of its fields.

- The value comes from the YAML settings, so it can use `!secret`.
- Each value works only for the actions and entities that its settings name. `data` cannot have the field of the value, or an entity, a device, an area, a floor or a label.
- A call with a user is refused. A person, an app and a token have a user. An automation makes its own context with no user, also if a person started it.
- An error of the inner action gives only its type.
- The integration checks its own settings. If Home Assistant finds a mistake, its log has the text at that place, and that text can be the value.
- The field for the name is `name` and not `secret`, because a tool that hides secrets can hide a field with that name.

## Not chosen

- **A template function that gives the value.** A trace shows the result of each template.
- **An action that answers with the value.** The automation then has it in a variable, and the trace shows that too.
- **The default code of an alarm in Home Assistant.** Each app that can control the alarm then disarms it without a code.
- **A connection to a secrets manager.** It is one more system with a key of its own, for one value.

## Consequences

"Limits" in the README has them. The most important one: the automations of the alarm depend on this code, so each new version of Home Assistant is tested.
