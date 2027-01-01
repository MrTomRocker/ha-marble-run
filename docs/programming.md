# Programming page

The page **Marble Run** in the sidebar is made for children: tap or drag blocks into a row, press *Start* and
watch a marble roll through the program. It appears with the first Connect, and nobody has to write an automation.

<p align="center">
  <img width="700" alt="The programming page: a row of blocks that releases a marble, waits for three green signals and flips a switch, with a marble on a rail below that shows the progress" src="https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/assets/programming.png">
</p>

[The first program](#the-first-program) · [Blocks](#blocks) · [How programs run](#how-programs-run) ·
[Tap a row](#tap-a-row) · [Stopwatches](#stopwatches) · [Lights, doors and buttons](#lights-doors-and-buttons-in-programs) ·
[Ideas](#ideas-to-build) · [Silence](#silence-on-one-device) · [Who can use the page](#who-can-use-the-page)

## The first program

1. Open **Marble Run** in the sidebar and choose **New program → Fanfare at the finish**. Every example is a
   program that you can change.
2. Set your elements to the colors in the blocks, or tap a block and choose the colors of your elements.
3. Press *Start*. The block that is running lights up, and the marble on the rail rolls along.
4. Now change something: put a *Pause* before the fanfare, choose *Applause* instead, or add a second row.

You cannot break anything. *Undo* takes back every change.

## Blocks

| Block | What it does |
|---|---|
| Send | Sends a color to a kind of element, or to all of them. The Cannon also has a weak shot. |
| Listen | Waits for a color from a kind of element, up to 20 times in a row. Also for the button of a Starter, a marble in the Color Detector (red, green, blue, silver or gold), or for [something at home](#lights-doors-and-buttons-in-programs). |
| Pause | Waits for 0.5 to 60 seconds. Signals that arrive in the meantime are not heard. |
| Sound | Plays one of twenty sounds, from a bell to a racing car: on every device on which the page is open, on [media players](#lights-doors-and-buttons-in-programs) that you share, or on both. *Set the volume* makes it louder or quieter. |
| Home | Switches something at home, see [below](#lights-doors-and-buttons-in-programs). |

## How programs run

- **A row starts** with the program, *whenever* a certain signal arrives, or only when somebody [taps
  it](#tap-a-row). One that starts with the program can start again at its end.
- **Up to six rows run at the same time**, so the track can do several things at once.
- **Elements obey only my program** turns on the [bridge mode](../README.md#bridge-mode) while the program runs. Colors
  that you locked yourself stay locked afterwards.
- **Programs run in Home Assistant.** They continue when the page is closed. One program runs at a time for each
  Connect; starting another one, on the page or by an automation, stops it.
- **With several Connects**, a bar at the top shows them all and what each of them is doing. Each has its own programs
  and its own things at home. *Copy the program* also copies to another Connect.
- **The sidebar shows whether a program runs:** its icon carries a play sign then, and a stop sign otherwise. With
  several Connects, one that runs is enough.
- **Changes are saved at once**, and *Undo* takes them back.
- **Save as a file** downloads the open program, to keep it or to share it. *New program → From a file* adds it again,
  also on another Connect or in another home. Existing programs are never overwritten. The file does not contain the
  names of things at home; they have to be chosen again.
- **Automations can start a program**, see [Actions](../README.md#start-program-and-stop-program).

**When the Connect is switched off or out of reach**, the program takes a break: nothing new begins, and what happens at
home in the meantime is ignored, so nothing is released late. If the Connect is back within 20 seconds, the program goes
on. Otherwise it stops.

A program also stops when Home Assistant restarts and when you turn the switch *Connection* off. It never starts again
by itself. If you want that, use an automation that waits for *Connected* and [starts the
program](../README.md#start-program-and-stop-program).

## Tap a row

The first block of a row has two halves. The right one shows how the row starts, tap it to change that. The left one is
a **▶ that runs the row at once**, whatever it waits for:

| The program | What ▶ does |
|---|---|
| is stopped | Only this row runs, once. You can tap other rows while it does. When the last one is finished, the program ends. |
| is running | The row runs as if its signal had arrived. A row that started with the program and is finished runs once more. |

While a row is running, its ▶ is pale and does nothing, so taps do not pile up.

**A remote control for the track:** let rows start with *Only when you tap it*. They leave *Start* alone and wait for
your finger, as often as you like: one row fires the Cannon, one plays the fanfare, one switches the lamp.

**On a keyboard**, the keys 1 to 6 do the same as the ▶ of the row with this number. They are off while you write or
choose something.

A stopwatch has no ▶, because a time that somebody starts by hand would spoil the record. At home, a row may do what the
account may do that started the program or, if it was stopped, tapped the first row.

## Stopwatches

How long does a marble take from the start to the finish? **Another stopwatch** adds a row that measures it, again and
again while the program runs. The example *Measure the time* is a program with nothing else in it.

<p align="center">
  <img width="700" alt="A program with two stopwatches: each shows from what to what it measures, the time that is running, the record, the last time and how often it measured" src="https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/assets/stopwatch.png">
</p>

- **From and To** say when the clock starts and stops: at a signal of the track, or at something at home, for example
  when a door opens and closes.
- **For lap times**, choose the same for *From* and *To*. Every marble then ends a lap and begins the next one.
- **Tap the clock** to see the record, the average and the last ten times. *Clear the times* begins anew.
- **Blocks behind the clock** run after each time. Under *When?*, a block can wait for a new record, for example a
  fanfare. The first time is always a record.
- **Several stopwatches** can run at the same time, together with other rows, up to six in all.
- **If the clock starts twice** before it stops, the last start counts. That happens when a marble gets lost.
- **If the connection is lost**, the time that is running is dropped: the marble may have arrived without anybody
  noticing. Whatever takes longer than an hour does not count either.
- **The times stay** when the program stops and when Home Assistant restarts. If you change *From* or *To*, the clock
  begins anew; change it back, and the old times are there again.
- **Tenths of a second** are as exact as it gets, because Bluetooth delays every signal a little differently.
- **A Cannon** only reports shots of its own button. If Home Assistant fires it, no clock notices.

Home Assistant shows the latest time in the sensor *Stopwatch*. Its attributes say which `program` it was and in which
`row`, whether the time is a new `record`, what the `best` time is and the `count` of all times. This automation
announces every new record:

```yaml
alias: Marble run record
triggers:
  - trigger: state
    entity_id: sensor.gravitrax_connect_1234_stopwatch
conditions:
  - condition: state
    entity_id: sensor.gravitrax_connect_1234_stopwatch
    attribute: record
    state: true
actions:
  - action: tts.speak
    target:
      entity_id: tts.piper
    data:
      media_player_entity_id: media_player.living_room
      message: "New record: {{ states('sensor.gravitrax_connect_1234_stopwatch') }} seconds!"
```

## Lights, doors and buttons in programs

A marble arrives and the lamp turns purple, or a button on the wall releases a marble: Programs can also use what you
share with them. Nothing is shared at first, an adult chooses it in the [options](../README.md#options) of the Connect.

| Shared | What the block *Home* can do | What *Listen*, *whenever* and a stopwatch can wait for |
|---|---|---|
| Light | on, off, toggle, one of eight colors if the light has them, each with a brightness if it can be dimmed | turns on, turns off, changes |
| Switch, toggle helper | on, off, toggle | turns on, turns off, changes |
| Fan | on, off, toggle | turns on, turns off, changes |
| Cover, such as a shutter, a blind or an awning | open, close, stop, toggle | opens, is closed, changes |
| Scene, script | start | – |
| Button, button helper | press | pressed |
| Remote or doorbell (event) | – | pressed |
| Door, window or opening sensor | – | opens, closes, changes |
| Motion, occupancy or presence sensor | – | motion, all quiet, changes |
| Media player that can play files, and an Echo | –, but the block *Sound* can play on it | – |

- **There are three ways to share, and they add up:** *Share all of it*, *Share rooms* (the areas of Home Assistant) and
  *Share individually*. The first two share everything in this table, also what is added or moved there later. Hidden
  entities and those that are only settings or diagnostics are left out; choose them individually if you need them.
- **With more than twelve things**, the page offers a search and shows them by kind.
- **Nothing else can be shared**, in particular no locks, no motorized doors, gates and garage doors, no heating or
  alarms, and no buttons that restart or update something.
- **This only works if Home Assistant knows what a thing is.** A door opener or a restart that is an ordinary button,
  switch or script looks like any other, so *Share all of it* and *Share rooms* include it. Everyone who uses the page
  can then trigger it. Look at what is in a room before you share it.
- **A script runs on its own.** The program starts it and goes on without waiting for its end.
- **It only works while the program runs.** To start a program itself with a button at home, use an
  [automation](ideas.md#a-button-starts-a-program).
- **A block with a question mark** needs a new choice, because the thing is not shared any more or was renamed. The
  program does not start until then.
- ***Changes* means either of the two**, for example a door that opens or closes. Another brightness or color of a light
  does not count, and neither does a cover that stops on its way.
- **A connection that comes and goes is no signal.** If something becomes unavailable or unknown, or is back again,
  nothing happens in the program, even if a door was closed in the meantime.
- **If something does not answer**, the program goes on without it and the page says so.
- **Lights do not flicker.** A program changes the same thing at most five times a second.
- **The brightness of a light stays as it is**, unless *Set the brightness* is ticked in the block. With *toggle* it
  applies when the light turns on.
- **The volume of a media player stays as it is**, unless *Set the volume* is ticked in the block. Then it is set before
  the sound, and stays that way afterwards.
- **A sound can come from several places at once:** choose as many as you like under *Where should it play?*. They do not
  start at exactly the same moment. For several speakers in one room, share a group of the manufacturer if there is one:
  only those play in sync.
- **Some televisions and other players are not offered for sounds.** They do not accept files, only songs of a service,
  channels or apps.
- **An Echo gets the sounds from the internet** and starts about a second later, now and then five, see
  [Amazon Echo](../README.md#amazon-echo). Groups of them are not offered, only single ones.
- **All other media players get the sound from Home Assistant**, so they have to reach its [internal
  address](https://www.home-assistant.io/docs/configuration/basic/). Some start with a delay; the marbles do not wait
  for them. If sounds come faster than a player can start them, it skips to the newest one. Music that is playing may be
  interrupted, depending on the player.
- **Some players go on with their own queue after a sound**, those with HEOS from Denon and Marantz for example. Older
  sounds wait there too. If such a player was silent before, it is stopped as soon as it goes on, at the latest a second
  after the sound. You may hear the first moment of what comes next. To avoid that, empty the queue in the app of the
  manufacturer. Music that was playing before the sound is left alone.

## Ideas to build

| Program | How |
|---|---|
| **Relay race** | Send *Starter red*, listen for *Finish Trigger red*, send *Starter blue*, and so on. One marble starts when the last one has arrived. |
| **Rocket launch** | Sound *Countdown*, pause 2 seconds, send *Cannon red*, sound *Applause* |
| **Every third marble** | Listen for *Trigger green* three times, send *Switch green*, start again |
| **Sound track** | One row for each Trigger, each with its own sound: *whenever Trigger red → Bell*, *whenever Trigger blue → Drum* |
| **Disco** | Three rows: *whenever red from Anyone → lamp red*, the same with green and blue |
| **Secret agent** | *Whenever the door opens → Cannon, Whistle* |
| **Traffic light** | Lamp green, listen for a marble, lamp red, pause, start again |
| **Race day** | Sound *Countdown*, send *Starter red*, sound *Full throttle*, and a stopwatch next to it |
| **Remote control** | Three rows that start *only when you tap it*: *Cannon red*, *Starter green*, sound *Applause* |
| **Good night** | Lamp off, sound *Slide*, one last marble |

More ideas, also for automations: [Ideas](ideas.md).

## Silence on one device

The speaker symbol at the top right turns off the sound of the page on this device, for example on a phone that is only
used to watch. The browser remembers it. Other devices and media players keep playing.

## Who can use the page

Accounts without administrator rights can use the page as well, as long as they may control the entities of the Connect.
Everyone can hide it from their own sidebar.

To hide it for all, turn off *Show the programming page* in the [options](../README.md#options) of the Connect. With
several Connects, the page keeps showing the others. Nothing is lost: The programs are still there when you turn it on
again, a running one continues, and automations can still start them. This hides the page, it does not take away any
rights: whoever may control the entities of the Connect can still do so.
