# Bluetooth: what you need and how to set it up

The Connect speaks Bluetooth Low Energy. Home Assistant needs one receiver near the track that can **open a connection**
to it. Many devices can only listen, and those are not enough. This page helps you to choose a receiver, set it up and
check it.

[Which one to take](#which-one-to-take) · [What works](#what-works-and-what-does-not) · [Bluetooth in the Home Assistant
machine](#bluetooth-in-the-home-assistant-machine) · [ESP32 as a proxy](#an-esp32-as-a-bluetooth-proxy) · [Check
it](#check-it) · [The right place](#the-right-place) · [When it does not work](#when-it-does-not-work)

## Which one to take

| Your situation | Take |
|---|---|
| You already have an ESPHome Bluetooth proxy near the track | Nothing to buy. [Check](#check-it) that it has a free connection. |
| Home Assistant runs in the same room as the track | The Bluetooth of that machine, or a USB adapter |
| Home Assistant runs somewhere else: basement, cabinet, server | An ESP32 as a Bluetooth proxy next to the track. It costs little and needs no soldering. |
| You only have Shelly devices as proxies | An ESP32 or an adapter in addition. The Shelly devices may stay as they are. |

If you are not sure, take the ESP32. You can put it where the track is, and it is what this integration was tested with.

## What works and what does not

| Receiver | Works | Good to know |
|---|---|---|
| Bluetooth built into the Home Assistant machine, such as a Raspberry Pi or a mini PC | yes | Short range, often blocked by a metal case |
| USB Bluetooth adapter | yes | Choose one from the [list of Home Assistant](https://www.home-assistant.io/connectivity/bluetooth/). Some popular ones are on its list of adapters that do not work. |
| **ESP32 with ESPHome** | **yes** | Recommended, three connections at the same time |
| Ready-made proxies based on ESPHome, for example with Ethernet | yes | Compare the [ESPHome list](https://esphome.io/projects/?type=bluetooth) |
| Raspberry Pi Pico W or Pico 2 W with ESPHome | yes, according to ESPHome | Up to three connections. Not tested with this integration. |
| Shelly devices | **no** | They only pass on what they hear. |
| SMLIGHT SLZB devices, Ruuvi Gateway | **no** | They only pass on what they hear. |
| ESPHome on BK72xx or LN882x chips | **no** | They only pass on what they hear. |
| Gateways that send Bluetooth to MQTT | **no** | Home Assistant cannot use them as a Bluetooth receiver. |
| Zigbee, Thread and Z-Wave sticks | **no** | A different radio |
| Phones, tablets, Echo and Google Nest speakers | **no** | They do not lend their Bluetooth to Home Assistant. |

**Your receiver is not in the table?** Home Assistant tells you: go to **Settings → Connectivity → Bluetooth →
Adapters**. A receiver that works shows its connections, for example *0/3 connections*. One that does not says *Can
listen for Bluetooth broadcasts but cannot connect to devices*.

Receivers that only listen do no harm. Home Assistant picks one that can connect by itself.

## Bluetooth in the Home Assistant machine

1. **Plug in the USB adapter**, if the machine has no Bluetooth of its own. Use a USB extension cable and a USB 2.0
   port: USB 3.0 ports and cables disturb the radio.
2. **Prepare the system**, depending on how you installed Home Assistant:
   - *Home Assistant OS:* nothing to do.
   - *Home Assistant OS in a virtual machine:* pass the USB adapter on to the virtual machine, in the settings of your
     virtualization software.
   - *Container:* the host needs BlueZ, and the container needs access to it, see below.
3. **Add it:** go to **Settings → Devices & services**. Home Assistant has usually discovered the adapter as
   *Bluetooth*. Choose **Add**. If it is not there, restart Home Assistant once.
4. [Check it](#check-it).

For the container, add this to your Compose file and create the container again with `docker compose up -d`. A restart
is not enough.

```yaml
services:
  homeassistant:
    volumes:
      - /run/dbus:/run/dbus:ro
    cap_add:
      - NET_ADMIN
      - NET_RAW
```

The [Bluetooth integration](https://www.home-assistant.io/integrations/bluetooth/) has all the details and the versions
of BlueZ and Linux it needs.

## An ESP32 as a Bluetooth proxy

A small board next to the track receives Bluetooth and passes it on to Home Assistant over your network. The software is
[ESPHome](https://esphome.io), which is free and made for Home Assistant.

**You need**

- an ESP32 board with a USB port. Any development board with a plain ESP32 will do. The ESP32-C3 has a single core that
  has to share its time between Wi-Fi and Bluetooth, so choose another one if you have to buy it.
- a USB cable that carries data. Many charging cables do not.
- a USB power supply next to the track
- for the installation, a computer with Chrome or Edge

### From the browser, without any configuration

This works with a plain ESP32 and with the ready-made boards on the list.

1. Connect the board to the computer.
2. Open [esphome.io/projects](https://esphome.io/projects/?type=bluetooth) and choose **Generic ESP32**, or your board.
3. Start the installation, choose the port of the board and wait until it is done.
4. In the same window, choose **Connect to Wi-Fi** and enter your network. It has to be 2.4 GHz. Boards with Ethernet
   skip this step and only need their cable.
5. Unplug the board and power it next to the track.
6. In Home Assistant, go to **Settings → Devices & services**. The proxy shows up as discovered. Choose **Add**.
7. [Check it](#check-it).

### With your own configuration

For an ESP32-S3 and other boards, or if you already manage devices in the *ESPHome Device Builder*. Create a device
there and use this:

```yaml
esphome:
  name: marble-run-proxy
  friendly_name: Marble run proxy

esp32:
  variant: esp32  # or esp32s3
  framework:
    type: esp-idf

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password

logger:
api:
ota:
  - platform: esphome

esp32_ble_tracker:

bluetooth_proxy:
  active: true
```

- **`active: true` is what matters.** It allows connections. On an ESP32 it is the default today, so an existing proxy
  only needs a change if it says `active: false`.
- **The board may have other jobs as well**, such as reading sensors or an energy meter. Only a voice assistant should
  get a board of its own: [ESPHome warns](https://esphome.io/components/voice_assistant/) of crashes when it shares one
  with Bluetooth.
- **Three connections at a time** are the default. A Connect uses one of them all the time. If you need more, a board
  with Ethernet can do four: set `connection_slots: 4`, and `max_connections: 4` under `esp32_ble`.

The [ESPHome documentation](https://esphome.io/components/bluetooth_proxy/) has examples for boards with Ethernet.

## Check it

Do this before you add the Connect. It takes a minute and tells you where a problem is.

1. **Can the receiver connect?** Open **Settings → Connectivity → Bluetooth → Adapters**. Your receiver has to be there,
   and it has to show connections with at least one free: *0/3 connections* is good, *3/3 connections* is full.
2. **Does it hear the Connect?** Switch the Connect on and close the GraviTrax POWER app on all phones and tablets. Then
   open the list of advertisements, on the same page or with this button:

   [![Open the Bluetooth advertisement monitor of your Home Assistant.](https://my.home-assistant.io/badges/bluetooth_advertisement_monitor.svg)](https://my.home-assistant.io/redirect/bluetooth_advertisement_monitor/)

   Look for the name **GravitraxConnect**. The column *Source* shows which receiver hears it.
3. **Is it close enough?** The column *RSSI* shows how strong the signal is. The closer to zero, the better. As a rule
   of thumb:

   | RSSI | Meaning |
   |---|---|
   | −40 to −70 | good |
   | −70 to −85 | works, but moving the receiver closer is better |
   | below −85 | expect interruptions |

Everything fine? Then [add the Connect](../README.md#getting-started).

## The right place

- **In the same room as the track**, one to five meters away and in plain view if possible.
- **Not next to a router**, a switch or a TV, and not in a metal cabinet. ESPHome recommends three meters to network
  equipment.
- **One receiver is enough.** With several, Home Assistant takes the best one when it connects and stays with it until
  the connection ends. After you moved the track to another room, turn the switch *Connection* off and on once.
- **One proxy serves one Home Assistant.** If a second Home Assistant uses the same proxy, it takes it away from the
  first one.
- **A Connect is always connected** and keeps one connection of the receiver for itself. If other devices need it, or to
  save the batteries of the Connect, turn the switch *Connection* off while nobody plays.

## When it does not work

| Problem | What to do |
|---|---|
| The receiver is missing under *Adapters* | For a proxy: add it under **Settings → Devices & services**, and check that it is powered and in the same network. For a USB adapter: restart Home Assistant, and compare the list of adapters that do not work. |
| *Can listen for Bluetooth broadcasts but cannot connect to devices* | This receiver cannot be used for the Connect. For an ESPHome proxy, check for `active: false` under `bluetooth_proxy`. |
| *GravitraxConnect* does not show up | Is the Connect on, is the app closed everywhere, is another Home Assistant connected to it? Then hold the Connect right next to the receiver. If it shows up now, the distance was the problem. |
| It shows up in the monitor, but Home Assistant does not discover it | Look at *Source*. If only receivers that cannot connect hear it, you need another one, or a better place for the one you have. |
| It shows up and disappears again | Set the scanning mode to *Auto* or *Active*: for a proxy with **Configure** of its ESPHome entry, for an adapter with the cogwheel next to it under *Adapters*. |
| Setting up fails with *The connection failed* | All connections are in use, or the app is faster. Close the app, look at *Adapters* for a free connection and try again. |
| The connection drops again and again | Move the receiver closer, and use regular batteries in the Connect instead of rechargeable ones. Restart the proxy. |
| Home Assistant shows a repair for the Bluetooth adapter | Follow it. Usually permissions of the container are missing, or the adapter has to be unplugged once. |

More help: [Troubleshooting](../README.md#troubleshooting).
