# Automations

Automations are files, written as for Home Assistant: `automations.yaml`, `scripts.yaml` and `blueprints/`, in the folder of the house. Lava reads them when it starts. The interface shows them and turns them on and off, but does not edit them.

## An example

These use the pretend desk of [Modules](modules.md#try-the-example). In `automations.yaml`:

```yaml
- id: lamp_at_sunset
  alias: Lamp at sunset
  triggers:
    - trigger: state
      entity_id: sun.sun
      to: below_horizon
  conditions:
    - condition: time
      before: "23:00:00"
  actions:
    - action: light.turn_on
      target:
        entity_id: light.desk

- id: hello
  alias: Hello
  mode: restart
  triggers:
    - trigger: event
      event_type: desk_hello
  actions:
    - action: light.turn_on
      target:
        entity_id: light.desk
    - action: persistent_notification.create
      data:
        title: Hello
        message: "It is {{ states('sensor.desk_temperature') }} °C at the desk."
    - delay: "00:00:02"
    - action: light.turn_off
      target:
        entity_id: light.desk

- id: too_warm
  alias: Too warm
  triggers:
    - trigger: template
      value_template: "{{ states('sensor.desk_temperature') | float(0) > 26 }}"
  actions:
    - action: persistent_notification.create
      data:
        message: Open a window.
```

In `scripts.yaml`:

```yaml
evening:
  alias: Evening
  sequence:
    - action: light.turn_on
      target:
        entity_id: light.desk

good_night:
  alias: Good night
  sequence:
    - action: light.turn_off
      target:
        entity_id: light.desk
```

In the interface, press `Ctrl` `K` (`⌘` `K` on a Mac), type `reload` and choose **Automations**, then do the same with **Scripts**. Then press the button of the desk.

## After a change

Lava reads the two files when it starts, and each time an administrator asks for it: with the commands above, or with the actions `automation.reload`, `script.reload` and `homeassistant.reload_all`, as in Home Assistant.

- An automation that did not change goes on with what it was doing. One that changed, or that left the file, stops.
- When the file is not valid YAML, nothing changes, and the interface gives the line of the mistake.
- After a change to a blueprint, reload the automations.

## What is there

| | |
|---|---|
| Triggers | `state`, `event`, `time` at a fixed time, `template`, `homeassistant` |
| Conditions | `state`, `numeric_state`, `time`, `zone`, `template`, `trigger`, `and`, `or`, `not` |
| Actions | an action of a device, `event`, `delay`, `wait_template`, `wait_for_trigger`, `variables`, `if`, `choose`, `repeat`, `sequence`, `stop`, a condition |
| Modes | `single`, `restart`, `queued`, `parallel` |

Blueprints go in `blueprints/automation/`, and an automation names one with `use_blueprint`.

## What is not

Some things of Home Assistant are missing, such as the trigger `numeric_state`, the option `for` of the trigger `state`, and `parallel` as an action. A template does the work of `numeric_state`, as in the example.

Lava never skips a part that it does not know. It leaves out the whole automation, and says why in its log and in the notifications of the interface:

```text
lava: Too warm: the trigger 'numeric_state' is not available on this server
```

## When Lava restarts

What runs when Lava stops, such as an automation in the middle of a `delay`, does not go on afterwards, as in Home Assistant. At the next start, a notification of the interface and the log name what was interrupted: a lamp that it had to turn off may still be on. A `time` trigger whose moment came while Lava was stopped does not run, and is not named.

## Templates

Templates are written as in Home Assistant, and 354 of them were compared with it. `POST /api/template` gives the result of one, as in Home Assistant. A few rare functions are missing, and the error names them.
