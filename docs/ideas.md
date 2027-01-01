# Ideas: what a marble can do at home

With this integration, the marble run is no longer a toy in the corner. It is a remote control, a referee, a doorbell
and the start button of a light show. It works with **everything that Home Assistant knows**, whatever the radio:
Zigbee, Wi-Fi, Matter, Z-Wave, Thread, Bluetooth, infrared, or a device in the cloud.

- **A marble triggers something at home:** [light show](#light-show-at-the-finish) · [disco](#thirty-seconds-of-disco) ·
  [Echo in a program](#an-echo-joins-in) · [fanfare](#fanfare-at-the-finish)
- **Your home moves the marble:** [button on the wall](#a-button-starts-a-program) ·
  [doorbell](#the-doorbell-fires-the-cannon) · [laundry](#the-laundry-is-done) · [homework timer](#homework-done)
- **Home Assistant is the referee:** [stopwatch with record](#stopwatch-with-record) · [counter](#signal-counter) ·
  [reaction game](#reaction-game) · [marble lottery](#marble-lottery)
- **Everything together:** [rocket launch](#rocket-launch) · [wait before the next marble](#wait-before-the-next-marble)
  · [good night](#good-night) · [many more ideas](#many-more-ideas)

## Two ways to build it

| | [Programming page](programming.md) | Automation |
|---|---|---|
| For | children, and everybody who likes to try things out | everything that should always work, day and night |
| How | colored blocks in a row | the automation editor of Home Assistant, or YAML |
| Runs | when somebody presses *Start* | always |
| Can use | lights, switches, fans, shutters, scenes, scripts, buttons, sensors and speakers that you share | everything in Home Assistant |

They go well together: A program can start a script, and an automation can start a program.

To use an example from this page, create an automation, choose **Edit in YAML** in its menu and paste it. Replace `1234`
with the characters in the name of your Connect, and the lamps and speakers with your own. Afterwards you can go on in
the visual editor. Where `0123456789abcdef0123456789abcdef` stands for a device, choose yours in the visual editor,
which fills in the ID.

## A marble triggers something at home

### Light show at the finish

The marble arrives, and the room turns purple. After five seconds everything is as it was before.

```yaml
alias: Marble run light show
triggers:
  - trigger: event.received
    target:
      entity_id: event.gravitrax_connect_1234_finish_trigger
    options:
      event_type:
        - red
actions:
  - action: scene.create
    data:
      scene_id: before_the_marble
      snapshot_entities:
        - light.living_room
  - action: light.turn_on
    target:
      entity_id: light.living_room
    data:
      rgb_color: [160, 60, 255]
      brightness_pct: 100
  - delay: 5
  - action: scene.turn_on
    target:
      entity_id: scene.before_the_marble
```

### Thirty seconds of disco

A smart plug turns any old lamp, disco ball or bubble machine into a part of the track. It does not matter whether the
plug speaks Zigbee, Wi-Fi or something else. Another marble in the meantime starts the thirty seconds again.

```yaml
alias: Marble run disco
mode: restart
triggers:
  - trigger: event.received
    target:
      entity_id: event.gravitrax_connect_1234_trigger
    options:
      event_type:
        - blue
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.disco_ball
  - delay: 30
  - action: switch.turn_off
    target:
      entity_id: switch.disco_ball
```

### An Echo joins in

With the integration [Alexa Devices](https://www.home-assistant.io/integrations/alexa_devices/), an Echo plays the
sounds of the [programming page](programming.md), see [Amazon Echo](../README.md#amazon-echo). A script gets more out of
it: The Echo can speak, and play the sounds that Amazon provides, such as applause, a church bell or a lion.

```yaml
alias: Crowd goes wild
icon: mdi:party-popper
sequence:
  - action: alexa_devices.send_sound
    data:
      device_id: 0123456789abcdef0123456789abcdef
      sound: amzn_sfx_large_crowd_cheer_01
  - action: notify.send_message
    target:
      entity_id: notify.echo_kids_room_speak
    data:
      message: What a run!
```

[Share the script](../README.md#options) with the programming page, and children find *Crowd goes wild* in the block
*Home*. In the same way, a script brings everything into a program that the page does not offer by itself: a robot
vacuum, the television, a message to grandma.

### Fanfare at the finish

Plays a file from the media folder of Home Assistant on a speaker. Without a file of your own, build it on the
[programming page](programming.md): it comes with twenty sounds and plays them on your speakers too.

```yaml
alias: Marble run fanfare
triggers:
  - trigger: event.received
    target:
      entity_id: event.gravitrax_connect_1234_finish_trigger
    options:
      event_type:
        - red
actions:
  - action: media_player.play_media
    target:
      entity_id: media_player.living_room
    data:
      media:
        media_content_id: media-source://media_source/local/fanfare.mp3
        media_content_type: audio/mpeg
```

## Your home moves the marble

### A button starts a program

Any button will do: a Zigbee button on the shelf, a wall switch, or a button on the dashboard. This one starts the
program *Three laps*, unless a program is already running. Without the condition, every push would start it over. Create
a button helper named *Marble run* to try it, and choose your own button later.

```yaml
alias: Marble run start
triggers:
  - trigger: button.pressed
    target:
      entity_id: input_button.marble_run
    options:
      press_count: "1"
conditions:
  - condition: state
    entity_id: binary_sensor.gravitrax_connect_1234_program
    state: "off"
actions:
  - action: marble_run.start_program
    data:
      device_id: 0123456789abcdef0123456789abcdef
      program: Three laps
```

### The doorbell fires the cannon

Nobody will ever miss a visitor again. The condition keeps it quiet at night.

```yaml
alias: Marble run doorbell
triggers:
  - trigger: doorbell.rang
    target:
      entity_id: event.front_door
conditions:
  - condition: time
    after: "08:00:00"
    before: "19:00:00"
actions:
  - action: button.press
    target:
      entity_id: button.gravitrax_connect_1234_cannon_red
```

### The laundry is done

Three marbles roll when the washing machine has finished. More fun than a beep.

```yaml
alias: Marble run laundry
triggers:
  - trigger: state
    entity_id: binary_sensor.washing_machine_running
    from: "on"
    to: "off"
actions:
  - action: marble_run.send_signal
    data:
      device_id: 0123456789abcdef0123456789abcdef
      target: starter
      color: green
      count: 3
      interval: 2
```

### Homework done

Create a timer helper named *Homework*. While it runs, the track is locked, and when it is over, the first marble rolls
by itself.

```yaml
alias: Marble run homework
triggers:
  - trigger: timer.started
    id: started
    target:
      entity_id: timer.homework
  - trigger: timer.finished
    id: finished
    target:
      entity_id: timer.homework
  - trigger: timer.cancelled
    id: finished
    target:
      entity_id: timer.homework
actions:
  - choose:
      - conditions:
          - condition: trigger
            id: started
        sequence:
          - action: switch.turn_on
            target:
              entity_id: switch.gravitrax_connect_1234_bridge_mode_all
    default:
      - action: switch.turn_off
        target:
          entity_id: switch.gravitrax_connect_1234_bridge_mode_all
      - delay: 1
      - action: button.press
        target:
          entity_id: button.gravitrax_connect_1234_starter_red
```

## Home Assistant is the referee

### Stopwatch with record

The programming page has [stopwatches](programming.md#stopwatches) that are ready to use. They measure while their program
runs. The automation below does it day and night: It measures the time from the Starter to a red Finish Trigger and
announces a new record. Create two number helpers first, *Marble time* and *Marble record*, both with a maximum that fits
your track and a step of 0.01. Set the record to its maximum at the beginning.

```yaml
alias: Marble run stopwatch
triggers:
  - trigger: event.received
    target:
      entity_id: event.gravitrax_connect_1234_finish_trigger
    options:
      event_type:
        - red
conditions:
  - condition: template
    value_template: "{{ has_value('event.gravitrax_connect_1234_starter') }}"
actions:
  - variables:
      time: >-
        {{ (as_datetime(states('event.gravitrax_connect_1234_finish_trigger'))
            - as_datetime(states('event.gravitrax_connect_1234_starter'))).total_seconds() | round(2) }}
  - action: input_number.set_value
    target:
      entity_id: input_number.marble_time
    data:
      value: "{{ time }}"
  - condition: template
    value_template: "{{ time < states('input_number.marble_record') | float }}"
  - action: input_number.set_value
    target:
      entity_id: input_number.marble_record
    data:
      value: "{{ time }}"
  - action: tts.speak
    target:
      entity_id: tts.piper
    data:
      media_player_entity_id: media_player.living_room
      message: "New record: {{ time }} seconds!"
```

The state of an event is the time it was last received. The result includes the delay of Bluetooth and your network, so
do not expect it to be exact to the hundredth of a second.

### Signal counter

Counts the signals of each color, for a race of red against green against blue. Create three counter helpers first:
*Marble red*, *Marble green* and *Marble blue*.

```yaml
alias: Marble run signal counter
mode: queued
triggers:
  - trigger: event.received
    target:
      entity_id: event.gravitrax_connect_1234_any_element
    options:
      event_type:
        - red
        - green
        - blue
actions:
  - action: counter.increment
    target:
      entity_id: "counter.marble_{{ state_attr('event.gravitrax_connect_1234_any_element', 'event_type') }}"
```

### Reaction game

The lamp turns red. Wait for it... green! Who presses the Controller fastest? Start it with a button helper named
*Reaction game*.

```yaml
alias: Marble run reaction game
triggers:
  - trigger: button.pressed
    target:
      entity_id: input_button.reaction_game
    options:
      press_count: "1"
actions:
  - action: light.turn_on
    target:
      entity_id: light.living_room
    data:
      rgb_color: [255, 0, 0]
  - delay: "{{ range(2, 8) | random }}"
  - action: light.turn_on
    target:
      entity_id: light.living_room
    data:
      rgb_color: [0, 255, 0]
  - variables:
      green_since: "{{ now().timestamp() }}"
  - wait_for_trigger:
      - trigger: event.received
        target:
          entity_id: event.gravitrax_connect_1234_controller
        options:
          event_type:
            - red
            - green
            - blue
    timeout: 5
  - action: tts.speak
    target:
      entity_id: tts.piper
    data:
      media_player_entity_id: media_player.living_room
      message: >-
        {% if wait.trigger %}{{ (now().timestamp() - green_since) | round(2) }} seconds!
        {% else %}Fell asleep?{% endif %}
```

### Marble lottery

Three marbles wait behind a red, a green and a blue Starter. Which one rolls? Not even you know.

```yaml
alias: Marble lottery
sequence:
  - action: marble_run.send_signal
    data:
      device_id: 0123456789abcdef0123456789abcdef
      target: starter
      color: "{{ ['red', 'green', 'blue'] | random }}"
```

## Everything together

### Rocket launch

A script for the big moment: lights out, countdown, a red flash, the cannon, applause. Start it from the dashboard, with
a button, or [by voice](voice.md).

```yaml
alias: Rocket launch
icon: mdi:rocket-launch
sequence:
  - action: light.turn_off
    target:
      entity_id: light.living_room
  - action: tts.speak
    target:
      entity_id: tts.piper
    data:
      media_player_entity_id: media_player.living_room
      message: Three. Two. One. Lift-off!
  - delay: 4
  - parallel:
      - action: light.turn_on
        target:
          entity_id: light.living_room
        data:
          rgb_color: [255, 0, 0]
          brightness_pct: 100
      - action: button.press
        target:
          entity_id: button.gravitrax_connect_1234_cannon_red
  - delay: 1
  - action: button.press
    target:
      entity_id: button.gravitrax_connect_1234_starter_red
```

How long the speaker needs depends on the device. Adjust the first delay until the shot comes with the last word.

### Wait before the next marble

With *Bridge mode red* on, a red Trigger no longer releases the next marble by itself. Home Assistant does, five seconds
later.

```yaml
alias: Marble run pause
triggers:
  - trigger: event.received
    target:
      entity_id: event.gravitrax_connect_1234_trigger
    options:
      event_type:
        - red
actions:
  - delay: 5
  - action: button.press
    target:
      entity_id: button.gravitrax_connect_1234_starter_red
```

### Good night

At eight in the evening one last marble rolls. Then Home Assistant disconnects the Connect, which saves its batteries,
and connects it again in the morning.

```yaml
alias: Marble run good night
triggers:
  - trigger: time
    at: "20:00:00"
    id: evening
  - trigger: time
    at: "07:00:00"
    id: morning
actions:
  - choose:
      - conditions:
          - condition: trigger
            id: evening
        sequence:
          - action: button.press
            target:
              entity_id: button.gravitrax_connect_1234_starter_blue
            continue_on_error: true
          - delay: 10
          - action: switch.turn_off
            target:
              entity_id: switch.gravitrax_connect_1234_connection
    default:
      - action: switch.turn_on
        target:
          entity_id: switch.gravitrax_connect_1234_connection
```

## Many more ideas

| When | Then |
|---|---|
| a marble passes a Trigger under the shutter | the shutter opens for the next one: *let there be light!* |
| the Finish Trigger reports for the tenth time today | a message to the phone: *Ten marbles! Snack time.* |
| the fan helper turns on | wind for the paper boats next to the track |
| a silver marble passes the Color Detector | silver stars on the light strip. For a gold one, everything glows golden. |
| somebody comes home | a marble says hello |
| the alarm clock rings | the track rolls, and does not stop until somebody presses the Controller |
| your team scores | the cannon fires |
| it starts to rain | blue marbles. When the sun comes out, a red one. |
| the oven is hot | a marble rolls through the kitchen: *Pizza!* |
| a tag under a toy figure touches the phone | its own program starts. Each figure has another one. |
| the motion sensor sees somebody in the dark | small shot of the Cannon: a burglar alarm for the kids' room |
| two tracks in two rooms, each with a Connect | the marble arrives here and starts over there: a marble that goes through walls |
| the advent calendar | every day another program at breakfast |

## Before you start

- **Beware of loops.** The Starter reports itself when it releases a marble. An automation that answers this with
  another marble never ends, see [Known limitations](../README.md#known-limitations).
- **Elements fall asleep after ten minutes** and do not react then. For an idea that should work at any time, such as
  the doorbell, this is the limit: Somebody has to have played recently.
- **Keep an eye on the Cannon.** Do not let it fire when nobody expects it and somebody could be right in front of it.

Built something nice? [Tell us about it](https://github.com/MrTomRocker/ha-marble-run/issues), it may end up on
this page.
