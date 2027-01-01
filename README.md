# Marble Run for GraviTrax Connect

<!-- ha-marketplace:exclude-start -->
[![Release](https://img.shields.io/github/release/MrTomRocker/ha-marble-run?include_prereleases=&sort=semver&color=blue)](https://github.com/MrTomRocker/ha-marble-run/releases)
[![License](https://img.shields.io/badge/License-MIT-blue)](#credits-and-license)
[![Issues](https://img.shields.io/github/issues/MrTomRocker/ha-marble-run)](https://github.com/MrTomRocker/ha-marble-run/issues)
[![Downloads](https://img.shields.io/github/downloads/MrTomRocker/ha-marble-run/total)](https://github.com/MrTomRocker/ha-marble-run/releases)
[![Tests](https://github.com/MrTomRocker/ha-marble-run/actions/workflows/tests.yml/badge.svg)](https://github.com/MrTomRocker/ha-marble-run/actions/workflows/tests.yml)
<!-- ha-marketplace:exclude-end -->

<div align="center">
  <img width="100%" alt="Marble Run for GraviTrax Connect, a Home Assistant integration: your marble run joins your smart home, both ways. Marble, signal, Home Assistant, disco!" src="https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/assets/banner.png">
</div>

<p align="center">
  <b>Your marble run joins your smart home. Both ways.</b><br>
  Marbles switch lamps, the doorbell fires the Cannon, and children program it all themselves.
</p>

**Marble Run is a Home Assistant integration for GraviTrax POWER marble runs.** It talks to the POWER element
*Connect* over Bluetooth, without the app and without the cloud. Every signal on the track can start something at home,
and everything at home can release marbles, flip switches and fire the Cannon.

This is an unofficial project, not affiliated with or endorsed by Ravensburger. GraviTrax is a trademark of
Ravensburger.

<table align="center">
  <tr>
    <td align="center" width="50%"><b>🧩 Build it</b></td>
    <td align="center" width="50%"><b>▶️ Let it roll</b></td>
  </tr>
  <tr>
    <td><img width="100%" alt="A program is built on the programming page: fire the red Cannon, wait for the blue Finish Trigger, turn the bedroom purple" src="https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/assets/build.gif"></td>
    <td><img width="100%" alt="The program runs: a marble rolls below the blocks, counts three signals and turns the bedroom purple at the finish" src="https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/assets/run.gif"></td>
  </tr>
  <tr>
    <td align="center"><sub>Tap a block, choose what it does, done.</sub></td>
    <td align="center"><sub>The marble on the rail shows where the program is.</sub></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><b>⏱️ Race it</b></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><img width="50%" alt="A stopwatch measures two marbles from the Starter to the Finish Trigger, and the second one sets a new record" src="https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/assets/race.gif"></td>
  </tr>
  <tr>
    <td align="center" colspan="2"><sub>From the Starter to the finish. A new record gets a fanfare.</sub></td>
  </tr>
</table>

---

**Start here:** [Why?](#why-connect-a-marble-run) · [Features](#features) · [Requirements](#requirements) ·<!-- ha-marketplace:exclude-start -->
[Installation](#installation) ·<!-- ha-marketplace:exclude-end -->
[Getting started](#getting-started)<br>
**Understand it:** [How it works](#how-it-works) · [Programming page](#programming-page) · [Media
players](#media-players) · [Bridge mode](#bridge-mode) · [Supported elements](#supported-elements) ·
[Limitations](#known-limitations)<br>
**Go deeper:** [Entities](#entities) · [Actions](#actions) · [Options](#options) · [Programs in
detail](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/programming.md) · [Bluetooth and
proxies](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/bluetooth.md) · [Voice
control](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/voice.md)<br>
**Use & support:** [Examples](#examples) · [Ideas to
copy](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md) ·
[Troubleshooting](#troubleshooting) · [Removing it](#removing-the-integration) · [Contributing](#contributing) ·
[License](#credits-and-license)

---

## Why connect a marble run?

A track with GraviTrax POWER is full of signals: a Trigger notices the marble, a Switch flips, the Starter releases the
next one. The *Connect* passes these signals on by Bluetooth, but they end in an app on a phone. The room around the
track notices nothing.

With this integration, they arrive in Home Assistant, next to your lamps, speakers, buttons and sensors. It does not
matter what those speak: Zigbee, Wi-Fi, Matter, Z-Wave or Bluetooth. If Home Assistant knows a device, a marble can
switch it, and the device can start a marble.

> *Examples:* The **marble reaches the finish** → the room turns purple, the Echo cheers, the disco ball spins. The
> **washing machine is done** → the track releases three marbles. *"Fire the red cannon!"* → it does. A **button on the
> wall** starts the race, and Home Assistant announces the record.

**What sets it apart:**

- **It works in both directions.** Home Assistant hears what happens on the track, and takes part in it: it releases
  marbles, counts them and decides when a Switch flips.
- **Children do not need Home Assistant for it.** They put colored blocks in a row and press *Start*. What they can
  switch at home is up to you.
- **It stays at home.** Bluetooth only, no account, no cloud, and the app is not needed. The one exception is up to you:
  an [Echo](#amazon-echo) gets its sounds from the internet.
- **It cleans up after itself.** Elements that a program locks are unlocked when it ends, and all of them before Home
  Assistant stops or restarts.

## Features

**The whole track in Home Assistant, for automations and for children.**

🎯 **Listen: what happens on the track**

- 📡 **Every signal is an event**, with its color, from Trigger, Finish Trigger, Starter, Controller, Color Detector and
  Cannon. It starts automations the moment it arrives.
- ⏱️ **Stopwatches** measure from any signal to any other, know the record and the average, and pass each time on to
  Home Assistant.
- 🔋 **Battery, firmware and connection** of the Connect.

🚀 **Send: move the marble**

- 🔘 **21 buttons:** Starter, Switch, Lever, Sound, Cannon with a normal or a weak shot, or all elements, each in red,
  green and blue.
- 🔁 **Series** of up to 100 signals with one [action](#send-signal), for example a marble every two seconds.
- 🔒 **[Bridge mode](#bridge-mode)** for each color: the elements obey only Home Assistant, and no longer each other.

🧩 **Play: programs from colored blocks**

- 🧒 **[A page for children](#programming-page)** in the sidebar, for tablet, phone and computer: tap or drag blocks,
  press *Start*, watch the marble roll through the program.
- 🎛️ **[A remote control for the track](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/programming.md#tap-a-row)**:
  tap a single row and it runs, or press its number on the keyboard.
- 🏠 **Your home as a block:** lamps with color and brightness, switches, covers, fans, scenes, scripts and buttons. Only
  what you share, one by one, by room or all of it.
- 🔊 **20 sounds** from fanfare to racing car, on the tablet or on your [speakers](#media-players), even on an Echo.
- 💾 **Programs are files** if you like: save them, give them to friends, load theirs.

⚙️ **Fit in: at home in Home Assistant**

- 📶 **Found by itself**, through the Bluetooth of your machine or ESPHome proxies. It reconnects after an interruption.
- 🗣️ **[Voice control](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/voice.md)** with Assist, also in
  your own words, or with Alexa and Google Assistant.
- ▶️ **[Programs start from everywhere](#start-program-and-stop-program)**: from automations, scripts, dashboards and by
  voice. They keep running when the page is closed.
- 🧲 **Several Connects**, each with its own device and its own programs.
- 🌍 **English and German**, and every text can be translated.

👉 [**Ideas to copy**](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md): light show, laundry
alarm, reaction game, rocket launch and more.

## Requirements

- Home Assistant **2026.12** or newer.
- The GraviTrax POWER element **Connect** and at least one other POWER element.
- **Bluetooth that can open connections**, in range of the track. One of these:

| Receiver | Works |
|---|---|
| An ESP32 with [ESPHome](https://esphome.io/components/bluetooth_proxy/) as a Bluetooth proxy, next to the track | yes, recommended |
| Bluetooth of the machine that runs Home Assistant, built in or as a USB adapter | yes, if the track is close |
| Shelly, SMLIGHT and other devices that only pass on what they hear | **no** |

**[Bluetooth: what you need and how to set it
up](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/bluetooth.md)** helps you choose, leads you
through the installation and shows how to check whether it works.

A Connect stays connected all the time and permanently uses one of the connections of its receiver. An ESPHome proxy has
three by default.

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace

1. Go to **Settings → Marketplace** and search for *Marble Run*.
2. Open **Marble Run for GraviTrax Connect** and choose **Install**.

You can use it right away. Home Assistant asks for a restart only after updates.

[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=MrTomRocker&repository=ha-marble-run&category=integration)

**Not found?** Then it is not in the catalog of the Marketplace yet. Use the button above, or add it as a custom
repository: open the menu with the three dots, choose **Custom repositories**, enter the link
`https://github.com/MrTomRocker/ha-marble-run` and choose the type **Integration**. The Marketplace may ask you to
connect to GitHub first.

### By hand

1. Download `marble_run.zip` from the [latest
   release](https://github.com/MrTomRocker/ha-marble-run/releases/latest).
2. Unpack it to `config/custom_components/marble_run/`.
3. Restart Home Assistant.

<!-- ha-marketplace:exclude-end -->
## Getting started

1. **Switch the Connect on** and close the GraviTrax POWER app, which may be using the connection.
2. **Add it.** Home Assistant discovers the Connect by itself: go to **Settings → Devices & services** and choose
   **Add** on the discovered device. If it does not show up, choose **Add integration** and search for *GraviTrax
   Connect*. If you have just installed it from the Marketplace, always do it this way: Home Assistant discovers the
   Connect only after its next restart.
3. **Confirm.** Home Assistant tests the connection before it adds the Connect.
4. **Try it.** Open the device and send a signal, for example with *Starter red* or *Cannon red*. Then let a marble roll
   through a Trigger: the event *Any element* shows its color.
5. **Build your first program.** Open **Marble Run** in the sidebar, choose an example and press *Start*. If
   programs may switch lamps and other things, share them in the [options](#options).
6. **Or start with an automation**, see [Examples](#examples).

[![Add the integration to your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=marble_run)

There is nothing else to enter. If you add it yourself, you choose the Connect from a list of those in range. The four
characters in its name are the end of its Bluetooth address and tell several Connects apart. Each Connect is set up on
its own.

## How it works

> **Kind and color are the whole address.** A signal says "a Trigger, red" or "all Starters, blue", never "the Trigger
> next to the sofa".

```text
Trigger, Starter, Cannon, …  ⇄  Connect  ⇄  adapter or proxy  ⇄  Home Assistant
                          radio       Bluetooth
```

- **From the track:** an element reports, the Connect passes it on, and the matching
  [event](#events-what-the-track-reports) in Home Assistant changes. *Any element* changes with every signal.
- **To the track:** a [button](#buttons-what-you-can-send), an [action](#actions) or a program sends a signal, and every
  element of that kind and color reacts.
- **In between:** elements also react to each other, as they do without Home Assistant. [Bridge mode](#bridge-mode)
  turns that off, so that automations and programs decide alone.

### How data is updated

Home Assistant keeps the connection open, and signals arrive the moment the Connect reports them. Nothing is polled
except the battery, which is read when connecting and once an hour. If the connection is lost, Home Assistant reconnects
as soon as the Connect is back in range.

## Programming page

With the first Connect, the page **Marble Run** appears in the sidebar. It is made for children: tap or drag
blocks into a row, press *Start* and watch a marble roll through the program. If you do not need it, turn off *Show the
programming page* in the [options](#options).

<p align="center">
  <img width="700" alt="The programming page: a row of blocks that releases a marble, waits for three green signals and flips a switch, with a marble on a rail below that shows the progress" src="https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/assets/programming.png">
</p>

Programs send signals, listen for marbles, measure their time, wait, play sounds, and switch lamps and other things at
home that you share with them. They run in Home Assistant and continue when the page is closed. Each Connect runs one
program at a time. Every row has a ▶ of its own, to try it out or to use it like a button.

**[All about the programming page](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/programming.md)**:
the blocks, what can be shared, what happens when the Connect is switched off, and ideas to build.

## Media players

The block *Sound* plays twenty sounds: on the page itself, on media players at home, or on several of them at once.
[Share](#options) a media player, and it appears in the block under *Where should it play?*.

| Media player | Sounds | How it gets them |
|---|---|---|
| Players that can play files, for example Sonos, HEOS (Denon, Marantz), Google Cast, DLNA, Music Assistant, ESPHome, VLC or Kodi | yes | from Home Assistant, in your own network |
| A group of such players | yes | the same way |
| **Amazon Echo**, through the integration [Alexa Devices](https://www.home-assistant.io/integrations/alexa_devices/) | yes, with a delay | from the internet, see [below](#amazon-echo) |
| A group of Echo speakers | no | choose the single ones instead |
| Players that know only the songs of a service, channels or apps, such as some televisions | no | – |

- **Programs only play sounds.** They do not turn media players on or off and do not start music.
- **The volume stays as it is**, unless *Set the volume* is ticked in the block. Afterwards it stays that way.
- **Players start with a delay**, each with its own. The marbles do not wait for them.

### Amazon Echo

> **Expect a delay.** A sound usually starts after about a second, now and then only after five. Amazon also slows down
> whoever asks often: With a sound every few seconds for minutes, one may come even later or not at all. An Echo suits a
> fanfare at the finish better than a *Clack* for every marble.

An Echo does not accept files from Home Assistant. It only says what it is told to, and Amazon fetches every sound in
it from the internet. Marble Run takes care of that:

1. Instead of the file, the Echo is asked to say something that consists of nothing but the sound. There are no words.
2. Amazon fetches the sound from [jsDelivr](https://www.jsdelivr.com/), a free service that delivers files from public
   GitHub repositories. The sounds are in the folder
   [echo-sounds](https://github.com/MrTomRocker/ha-marble-run/tree/main/echo-sounds), in the format that Amazon wants.
3. The Echo plays it.

**What you need:** the integration *Alexa Devices*, and the media player of the Echo shared in the
[options](#options). Your Home Assistant does not have to be reachable from the internet, and there is nothing to set
up at Amazon.

**Good to know**

- **If sounds come faster than the Echo can play them**, it skips to the newest one.
- **No internet, no sound.** The program goes on without it.
- **Nothing about your home leaves it this way** except what an Echo needs anyway: jsDelivr sees that Amazon fetches a
  sound, but not for whom.
- **If the Echo says that it has trouble with a skill**, Amazon could not fetch the sound. Try again later.

An Echo can also [speak and play the sounds of
Amazon](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#an-echo-joins-in), with a script.

## Bridge mode

Normally a red Trigger sets off a red Starter directly, and Home Assistant only listens. In bridge mode the elements
obey nothing but the Connect. Triggers still report to Home Assistant, but what happens next is up to your automations:
wait, count, or answer a red signal with a blue one. The app offers the same as a mode in which elements react to the
app only.

There is one switch per color and one for all of them. *Bridge mode all* is on when all three colors are.

**Good to know**

- **Locked elements blink**, about every three seconds. That does not mean that their batteries are empty.
- **The track reacts more slowly**, because every signal takes the way through Home Assistant. Do not place a Trigger
  right before the Switch it should control.
- **The switches show what you chose.** Elements do not confirm their mode. One that was off or asleep learns about it
  with the next refresh.
- **Home Assistant unlocks the elements** when you turn the switch off, and also when it stops, restarts or unloads the
  integration. After a restart it locks them again.

**If the track no longer reacts to its triggers**, for example because Home Assistant crashed while elements were
locked: Start Home Assistant and let the Connect connect, then turn *Bridge mode all* on and off again.

## Supported elements

| Element | Reports to Home Assistant | Can be controlled | On a real track | Notes |
|---|---|---|---|---|
| Connect | battery, firmware | – | works, firmware 16 | the connection to all others |
| Electric Cannon | yes | yes | works | also with a weak shot |
| Starter | yes | yes | testers wanted | also reports when it releases a marble |
| Trigger | yes | – | testers wanted | |
| Finish Trigger | yes | – | testers wanted | |
| Controller | yes | – | testers wanted | |
| Switch | – | yes | testers wanted | |
| Lever | – | yes | testers wanted | only when it is set to a color |
| Sound | – | yes | testers wanted | plays a sound of its own choice; which one cannot be selected |
| Color Detector | yes | – | testers wanted | the color of the marble decides, there is nothing to set |
| Elevator, Light | – | – | – | they do not take part in the radio communication |

**Testers wanted:** The signals of these elements come from Ravensburger's own
[GraviTrax-Connect](https://github.com/Ravensburger-Verlag-GmbH/GraviTrax-Connect) library and work with an emulated
Connect. They have not been tried on a real track yet, because the author does not have these elements. If you have one,
please [tell us how it
works](https://github.com/MrTomRocker/ha-marble-run/issues/new?template=element_report.yml), also when all is fine.

An element that is missing here still shows up in the event *Any element*, as `unknown`. You can help to add it, see
[CONTRIBUTING.md](https://github.com/MrTomRocker/ha-marble-run/blob/main/CONTRIBUTING.md#recording-an-unknown-element).

## Entities

<p align="center">
  <img width="700" alt="Part of the device page in Home Assistant: the events of all elements with their last signal, buttons and bridge mode switches" src="https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/assets/device.png">
</p>

### Events: what the track reports

| Event | Event types |
|---|---|
| Any element | `red`, `green`, `blue`, from every element; the attribute `stone` names the kind |
| Trigger | `red`, `green`, `blue` |
| Finish Trigger | `red`, `green`, `blue` |
| Controller | `red`, `green`, `blue` |
| Starter | the colors and `pressed` |
| Color Detector | the colors, `silver` and `gold` |
| Cannon | `red`, `green`, `blue` |

The color is the channel the element is set to. For the Color Detector it is the color of the marble. `pressed` carries
it in the attribute `color`. So do `silver` and `gold`, which only the Color Detector reports; there it is empty if the
signal came without a color, and *Any element* leaves such a signal out. A Cannon reports every shot of its own button
the same way. Shots fired by Home Assistant are not reported.

### Buttons: what you can send

One button for each color and kind of element, 21 in total: **All elements**, **Starter**, **Switch**, **Lever**,
**Sound**, **Cannon** and **Cannon weak shot**, each in red, green and blue. Only elements set to that color react. The
weak shot fires the same Cannon with less power.

### Everything else

| Entity | Meaning |
|---|---|
| Connection (switch) | Off disconnects the Connect. This saves its batteries and frees the connection, for example for the app. |
| Bridge mode all, red, green, blue (switches) | See [Bridge mode](#bridge-mode). |
| Program | Whether a [program](#programming-page) is running. The attribute `program` contains its name. |
| Stopwatch | The time that a [stopwatch](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/programming.md#stopwatches) of a program measured last. The attributes tell which one, and whether it is a record. |
| Connected | Whether the Connect is connected right now. |
| Battery | In steps of 25 %, the Connect reports nothing finer. |
| Firmware | The firmware version of the Connect. |

While the Connect is not connected, only *Connection*, *Connected* and *Program* are available. Home Assistant remembers
the bridge mode and locks the elements again once the Connect is back.

## Actions

### Send signal

`marble_run.send_signal` does the same as the buttons and can also send a series, for example to release five
marbles:

```yaml
action: marble_run.send_signal
data:
  device_id: 0123456789abcdef0123456789abcdef
  target: starter
  color: red
  count: 5
  interval: 2
```

| Field | Required | Meaning |
|---|---|---|
| `device_id` | yes | The Connect that sends. Choose it in the visual editor, which fills in the ID. |
| `target` | yes | `all`, `starter`, `switch`, `lever`, `sound`, `cannon` or `cannon_low_shot` |
| `color` | yes | `red`, `green` or `blue` |
| `count` | no | Number of signals, 1 to 100. Default 1. |
| `interval` | no | Seconds between two signals, 0 to 60. Default 1. |
| `resends` | no | Transmissions per signal, 1 to 10. Default: the option of the Connect. |

The action ends when the whole series was sent. It fails with a message if the Connect is not connected or the
connection is lost on the way.

### Start program and stop program

`marble_run.start_program` starts a program from the [programming page](#programming-page) by its name:

```yaml
action: marble_run.start_program
data:
  device_id: 0123456789abcdef0123456789abcdef
  program: Three laps
```

| Field | Required | Meaning |
|---|---|---|
| `device_id` | yes | The Connect the program belongs to. |
| `program` | yes | The name of the program. Upper and lower case do not matter. |

**Each Connect runs one program at a time.** If another one is running, it is stopped. If the same one is running, it
starts over. To leave a running program alone, add a condition, see [A button starts a
program](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#a-button-starts-a-program).

The action does not wait until the program ends. It fails with a message, and a running program goes on, if the Connect
is not connected, if no program has this name, or if several have it. Whoever renames a program has to change the
automation too.

`marble_run.stop_program` only needs the `device_id` and stops whatever is running. If nothing is running,
nothing happens.

## Options

Choose **Configure** on the integration. Changes apply at once.

| Option | Default | Meaning |
|---|---|---|
| Share all of it | off | Programs may use everything they can work with at home. Read [Lights, doors and buttons in programs](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/programming.md#lights-doors-and-buttons-in-programs) first. |
| Share rooms | nothing | The same for everything in these areas. |
| Share individually | nothing | Single things, in addition to the rooms. |
| Show the programming page | on | Whether the [page in the sidebar](#programming-page) shows this Connect. If no Connect is left for it, the page disappears. Programs are kept, and actions can still start them. |
| Refresh bridge mode every | 2 s | How often the [bridge mode](#bridge-mode) is sent again, for elements that were switched on or woke up. 0 turns this off. |
| Transmissions per signal | 3 | How often each signal is sent, 1 to 10. More are more reliable, but take longer. |

## Examples

A red marble at the finish starts the disco, for thirty seconds. Replace `1234` with the characters in the name of your
Connect. All of this can also be built in the visual editor.

```yaml
alias: Marble run disco
mode: restart
triggers:
  - trigger: event.received
    target:
      entity_id: event.gravitrax_connect_1234_finish_trigger
    options:
      event_type:
        - red
actions:
  - action: switch.turn_on
    target:
      entity_id: switch.disco_ball
  - delay: 30
  - action: switch.turn_off
    target:
      entity_id: switch.disco_ball
```

And the other way around, the doorbell fires the Cannon:

```yaml
alias: Marble run doorbell
triggers:
  - trigger: doorbell.rang
    target:
      entity_id: event.front_door
actions:
  - action: button.press
    target:
      entity_id: button.gravitrax_connect_1234_cannon_red
```

**More to copy:**

| | |
|---|---|
| **A marble triggers something** | [Light show](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#light-show-at-the-finish) · [Echo in a program](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#an-echo-joins-in) · [Fanfare](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#fanfare-at-the-finish) · [Commentator](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/voice.md#5-the-track-answers) |
| **Your home moves the marble** | [Button](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#a-button-starts-a-program) · [Laundry](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#the-laundry-is-done) · [Homework timer](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#homework-done) · [Voice](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/voice.md) |
| **Home Assistant is the referee** | [Stopwatch with record](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#stopwatch-with-record) · [Counter](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#signal-counter) · [Reaction game](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#reaction-game) · [Lottery](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#marble-lottery) |
| **Everything together** | [Rocket launch](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#rocket-launch) · [Wait before the next marble](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#wait-before-the-next-marble) · [Good night](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/ideas.md#good-night) |

## Known limitations

- **Only the kind and the color are known.** Two red Triggers look the same to Home Assistant, and a signal always goes
  to all elements of a color, not to a single one.
- **Elements fall asleep after 10 minutes.** They do not react to signals then, and Home Assistant cannot wake them.
  Press the button on the element.
- **Sounds on the page need a tap first.** Browsers stay silent until somebody has touched the page. Media players do
  not have this limit. If a device stays silent, look at the speaker symbol at the top right of the page.
- **Beware of loops.** The Starter sends a signal itself when it releases a marble. An automation or a program that
  answers a signal of the Starter by releasing another marble never ends. Neither does a program that switches a lamp
  whose automation starts the program again.
- **Choose an entity as the target of `event.received`, not the whole device.** Otherwise each signal counts twice: once
  for the kind of element and once for *Any element*.
- **Two Connects in one room share the elements.** Both hear every signal, and so do the programs of both. If one of
  them ends the bridge mode, the elements are unlocked for the other one too, until it refreshes.
- **Events may be `unknown` after a restart** if the Connect was not connected when Home Assistant stopped. The next
  signal fills them again, and automations are not affected.

## Troubleshooting

| Problem | What to do |
|---|---|
| The Connect is not discovered | Switch it on and close the app. Then go through [Check it](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/bluetooth.md#check-it): it shows whether your receiver can open connections and hears the Connect. |
| The connection test fails | Close the app on all phones and tablets. Check that the receiver has a free connection, under **Settings → Connectivity → Bluetooth → Adapters**. |
| The connection keeps dropping | Use regular batteries in the Connect instead of rechargeable ones, and move the receiver closer to the track, see [The right place](https://github.com/MrTomRocker/ha-marble-run/blob/main/docs/bluetooth.md#the-right-place). |
| An element does not react | Wake it up, and check that it is set to the color you send. |
| The app cannot connect | Turn the switch *Connection* off. |
| A speaker plays a moment of music or of an older sound after a sound | It goes on with its own queue, as players with HEOS from Denon and Marantz do, and is stopped right away. Empty the queue in the app of the manufacturer. |
| A media player is not offered for sounds | It accepts only songs of a service, channels or apps, see [Media players](#media-players). An Echo needs the integration *Alexa Devices*, and groups of them do not work. |
| A sound on an Echo comes late or is missing, and the log says `Too Many Requests` | Amazon got too many requests in a short time. Let the Echo play less often, or choose another media player. |
| An Echo says that it has trouble with a skill instead of playing a sound | Amazon could not fetch the sound from the internet. Try again later, see [Amazon Echo](#amazon-echo). |

Still stuck? Open the integration under **Settings → Devices & services**, choose **Enable debug logging** in the menu
and reproduce the problem. Then [open an issue](https://github.com/MrTomRocker/ha-marble-run/issues) with the log
and the diagnostics, which you download in the same menu. The diagnostics contain the last 50 signals of your track, but
no Bluetooth address and no names from your home. Check the log before you publish it.

Please do not contact Ravensburger about this integration.

## Removing the integration

1. Turn *Bridge mode all* off while the Connect is connected.
2. Go to **Settings → Devices & services → Marble Run for GraviTrax Connect** and delete the entry of the Connect.
3. If it came from the Marketplace, Home Assistant offers to uninstall it as well. If you installed it by hand, delete
   `config/custom_components/marble_run/`.
4. Restart Home Assistant.

This also deletes the programs of the Connect. Save those you want to keep as a file first.

## Contributing

Bug reports, recordings of new elements and pull requests are welcome, see
[CONTRIBUTING.md](https://github.com/MrTomRocker/ha-marble-run/blob/main/CONTRIBUTING.md).

## Credits and license

- The integration contains its own implementation of the protocol. What is known about it comes from Ravensburger's
  [GraviTrax-Connect](https://github.com/Ravensburger-Verlag-GmbH/GraviTrax-Connect) library (MIT License).
- The instruments in the sounds are from the sound font FluidR3 GM by Frank Wen and Toby Smithe ([MIT
  License](https://github.com/MrTomRocker/ha-marble-run/blob/main/custom_components/marble_run/frontend/sounds/LICENSE-FluidR3.txt)).
  The engines are [recordings](https://github.com/MrTomRocker/ha-marble-run/blob/main/custom_components/marble_run/frontend/sounds/RECORDINGS.txt)
  that Galarne, Ears68 and Josh Herman gave to the public domain.

Released under the [MIT License](https://github.com/MrTomRocker/ha-marble-run/blob/main/LICENSE).
