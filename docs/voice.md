# Voice: "Fire the red cannon!"

Say it, and the marble rolls. This page shows how to control the track by voice, and how to let your home answer.

| You have | You can | Set up |
|---|---|---|
| **Assist**, the voice assistant of Home Assistant | say fixed sentences. Works without the internet if your speech recognition does. | [Scripts](#1-three-scripts) and [sentences](#2-sentences-for-assist) |
| Assist with an **AI agent** | say it in your own words: *"Let three marbles go and then shoot!"* | [Scripts](#1-three-scripts) and [share them](#3-your-own-words-with-an-ai-agent) |
| **Alexa** or **Google Assistant** | say *"Alexa, turn on red marble"* | [Alexa and Google](#4-alexa-and-google-assistant) |
| Any speaker | let the track speak: *"New record!"* | [The track answers](#5-the-track-answers) |

Replace `1234` in the examples with the characters in the name of your Connect, and `0123456789abcdef0123456789abcdef`
with its device ID. The easiest way to get the ID: open the script in the visual editor and choose your Connect there.

## 1. Three scripts

They do the work, and everything else on this page only calls them. Each one returns a sentence that your assistant can
say. Create them under **Settings → Automations & scenes → Scripts**: choose an empty script, then **Edit in YAML** in
the menu.

### Trigger an element

```yaml
alias: Marble run signal
description: >-
  Triggers elements of the GraviTrax marble run. starter releases a marble, cannon fires the cannon, cannon_low_shot
  fires it weakly, switch flips the switch, lever moves the lever, sound plays the sound element, all addresses every
  element. Only give a color if the user named one, otherwise all three colors are sent.
icon: mdi:slope-downhill
mode: queued
fields:
  target:
    name: Element
    description: starter, cannon, cannon_low_shot, switch, lever, sound or all
    required: true
    selector:
      select:
        options: [starter, cannon, cannon_low_shot, switch, lever, sound, all]
  color:
    name: Color
    description: red, green or blue. Leave it out if no color was named.
    selector:
      select:
        options: [red, green, blue]
  count:
    name: Count
    description: How many times in a row, for example the number of marbles. Once if left out.
    selector:
      number:
        min: 1
        max: 10
sequence:
  - if:
      - condition: state
        entity_id: binary_sensor.gravitrax_connect_1234_connected
        state: "off"
    then:
      - variables:
          result:
            message: The marble run is not connected.
      - stop: Not connected
        response_variable: result
  - repeat:
      for_each: "{{ [color] if color | default('', true) else ['red', 'green', 'blue'] }}"
      sequence:
        - action: marble_run.send_signal
          data:
            device_id: 0123456789abcdef0123456789abcdef
            target: "{{ target }}"
            color: "{{ repeat.item }}"
            count: "{{ count | default(1, true) | int }}"
  - variables:
      result:
        message: >-
          {{ {'starter': 'Marble released', 'cannon': 'Fire', 'cannon_low_shot': 'Small shot', 'switch': 'Switch flipped',
              'lever': 'Lever moved', 'sound': 'Sound played', 'all': 'Everything triggered'}[target] }}!
  - stop: Sent
    response_variable: result
```

### Start a program

Starts a program from the [programming page](programming.md) by its name.

```yaml
alias: Marble run start program
description: >-
  Starts a program that is saved for the GraviTrax marble run, by its name. A program that is running is replaced.
icon: mdi:play-circle
mode: queued
fields:
  program:
    name: Program
    description: The name of the program, as shown on the programming page.
    required: true
    selector:
      text:
sequence:
  - variables:
      wanted: "{{ program | string | regex_replace('[.!?]+$', '') | trim }}"
  - action: marble_run.start_program
    data:
      device_id: 0123456789abcdef0123456789abcdef
      program: "{{ wanted }}"
    continue_on_error: true
  - variables:
      running: "{{ state_attr('binary_sensor.gravitrax_connect_1234_program', 'program') | default('', true) }}"
      result:
        message: >-
          {{ running ~ ' is running.' if running | lower == wanted | lower
             else 'I could not start the program ' ~ wanted ~ '.' }}
  - stop: Done
    response_variable: result
```

### Stop the program

```yaml
alias: Marble run stop program
description: Stops the program that is running on the GraviTrax marble run.
icon: mdi:stop-circle
sequence:
  - variables:
      running: "{{ state_attr('binary_sensor.gravitrax_connect_1234_program', 'program') | default('', true) }}"
  - action: marble_run.stop_program
    data:
      device_id: 0123456789abcdef0123456789abcdef
  - variables:
      result:
        message: "{{ running ~ ' stopped.' if running else 'No program was running.' }}"
  - stop: Done
    response_variable: result
```

## 2. Sentences for Assist

One automation with a [sentence trigger](https://www.home-assistant.io/triggers/conversation/) for each command. It
works with every assistant of Home Assistant, on the phone, in the browser and on a voice satellite, and needs no AI.
Words in `[brackets]` are optional, `(one|two)` are alternatives, and `{program}` stands for whatever you say there.

```yaml
alias: Marble run voice commands
mode: queued
triggers:
  - trigger: conversation
    id: cannon
    command:
      - "fire [at will]"
      - "(fire|shoot) [with] the [(red|green|blue)] cannon"
      - "[(red|green|blue)] cannon fire"
  - trigger: conversation
    id: cannon_low_shot
    command:
      - "(fire|shoot) the [(red|green|blue)] cannon (gently|softly)"
      - "small shot [(red|green|blue)]"
  - trigger: conversation
    id: starter
    command:
      - "(release|start|drop) (a|the|another) [(red|green|blue)] marble"
      - "let the [(red|green|blue)] marble (go|roll)"
      - "marble go"
  - trigger: conversation
    id: switch
    command:
      - "(flip|change) the [(red|green|blue)] track switch"
  - trigger: conversation
    id: lever
    command:
      - "(move|pull) the [(red|green|blue)] lever"
  - trigger: conversation
    id: all
    command:
      - "trigger (everything|all elements) [in] [(red|green|blue)]"
  - trigger: conversation
    id: program
    command:
      - "(start|run|play) [the] [marble] program {program}"
  - trigger: conversation
    id: stop
    command:
      - "stop the (marble run|marbles|track|program)"
actions:
  - choose:
      - conditions:
          - condition: trigger
            id: program
        sequence:
          - action: script.marble_run_start_program
            data:
              program: "{{ trigger.slots.program }}"
            response_variable: result
      - conditions:
          - condition: trigger
            id: stop
        sequence:
          - action: script.marble_run_stop_program
            response_variable: result
    default:
      - action: script.marble_run_signal
        data:
          target: "{{ trigger.id }}"
          color: "{{ trigger.sentence | lower | regex_findall('red|green|blue') | first | default('') }}"
        response_variable: result
  - set_conversation_response: "{{ result.message }}"
```

The `id` of each trigger is the element to trigger, so another command needs no more than another trigger. The color is
taken from the sentence. Without one, all three colors are sent.

<details>
<summary><b>The same in German</b></summary>

Replace the triggers with these, and the line with `color` with the one below them.

```yaml
triggers:
  - trigger: conversation
    id: cannon
    command:
      - "(Feuer|Feuer frei|Schuss)"
      - "(schieß|schieße|feuer) [mit] (der|die) [(rote|roten|grüne|grünen|blaue|blauen)] Kanone [ab]"
  - trigger: conversation
    id: cannon_low_shot
    command:
      - "schwacher Schuss [(rot|grün|blau)]"
      - "(schieß|schieße) [ganz] (leise|schwach|sanft)"
  - trigger: conversation
    id: starter
    command:
      - "Kugel (los|frei|marsch)"
      - "(lass|lasse) (die|eine) [(rote|grüne|blaue)] Kugel (los|rollen|frei)"
      - "(starte|start) (die|eine) [(rote|grüne|blaue)] Kugel"
  - trigger: conversation
    id: switch
    command:
      - "(stell|stelle) die [(rote|grüne|blaue)] Weiche [um]"
  - trigger: conversation
    id: lever
    command:
      - "(beweg|bewege|zieh|ziehe) den [(roten|grünen|blauen)] Hebel"
  - trigger: conversation
    id: all
    command:
      - "[löse] alle Steine [(rot|grün|blau)] [aus]"
  - trigger: conversation
    id: program
    command:
      - "(starte|start|spiel|spiele) [das] Programm {program}"
  - trigger: conversation
    id: stop
    command:
      - "(stopp|stoppe|stop) (die Kugelbahn|das Programm|die Murmelbahn)"
      - "(halt|halte) die (Kugelbahn|Murmelbahn) an"
```

```yaml
color: >-
  {% set found = trigger.sentence | lower | regex_findall('rot|grün|blau') | first | default('') %}
  {{ {'rot': 'red', 'grün': 'green', 'blau': 'blue'}.get(found, '') }}
```

The answers come from the scripts. Translate their messages as well.

</details>

## 3. Your own words, with an AI agent

*"Three marbles please, and then a big bang!"* No list of sentences can cover that, but an AI agent can. Home Assistant
offers several as integrations, from the cloud or on your own hardware. The agent reads the descriptions of the scripts
above and calls them.

1. Add an AI integration and choose its agent in your assistant, under **Settings → Voice assistants**.
2. Share the three scripts: open each one, then **Settings → Voice assistants** in its menu, and turn on *Assist*.
   Scripts are never shared by themselves.
3. If you like, share *Program* and *Battery* of the Connect too. Then *"What is the marble run doing?"* and *"Does it
   need new batteries?"* work.

**Share the scripts, not the 21 buttons.** One script with a good description is easier for an agent than a long list of
buttons, and the answers get better.

**The sentences from above still work, and are faster.** Home Assistant tries them first and only asks the agent if none
fits.

[Exposing scripts](https://www.home-assistant.io/voice_control/exposing_scripts_to_llms/) explains how to write good
descriptions.

## 4. Alexa and Google Assistant

Home Assistant can show its scripts, scenes and buttons to [Alexa](https://www.home-assistant.io/integrations/alexa/)
and [Google Assistant](https://www.home-assistant.io/integrations/google_assistant/), with Home Assistant Cloud or set
up by hand. Neither can fill in the fields of a script, so make one small script for each command:

```yaml
alias: Red marble
sequence:
  - action: button.press
    target:
      entity_id: button.gravitrax_connect_1234_starter_red
```

Share it with your assistant under **Settings → Voice assistants → Expose**. Then say *"Alexa, turn on red marble"* or
*"Hey Google, activate red marble"*. In the app of your speaker, a routine turns that into any sentence you like, such
as *"Alexa, countdown!"*.

You can also share a program this way, with `marble_run.start_program` instead of the button.

## 5. The track answers

The other direction is just as much fun: The marble arrives, and a speaker says something. Which action you need depends
on the speaker.

| Speaker | Action |
|---|---|
| Echo, through [Alexa Devices](https://www.home-assistant.io/integrations/alexa_devices/) | `notify.send_message`, or `alexa_devices.send_sound` for a sound |
| Voice satellite of Home Assistant | `assist_satellite.announce` |
| Any other media player | `tts.speak` |

```yaml
alias: Marble run commentator
triggers:
  - trigger: event.received
    target:
      entity_id: event.gravitrax_connect_1234_finish_trigger
    options:
      event_type:
        - red
actions:
  - action: notify.send_message
    target:
      entity_id: notify.echo_kitchen_speak
    data:
      message: "{{ ['Goal!', 'What a run!', 'And the crowd goes wild!', 'Next marble, please!'] | random }}"
```

For the other two, replace the action:

```yaml
- action: assist_satellite.announce
  target:
    entity_id: assist_satellite.kitchen
  data:
    message: Goal!
- action: tts.speak
  target:
    entity_id: tts.piper
  data:
    media_player_entity_id: media_player.living_room
    message: Goal!
```

## A voice satellite next to the track

A phone works, but shouting *"Fire!"* across the room is better. A satellite is a small device with a microphone and a
speaker that listens for its own wake word:

- the [Home Assistant Voice Preview Edition](https://www.home-assistant.io/voice-pe/), ready to use
- or an ESP32-S3 board with a microphone, a speaker and [ESPHome](https://esphome.io/components/voice_assistant/). Some
  come with a ring of colored lights that shows when it listens, thinks and speaks.

Things that make it feel like a character of its own:

- **Its own name.** Choose another wake word for the assistant of the marble run. One satellite can listen for two wake
  words, each with its own assistant.
- **Its own voice.** [Piper](https://www.home-assistant.io/integrations/piper/) speaks on your own hardware and has many
  voices.
- **Its own manner.** With an AI agent, write in its instructions who it is: a starship captain, a referee, a grumpy
  engineer.

**Do not use the satellite as the [Bluetooth proxy](bluetooth.md#an-esp32-as-a-bluetooth-proxy) at the same time.** Both
need a lot of memory. A second ESP32 is cheap and more reliable.

## Good to know

- **Speech takes a moment.** Between *"Fire!"* and the shot are the recognition of your words and the answer of the
  assistant. For things that have to be on time, use a Trigger on the track or a [program](programming.md).
- **Elements fall asleep after ten minutes.** The assistant says *Fire!* and nothing happens? Press the button on the
  element.
- **Whoever can speak to the assistant can fire.** If the cannon must stay quiet at night, add a condition with the time
  to the automation.
