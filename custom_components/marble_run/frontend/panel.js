/* The programming page of the Marble Run integration.
 *
 * Plain JavaScript without a build step. Everything runs in Home Assistant, this
 * page only edits programs and shows what they do. Text only ever gets into the page
 * as text, never as HTML.
 */

const DOMAIN = "marble_run";
const COLORS = ["red", "green", "blue"];
const TARGETS = {
  all: "stone:all",
  starter: "stone:starter",
  switch: "stone:switch",
  lever: "stone:lever",
  sound: "stone:sound",
  cannon: "stone:cannon",
  cannon_low_shot: "stone:cannon_low_shot",
};
const SOURCES = {
  trigger: "stone:trigger",
  finish: "stone:finish",
  starter: "stone:starter",
  starter_pressed: "stone:starter_pressed",
  remote: "stone:remote",
  color_sensor: "stone:color_sensor",
  silver: "stone:silver",
  gold: "stone:gold",
  cannon: "stone:cannon",
  any: "stone:any",
};
// What some elements tell or do in more than one way. The first one is the ordinary way.
const VARIANTS = {
  starter: ["starter", "starter_pressed"],
  color_sensor: ["color_sensor", "silver", "gold"],
  cannon: ["cannon", "cannon_low_shot"],
};
// These marbles have no color of the track, so there is none to choose.
const COLORLESS = ["silver", "gold"];
const ELEMENTS = Object.fromEntries(
  Object.entries(VARIANTS).flatMap(([element, variants]) => variants.map((variant) => [variant, element])),
);
/** Whether a signal is about a marble, and its color that of the marble. */
const ofMarble = (source) => VARIANTS.color_sensor.includes(source);
const SOUNDS = {
  roll: "stone:roll",
  clack: "stone:clack",
  slide: "stone:slide",
  whoosh: "mdi:weather-windy",
  cannon: "stone:cannon",
  boing: "stone:boing",
  bell: "mdi:bell-ring",
  pling: "mdi:star-four-points",
  whistle: "mdi:whistle",
  laser: "mdi:flash",
  drum: "stone:drum",
  drumroll: "stone:drumroll",
  countdown: "mdi:traffic-light",
  v8: "mdi:engine",
  race_car: "mdi:car-sports",
  race: "mdi:racing-helmet",
  gears: "mdi:speedometer",
  fanfare: "mdi:trumpet",
  applause: "mdi:hand-clap",
  oops: "mdi:emoticon-sad",
};
// The pictures of the programs: the color behind them, and what is on it.
const PICTURES = {
  track: ["#2f6d86"],
  loop: ["#7a5cc4"],
  jump: ["#4d8f5b"],
  spiral: ["#285a75"],
  tower: ["#c0583f"],
  chain: ["#b5508a"],
  cannon: ["#5b9aa8"],
  volcano: ["#3b3f73"],
  magnet: ["#2c7c78"],
  stopwatch: ["#1f8a86"],
  flag: ["#d9713c"],
  trophy: ["#4a4f9e"],
  disco: ["#4b3a86"],
  rocket: ["#33508f", "mdi:rocket-launch", "#ffffff"],
  star: ["#8c5bb8", "mdi:star", "#ffd76a"],
  crown: ["#a8445f", "mdi:crown", "#ffd76a"],
  robot: ["#4c6173", "mdi:robot-happy", "#a9ecdf"],
  ghost: ["#5a4a94", "mdi:ghost", "#ffffff"],
  pirate: ["#39424e", "mdi:pirate", "#ffffff"],
  unicorn: ["#c767a8", "mdi:unicorn", "#ffffff"],
  cat: ["#cf7a3a", "mdi:cat", "#fff1d6"],
  dog: ["#8a6242", "mdi:dog", "#ffe3bd"],
  rabbit: ["#6f9a4d", "mdi:rabbit", "#ffffff"],
  heart: ["#7d3f78", "mdi:heart", "#ff9db5"],
};
// What an adult has shared from home. A tile shows what is done or what happens.
const KINDS = {
  light: "mdi:lightbulb",
  switch: "mdi:power-plug",
  fan: "mdi:fan",
  cover: "mdi:window-shutter",
  scene: "mdi:palette",
  script: "mdi:script-text",
  button: "mdi:gesture-tap-button",
  door: "mdi:door",
  motion: "mdi:motion-sensor",
  speaker: "mdi:speaker",
};
const CHANGES = {
  light_on: "mdi:lightbulb-on",
  light_off: "mdi:lightbulb-off-outline",
  switch_on: "mdi:power-plug",
  switch_off: "mdi:power-plug-off-outline",
  fan_on: "mdi:fan",
  fan_off: "mdi:fan-off",
  cover_on: "mdi:window-shutter-open",
  cover_off: "mdi:window-shutter",
  door_on: "mdi:door-open",
  door_off: "mdi:door-closed",
  motion_on: "mdi:motion-sensor",
  motion_off: "mdi:motion-sensor-off",
  button_pressed: "mdi:gesture-tap-button",
  changed: "mdi:swap-horizontal",
};
const DEEDS = {
  on: "mdi:power-on",
  off: "mdi:power-off",
  toggle: "mdi:swap-horizontal",
  color: "mdi:palette",
  start: "mdi:play",
  open: "mdi:arrow-up-bold",
  close: "mdi:arrow-down-bold",
  stop: "mdi:stop",
  press: "mdi:gesture-tap",
};
const TINTS = {
  red: "#e5322d",
  orange: "#f58220",
  yellow: "#f7cf1d",
  green: "#2aa84f",
  blue: "#1b6fd6",
  purple: "#8a3ffc",
  pink: "#f06bb2",
  white: "#ffffff",
};
const VERBS = {
  send: "mdi:bullhorn",
  wait: "mdi:ear-hearing",
  pause: "mdi:timer-sand",
  sound: "mdi:music-note",
  act: "mdi:home",
};
const NEW_BLOCK = {
  send: { type: "send", target: "starter", color: "red" },
  wait: { type: "wait", source: "trigger", color: "red", count: 1 },
  pause: { type: "pause", seconds: 2 },
  sound: { type: "sound", sound: "bell" },
  act: { type: "act", thing: null, deed: "on" },
};
// From what to what a new stopwatch measures, and how often its face moves on.
const NEW_STOPWATCH = {
  start: { source: "starter", color: "any" },
  stop: { source: "finish", color: "any" },
  repeat: false,
  blocks: [],
};
const TICK = 100;
const MAX_ROWS = 6;
// Whether there is a mouse, and with it most likely a keyboard. The style asks the same.
const KEYBOARD = matchMedia("(hover: hover) and (pointer: fine)");
const MAX_BLOCKS = 40;
const MAX_COUNT = 20;
const MAX_NAME_LENGTH = 40;
// What marks a file as a program. A file is what is stored, without the ID.
const FILE_FORMAT = "marble_run.program";
const FILE_VERSION = 1;
const MAX_FILE_SIZE = 100000;
const SAVE_DELAY = 500;
const RETRY_DELAY = 2000;
const SHARE_DELAY = 100;
// How long the page waits for its next frame. Until then it goes on as if it were seen.
const FAREWELL = 1000;
const DRAG_DISTANCE = 8;
const HOLD_TIME = 220;
const SCROLL_EDGE = 48;
const MAX_UNDO = 50;
const SMALL = 900;
const PHONE = 500;
// Where the browser remembers which Connect was chosen last.
const CHOICE = `${DOMAIN}.connect`;
// Where it remembers that this device should be silent.
const MUTED = `${DOMAIN}.muted`;
// In percent. The files are loud enough for speakers across the room.
const VOLUME = 50;
const BRIGHTNESS = 50;
const LEVEL_STEP = 5;
// The deeds after which a lamp may be on.
const LIT = ["on", "toggle", "color"];
// So many things at home are shown at once. If there are more, they can be searched, and
// none of them is chosen before somebody does it.
const FEW = 12;

const send = (color, target) => ({ type: "send", target, color });
const wait = (color, source, count = 1) => ({ type: "wait", source, color, count });
const EXAMPLES = {
  laps: {
    icon: "flag",
    rows: [
      {
        start: null,
        repeat: true,
        blocks: [
          send("red", "starter"),
          wait("green", "trigger", 3),
          send("blue", "switch"),
          wait("red", "finish"),
          send("blue", "switch"),
        ],
      },
    ],
  },
  chain: {
    icon: "chain",
    rows: [
      {
        start: null,
        repeat: false,
        blocks: [
          send("red", "starter"),
          wait("red", "finish"),
          send("red", "starter"),
          wait("red", "finish"),
          send("red", "starter"),
        ],
      },
    ],
  },
  fanfare: {
    icon: "trophy",
    rows: [
      { start: null, repeat: false, blocks: [send("red", "starter")] },
      {
        start: { source: "trigger", color: "any" },
        repeat: false,
        blocks: [{ type: "sound", sound: "pling" }],
      },
      {
        start: { source: "finish", color: "any" },
        repeat: false,
        blocks: [{ type: "sound", sound: "fanfare" }],
      },
    ],
  },
  time: {
    icon: "stopwatch",
    // The track does what it always does, only the time is measured.
    exclusive: false,
    rows: [{ ...NEW_STOPWATCH, blocks: [{ type: "sound", sound: "fanfare", record: true }] }],
  },
};

// Pictures of the elements, drawn for this page after what they do. A path is a string, or
// one with attributes. The size of the drawing area is 48 by 48.
const FAINT = { opacity: ".38" };
const line = (width, more) => ({
  fill: "none",
  stroke: "currentColor",
  "stroke-width": width,
  "stroke-linecap": "round",
  "stroke-linejoin": "round",
  ...more,
});
const ball = (x, y, r) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0z`;
const hexagon = (x, y, r) => {
  const [half, side] = [r / 2, r * 0.866];
  return `M${x} ${y - r}l${side} ${half}v${r}l${-side} ${half}l${-side} ${-half}v${-r}z`;
};
const button = (x, y) => [hexagon(x, y, 11.5) + ball(x, y, 4.5), { "fill-rule": "evenodd" }];
// The color comes from the style, so that it is the one of the signals.
const colored = (color) => [
  [ball(24, 24, 18), { class: color }],
  [ball(24, 24, 18), { fill: "#000", opacity: ".25" }],
  [ball(22.5, 22.5, 15.5), { class: color }],
  [ball(17, 16, 4.5), { fill: "#fff", opacity: ".85" }],
];
const marble = (color, shade) => [
  [ball(24, 24, 18), { fill: shade }],
  [ball(22.5, 22.5, 15.5), { fill: color }],
  [ball(17, 16, 4.5), { fill: "#fff", opacity: ".85" }],
];
const GROUND = ["M3 39l10-5h22l10 5l-10 6H13z", FAINT];
const BARREL = "M12 14h12l7-4v26l-7-4H12a9 9 0 0 1 0-18z";
const TILE = [hexagon(24, 24, 22), FAINT];
const COMB = [
  [24, 24],
  [10, 24],
  [38, 24],
  [17, 11.9],
  [31, 11.9],
  [17, 36.1],
  [31, 36.1],
].map(([x, y]) => hexagon(x, y, 7.2));
const DRUM = [
  "M7 24V36q0 7 17 7t17-7V24q-3 6-17 6T7 24z",
  ["M7 22.5a17 6 0 1 0 34 0a17 6 0 1 0-34 0z", line(3)],
  ["M10 6L21 20M38 6L27 20", line(3.5)],
];
const STONES = {
  connect: [
    TILE,
    ball(24, 24, 4),
    ["M16.5 31.5a10.6 10.6 0 0 1 0-15M31.5 16.5a10.6 10.6 0 0 1 0 15", line(3.5)],
  ],
  all: COMB,
  any: [COMB[0], ...COMB.slice(1).map((path) => [path, FAINT])],
  starter: [GROUND, ["M10 38V21a14 14 0 0 1 28 0V38", line(4)], ball(24, 30, 7)],
  starter_pressed: [
    GROUND,
    ["M11 38V32a13 13 0 0 1 26 0V38", line(4)],
    ["M24 3V13M17 8l7 7l7-7", line(4.5)],
    ball(24, 33, 5),
  ],
  switch: [TILE, ["M24 30Q24 22 36 15", line(6, FAINT)], ["M24 42V32Q24 22 12 15", line(6)]],
  lever: [
    GROUND,
    "M22 25l8 15H14z",
    ["M7 36L37 18", line(5.5)],
    ball(38, 8.5, 6),
    ["M25 14Q26 7 30 4", line(3.5, FAINT)],
  ],
  cannon: [
    GROUND,
    BARREL,
    ball(41, 23, 6),
    ["M36 11h7M36 35h7", line(3.5, FAINT)],
  ],
  cannon_low_shot: [
    GROUND,
    BARREL,
    ball(40, 35, 6),
    ["M35.5 20Q40.5 20.5 41 25", line(3.5, FAINT)],
  ],
  sound: [
    TILE,
    "M11 19h6l8-7v24l-8-7h-6z",
    ["M30 18a9 9 0 0 1 0 12M34.5 13.5a15 15 0 0 1 0 21", line(3.5)],
  ],
  trigger: [
    ["M3 42H45", line(5, FAINT)],
    ["M11 41V28a13 13 0 0 1 26 0V41", line(5)],
    ["M13 9.5a17 17 0 0 1 22 0", line(3.5)],
    ball(24, 33, 6),
  ],
  finish: [
    GROUND,
    ["M14 38V6", line(4.5)],
    ["M16 5h26v18H16z", FAINT],
    "M16 5h8.7v6H16zM33.3 5H42v6h-8.7zM24.7 11h8.6v6h-8.6zM16 17h8.7v6H16zM33.3 17H42v6h-8.7z",
    ball(31, 33, 6),
  ],
  remote: [button(13.5, 13.5), button(34.5, 13.5), button(24, 33.5)],
  color_sensor: [
    ["M3 43H45", line(4, FAINT)],
    "M4 41V24a20 20 0 0 1 40 0V41H34V28a10 10 0 0 0-20 0V41z",
    [ball(10.8, 20, 3.8), { class: "red" }],
    [ball(24, 11, 3.8), { class: "green" }],
    [ball(37.2, 20, 3.8), { class: "blue" }],
    ball(24, 35, 5.5),
  ],
  roll: [
    ["M3 42H45", line(5, FAINT)],
    [ball(30, 27, 9.5), line(5)],
    ball(26.5, 23.5, 2.6),
    ["M4 19H15M2 27H13M6 35H16", line(3.5, FAINT)],
  ],
  clack: [
    ["M3 43H45", line(4.5, FAINT)],
    ["M4 17Q11 17 13 38Q19 13 26 38Q30.5 24 35 38", line(3, { "stroke-dasharray": "0.1 5.4" })],
    ball(39.5, 34, 6),
  ],
  slide: [
    ["M8 43V19M8 27h8M8 35h12", line(3.5, FAINT)],
    ["M7 18h8Q20 18 23 26Q27 38 44 38", line(5.5)],
    ball(12, 9, 6),
  ],
  boing: [["M12 43H36", line(5, FAINT)], ["M15 38L33 32L15 26L33 20L15 14", line(4.5)], ball(24, 6.5, 5.5)],
  drum: DRUM,
  drumroll: [...DRUM, ["M3 13V20M45 13V20", line(3.5)]],
  red: colored("red"),
  green: colored("green"),
  blue: colored("blue"),
  silver: marble("#c3cad2", "#8d97a3"),
  gold: marble("#f3c14b", "#c78d1c"),
};

// What is on the pictures of the programs, as far as Home Assistant has nothing like it.
const GOLD = "#f6c667";
const WOOD = "#c98a3c";
const CREAM = "#fff8ec";
const SAND = "#ffd98a";
const NIGHT = "#22303d";
const SHADOW = { transform: "translate(0 1.6)" };
const DOTS = { "stroke-dasharray": "0.1 5.2" };
const stroke = (color, width, more) => ({ ...line(width, more), stroke: color });
const steel = (x, y, r) => [
  [ball(x, y, r), { fill: "#8b98a6" }],
  [ball(x - r * 0.1, y - r * 0.12, r * 0.84), { fill: "#d5dce3" }],
  [ball(x - r * 0.34, y - r * 0.38, r * 0.27), { fill: "#fff" }],
];
const rail = (path, width = 5) => [
  [path, stroke(WOOD, width, SHADOW)],
  [path, stroke(GOLD, width)],
];
const domino = (x, angle, fill) => [
  "M-2.6-22h5.2v22h-5.2z",
  { fill, transform: `translate(${x} 40) rotate(${angle})` },
];
const SPIRAL = `M${Array.from({ length: 61 }, (_, i) => {
  const [angle, r] = [(i / 24) * 2 * Math.PI - 0.9, 18.5 - i * 0.24];
  return `${(24 + r * Math.cos(angle)).toFixed(1)} ${(24.5 + r * Math.sin(angle)).toFixed(1)}`;
}).join("L")}`;
const ART = {
  track: [...rail("M7 14L31 19"), ...rail("M41 25L17 30"), ...rail("M7 37L41 41"), ...steel(15, 9, 5.6)],
  loop: [...rail("M4 41H44"), ...rail("M24 41a14.5 14.5 0 1 1 .1 0"), ...steel(32, 21, 5.4)],
  jump: [
    ...rail("M4 14Q7 38 23 29"),
    ...rail("M33 41H45"),
    ["M26.5 23.5Q29 17 32 14.5", stroke(CREAM, 2.8, DOTS)],
    ["M40.5 18.5Q42.5 25 42.5 34", stroke(CREAM, 2.8, { ...DOTS, opacity: ".45" })],
    ...steel(36.5, 12, 5.8),
  ],
  spiral: [
    [ball(24, 24.5, 4), { fill: NIGHT }],
    [SPIRAL, stroke(WOOD, 4.4, SHADOW)],
    [SPIRAL, stroke(GOLD, 4.4)],
    ...steel(35, 9.5, 5.8),
  ],
  tower: [
    ["M5 20h12v23H5z", { fill: CREAM }],
    ["M18 28h12v15H18z", { fill: SAND }],
    ["M31 36h12v7H31z", { fill: CREAM }],
    ["M5 27.5h12M5 35.5h12M18 35.5h12", stroke(NIGHT, 1.6, { opacity: ".35" })],
    ["M18.5 13Q24 15 24 22M29 21Q36 21 36.5 29", stroke(CREAM, 2.6, DOTS)],
    ...steel(11, 13.5, 5.8),
  ],
  chain: [
    ["M4 42H44", stroke(WOOD, 4)],
    domino(19, 38, CREAM),
    domino(27, 22, SAND),
    domino(34, 7, CREAM),
    domino(41, 0, SAND),
    ...steel(10, 34, 6),
  ],
  cannon: [
    ["M8 27L28 13l7 10l-20 14a8.5 8.5 0 0 1-7-10z", { fill: NIGHT }],
    ["M26 12L36.5 25", stroke("#4c6173", 4.5)],
    [ball(15, 37, 7), { fill: WOOD }],
    [ball(15, 37, 3), { fill: GOLD }],
    [`${ball(35.5, 14.5, 3.4)}${ball(40.5, 19, 2.6)}${ball(32.5, 7.5, 2.2)}`, { fill: CREAM, opacity: ".85" }],
    ...steel(41.5, 8.5, 5.4),
  ],
  volcano: [
    ["M18 20h12l14 23H4z", { fill: "#6b4a3f" }],
    ["M17 20h14l4 7l-4 5l-3-4l-4 8l-4-9l-4 4l-3-5z", { fill: "#ff8a3c" }],
    ["M24 17V13M16 16l-3-4M32 16l3-4", stroke("#ffd166", 3)],
    ...steel(24, 8, 5.4),
  ],
  magnet: [
    ["M12 25V17a12 12 0 0 1 24 0v8", stroke("#e4574f", 9, { "stroke-linecap": "butt" })],
    ["M7.5 24h9v7h-9zM31.5 24h9v7h-9z", { fill: CREAM }],
    ["M12 35v3M36 35v3M17 40l-1 3M31 40l1 3", stroke(GOLD, 2.6)],
    ...steel(24, 36, 6),
  ],
  stopwatch: [
    ["M20 4h8M24 5v6M37 12l3 3", stroke(GOLD, 4)],
    [ball(24, 27, 17), { fill: GOLD }],
    [ball(24, 27, 13), { fill: CREAM }],
    ["M24 27V14A13 13 0 0 1 36 32z", { fill: "#ffb199" }],
    ["M24 27V18M24 27l6 3", stroke(NIGHT, 3)],
  ],
  flag: [
    ["M11 44V6", stroke(GOLD, 4)],
    ["M13 7q7-3.5 14 0t14 0v20q-7 3.5-14 0t-14 0z", { fill: CREAM }],
    [
      "M13 7q3.5-1.75 7-1.75v6.7q-3.5 0-7 1.75zM27 7q3.5 1.75 7 1.75v6.7q-3.5 0-7-1.75zM20 11.95q3.5 0 7 1.75v6.6q-3.5-1.75-7-1.75zM34 15.45q3.5 0 7-1.75v6.6q-3.5 1.75-7 1.75zM13 20.3q3.5-1.75 7-1.75v6.7q-3.5 0-7 1.75zM27 20.3q3.5 1.75 7 1.75v6.7q-3.5 0-7-1.75z",
      { fill: NIGHT },
    ],
  ],
  trophy: [
    ["M14 11H7q0 11 9 12M34 11h7q0 11-9 12", stroke(WOOD, 3.6)],
    ["M12 6h24v11q0 12-12 12T12 17z", { fill: GOLD }],
    ["M21.5 28h5v7h-5zM15 35h18v6H15z", { fill: WOOD }],
    ["M24 9.5l2.2 4.5l5 .7l-3.6 3.5l.9 5l-4.5-2.4l-4.5 2.4l.9-5l-3.6-3.5l5-.7z", { fill: CREAM }],
  ],
  disco: [
    ["M24 2V9", stroke(CREAM, 2.4)],
    [ball(24, 24, 15), { fill: "#c9d3f0" }],
    ["M15.5 17.5h6v6h-6z", { fill: "#ff9ecb" }],
    ["M26 25h6v6h-6z", { fill: "#ffe08a" }],
    ["M26.5 11.5h4.5v4h-4.5z", { fill: "#9ff0e0" }],
    ["M24 9V39M9 24H39M11.5 16.5H36.5M11.5 31.5H36.5M24 9q-15 15 0 30M24 9q15 15 0 30", stroke("#5b5fa8", 1.4)],
    ["M4 41l4-5M44 41l-4-5M3 12l5 2M45 12l-5 2", stroke("#ffe08a", 2.6)],
  ],
};

const clone = (value) => JSON.parse(JSON.stringify(value));

/** Without capitals and dots, so that nobody has to type them. */
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Whether a block or the start of a row is about something at home. */
const atHome = (data) => Boolean(data) && "thing" in data;

/** What happens has its own words and picture for each kind, except that it changes. */
const changeOf = (thing, change) => (change === "changed" ? change : `${thing.kind}_${change}`);

/** Whether two rows or blocks listen for the same. */
/** Whether a row can be started by hand. A stopwatch cannot, that would spoil its record. */
const tappable = (row) => Boolean(row) && !row.stop && row.blocks.length > 0;
const sameMatch = (a, b) => ["source", "color", "thing", "change"].every((key) => a[key] === b[key]);

/** Whether the open pages play a sound. The speakers do that in addition or instead. */
const onPage = (sound) => sound.page !== false;
const speakersOf = (sound) => sound.speakers ?? [];

/** Let the browser save a file, the way Home Assistant does it. */
function download(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const link = h("a", { href: url, download: name, target: "_blank", hidden: true });
  document.body.append(link);
  link.click();
  link.remove();
  // The app for Android reads it a little later.
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

/** Create an element. Children that are no nodes become text. */
function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "style")
      for (const [name, text] of Object.entries(value)) node.style.setProperty(name, text);
    else node.setAttribute(key, value === true ? "" : value);
  }
  return fill(node, ...children);
}

/** Replace the content of an element. Whatever is missing is left out. */
function fill(node, ...children) {
  node.replaceChildren(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}

/** A picture: one of the elements, or an icon of Home Assistant. */
function icon(name, cls) {
  const [set, key] = name.split(":");
  if (set === "stone") return drawing(STONES[key], cls);
  if (set === "picture") {
    const [background, glyph, color] = PICTURES[key];
    return h(
      "i",
      { class: "badge", style: { "background-color": background, color } },
      glyph ? icon(glyph) : drawing(ART[key]),
    );
  }
  return h("ha-icon", { icon: name, class: cls, "aria-hidden": "true" });
}

function drawing(paths, cls = "") {
  const element = (tag, attributes) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    return node;
  };
  const picture = element("svg", {
    class: `stone ${cls}`,
    viewBox: "0 0 48 48",
    fill: "currentColor",
    "aria-hidden": "true",
  });
  for (const path of paths) {
    const [d, attributes] = typeof path === "string" ? [path, {}] : path;
    picture.append(element("path", { d, ...attributes }));
  }
  return picture;
}

/** Short sounds. Speakers at home play the same files. */
class Sounds {
  constructor() {
    this._files = {};
    this._playing = new Set();
    this._muted = localStorage.getItem(MUTED) !== null;
  }

  get muted() {
    return this._muted;
  }

  /** Silence this device. That also ends what is playing. */
  set muted(muted) {
    this._muted = muted;
    if (muted) localStorage.setItem(MUTED, "yes");
    else localStorage.removeItem(MUTED);
    if (muted) for (const source of this._playing) source.stop();
  }

  unlock() {
    // Browsers only allow sounds after the page was touched.
    this._context ??= new AudioContext();
    if (this._context.state === "suspended") this._context.resume();
    for (const name of Object.keys(SOUNDS)) this._files[name] ??= this._load(name);
  }

  async _load(name) {
    try {
      // The version of this script is the version of the sounds.
      const { search } = new URL(import.meta.url);
      const response = await fetch(new URL(`sounds/${name}.mp3${search}`, import.meta.url));
      if (!response.ok) throw new Error(response.statusText);
      return await this._context.decodeAudioData(await response.arrayBuffer());
    } catch (error) {
      console.warn(`The sound ${name} could not be loaded`, error);
      // The next touch tries again.
      delete this._files[name];
      return null;
    }
  }

  async play(name, volume = VOLUME) {
    const buffer = await this._files[name];
    if (!buffer || this._muted) return;
    const source = new AudioBufferSourceNode(this._context, { buffer });
    this._playing.add(source);
    source.onended = () => this._playing.delete(source);
    source.connect(new GainNode(this._context, { gain: volume / 100 })).connect(this._context.destination);
    source.start();
  }
}

/** The open page, which outlives its frame. */
let page = null;

/** What Home Assistant asks for: a frame around the page.
 *
 * Home Assistant builds an open page anew when its entry in the sidebar changes, and
 * ours changes whenever a program starts or ends. The page moves on into the new frame
 * then, with everything that is open, selected or not saved yet.
 */
class Frame extends HTMLElement {
  set hass(hass) {
    this._hass = hass;
    if (this._page) this._page.hass = hass;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    if (this._page) this._page.narrow = narrow;
  }

  connectedCallback() {
    this.style.display = "contents";
    this._page = page ??= document.createElement("marble-run-page");
    if (this._hass) page.hass = this._hass;
    page.narrow = this._narrow;
    this.append(page);
  }
}

class Page extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._sounds = new Sounds();
    this._texts = {};
    this._connects = [];
    this._entryId = null;
    this._wanted = localStorage.getItem(CHOICE);
    this._state = null;
    // What programs may use at home, by name.
    this._shared = [];
    this._draft = null;
    this._row = 0;
    this._undo = [];
    // What the stopwatches of each program have measured, and since when they are running.
    this._times = {};
    this._clocks = [];
    this._sheet = null;
    this._drag = null;
    this._ready = () => this._load();
    this._typed = (event) => this._key(event);
    this._scrolled = new Map();
    this.shadowRoot.addEventListener(
      "scroll",
      ({ target }) => this.isConnected && this._scrolled.set(target, [target.scrollLeft, target.scrollTop]),
      { capture: true, passive: true },
    );
    this.shadowRoot.addEventListener("focusin", ({ target }) => (this._focused = target));
    this.shadowRoot.addEventListener("focusout", () =>
      // Also comes when the page leaves its frame, and then it still seems to be there.
      setTimeout(() => {
        if (this.isConnected && !this.shadowRoot.activeElement) this._focused = null;
      }),
    );
    this._resized = new ResizeObserver(([{ contentRect }]) => {
      if (!this.isConnected) return;
      // The sidebar takes its share, so the width of the window does not tell.
      this.classList.toggle("small", contentRect.width < SMALL);
      this.classList.toggle("phone", contentRect.width < PHONE);
      this._place(false);
    });
  }

  // What Home Assistant hands over

  set hass(hass) {
    const before = this._hass;
    this._hass = hass;
    if (!before && this.isConnected) this._begin();
    else if (before && before.language !== hass.language) this._load();
    this.classList.toggle("dark", Boolean(hass.themes?.darkMode));
    this.lang = hass.language;
  }

  set narrow(narrow) {
    this.classList.toggle("narrow", Boolean(narrow));
  }

  connectedCallback() {
    clearTimeout(this._farewell);
    if (this._active) this._settle();
    else if (this._hass) this._begin();
  }

  disconnectedCallback() {
    this._flush();
    this._farewell = setTimeout(() => this._end(), FAREWELL);
  }

  /** Bring back what an element loses on its way from one frame to the next. */
  _settle() {
    const focused = this._focused;
    if (this._dialog.open) {
      this._dialog.removeAttribute("open");
      this._dialog.showModal();
    }
    for (const [node, [left, top]] of this._scrolled) node.scrollTo({ left, top, behavior: "instant" });
    focused?.focus({ preventScroll: true });
  }

  _begin() {
    if (this._active) return;
    this._active = true;
    this._build();
    this._connection = this._hass.connection;
    this._connection.addEventListener("ready", this._ready);
    window.addEventListener("keydown", this._typed);
    this._load();
  }

  _end() {
    page = null;
    this._active = false;
    this._connection?.removeEventListener("ready", this._ready);
    window.removeEventListener("keydown", this._typed);
    this._loading = null;
    this._leave();
    this._stopWatching = this._stop(this._stopWatching);
    this._cancelDrag();
    clearTimeout(this._retry);
    clearTimeout(this._heardTimer);
    clearTimeout(this._toastTimer);
    this._setClocks([]);
    this._resized.disconnect();
  }

  // Data

  /** Get the words, and follow which Connects there are. */
  async _load() {
    clearTimeout(this._retry);
    this._leave();
    this._stopWatching = this._stop(this._stopWatching);
    const load = (this._loading = {});
    try {
      const texts = (category) =>
        this._hass.callWS({
          type: "frontend/get_translations",
          language: this._hass.language,
          category,
          integration: [DOMAIN],
        });
      const [page, exceptions] = await Promise.all([texts("config_panel"), texts("exceptions")]);
      if (load !== this._loading) return;
      this._texts = { ...page.resources, ...exceptions.resources };
      const stop = await this._subscribe("connects/subscribe", {}, (event) => {
        if (load !== this._loading) return;
        this._connects = event.connects;
        this._choose();
      });
      if (load === this._loading) this._stopWatching = stop;
      else this._stop(stop);
    } catch (err) {
      // Home Assistant is starting.
      if (load === this._loading) this._later();
    }
  }

  _later() {
    clearTimeout(this._retry);
    this._retry = setTimeout(() => this._load(), RETRY_DELAY);
  }

  _subscribe(command, data, listener) {
    return this._hass.connection.subscribeMessage(
      listener,
      { type: `${DOMAIN}/${command}`, ...data },
      { resubscribe: false },
    );
  }

  _stop(unsubscribe) {
    // Fails if the connection is gone, and with it the subscription.
    unsubscribe?.().catch(() => {});
    return null;
  }

  /** Show the Connect that was chosen last. While it is gone, show another one. */
  _choose() {
    const there = (id) => this._connects.some((c) => c.entry_id === id);
    const next = [this._wanted, this._entryId, this._connects[0]?.entry_id].find(there) ?? null;
    this._wanted ??= next;
    if (next !== this._entryId || !this._watched) this._show(next);
    this._renderHeader();
    this._renderSwitcher();
  }

  /** Switch to a Connect. What is not saved yet still goes to the one before. */
  async _show(entryId) {
    this._flush();
    this._leave();
    this._saving = null;
    if (entryId !== this._entryId) {
      this._draft = null;
      this._undo = [];
      this._row = 0;
      this._dialog.close();
    }
    this._entryId = entryId;
    this._state = null;
    this._shared = [];
    this._times = {};
    this._setClocks([]);
    this._render();
    if (!entryId) return;
    const watch = (this._watched = {});
    try {
      const stop = await this._subscribe("programs/subscribe", { entry_id: entryId }, (event) => {
        if (watch === this._watched) this._event(event);
      });
      if (watch === this._watched) this._stopListening = stop;
      else this._stop(stop);
    } catch (err) {
      // It is being reloaded.
      if (watch === this._watched) this._later();
    }
  }

  /** Do not listen to the shown Connect any more. */
  _leave() {
    this._watched = null;
    this._cancelDrag();
    this._stopListening = this._stop(this._stopListening);
  }

  _event(event) {
    switch (event.type) {
      case "state":
        this._state = event;
        this._setClocks(event.clocks);
        this._takeOver();
        this._refresh();
        break;
      case "times":
        this._times = { ...this._times, ...event.times };
        this._showClocks();
        if (this._sheet?.kind === "times") this._renderSheet();
        break;
      case "things":
        this._share(event.things);
        break;
      case "thing":
        this._share([...this._shared.filter((thing) => thing.id !== event.id), ...(event.thing ? [event.thing] : [])]);
        break;
      case "progress":
        this._state.positions = event.positions;
        this._setClocks(event.clocks);
        this._place(true);
        break;
      case "sound":
        this._sounds.play(event.sound, event.volume);
        break;
      case "signal":
        this._hear(event);
        break;
      case "failed":
        this._toast(this.t("error.thing", { thing: this._thing(event.thing)?.name ?? this.t("home.something") }));
        break;
      case "closed":
        // The list of the Connects tells when it is back.
        this._leave();
        this._state = null;
        this._render();
        break;
    }
  }

  _refresh() {
    if (this._drag?.ghost) this._renderAfterDrag = true;
    else this._render();
  }

  /** Take over what programs may use at home. While Home Assistant starts, it changes often. */
  _share(things) {
    this._shared = things;
    const show = () => {
      this._sharing = null;
      const { compare } = new Intl.Collator(this._hass.language, { numeric: true });
      this._shared.sort((a, b) => compare(a.name, b.name));
      if (this._state) this._refresh();
    };
    if (this._state) this._sharing ??= setTimeout(show, SHARE_DELAY);
    else show();
  }

  /** Show what is stored, unless something here is not saved yet. */
  _takeOver() {
    const programs = this._state.programs;
    if (this._saving) return;
    const stored =
      programs.find((p) => p.id === this._draft?.id) ??
      programs.find((p) => p.id === this._state.running) ??
      programs[0];
    if (stored?.id !== this._draft?.id) this._undo = [];
    this._draft = stored ? clone(stored) : null;
    this._row = Math.min(this._row, Math.max(0, (this._draft?.rows.length ?? 1) - 1));
  }

  /** Ask Home Assistant for something. Returns undefined if that failed. */
  async _call(command, data = {}) {
    try {
      return await this._hass.callWS({
        type: `${DOMAIN}/programs/${command}`,
        entry_id: this._entryId,
        ...data,
      });
    } catch (err) {
      this._fail(err);
      return undefined;
    }
  }

  /** Say what went wrong, in the language of the page. */
  _fail(err) {
    const text = this._texts[`component.${err.translation_domain}.exceptions.${err.translation_key}.message`];
    if (text) {
      this._toast(this._insertValues(text, err.translation_placeholders));
      return;
    }
    // A number comes from the connection itself, which is gone.
    const known = typeof err === "number" ? "offline" : { unauthorized: "not_allowed" }[err.code];
    if (!known) console.warn("Unexpected answer", err);
    this._toast(this.t(`error.${known ?? "unknown"}`));
  }

  _edit(change) {
    this._undo.push(JSON.stringify(this._draft));
    if (this._undo.length > MAX_UNDO) this._undo.shift();
    change(this._draft);
    this._save();
    this._render();
  }

  _save() {
    this._saving ??= {};
    clearTimeout(this._saving.timer);
    this._saving.timer = setTimeout(() => this._flush(), SAVE_DELAY);
  }

  /** Save what was changed. Returns whether everything is saved. */
  async _flush() {
    const saving = this._saving;
    if (!saving?.timer) return true;
    clearTimeout(saving.timer);
    saving.timer = null;
    const saved = await this._call("save", { program: this._program() });
    // Something may have changed while it was being saved.
    if (this._saving === saving && !saving.timer) {
      this._saving = null;
      if (saved && this._state) {
        // An automation may have started the program just before that.
        this._takeOver();
        this._render();
      }
    }
    return Boolean(saved);
  }

  /** The program as it is stored. */
  _program() {
    const program = clone(this._draft);
    program.name = program.name.trim() || this.t("programs.new_name");
    return program;
  }

  /** Add a program to the shown Connect, or to another one. */
  async _create(program, entryId = this._entryId) {
    await this._flush();
    const created = await this._call("save", { program, entry_id: entryId });
    if (!created) return;
    if (entryId === this._entryId) this._select(created);
    else
      this._toast(
        this.t("editor.copied", {
          program: created.name,
          connect: this._connects.find((c) => c.entry_id === entryId)?.name,
        }),
      );
  }

  // Files

  _export() {
    const { id, ...program } = this._program();
    // What is at home is nobody's business, and not there in another home.
    for (const row of program.rows)
      for (const data of [row.start, row.stop, ...row.blocks]) {
        if (atHome(data)) data.thing = null;
        if (data?.type === "sound") {
          delete data.speakers;
          delete data.page;
        }
      }
    const name = program.name.replace(/[\\/:*?"<>|\p{Cc}]/gu, "_").replace(/^\.+/, "");
    download(
      `${name || DOMAIN}.json`,
      `${JSON.stringify({ format: FILE_FORMAT, version: FILE_VERSION, ...program }, null, 2)}\n`,
    );
  }

  async _import() {
    const [file] = this._file.files;
    if (!file) return;
    this._dialog.close();
    let data = null;
    try {
      if (file.size <= MAX_FILE_SIZE) data = JSON.parse(await file.text());
    } catch (err) {
      // No JSON, or the file is gone.
    }
    // The same file can be chosen again.
    this._file.value = "";
    if (data?.format !== FILE_FORMAT) {
      this._toast(this.t("file.unknown"));
      return;
    }
    const { format, version, id, ...program } = data;
    if (version === FILE_VERSION) this._create(program);
    else this._fail({ translation_domain: DOMAIN, translation_key: "invalid_program" });
  }

  async _select(program) {
    await this._flush();
    if (this._draft?.id !== program.id) this._undo = [];
    this._draft = clone(program);
    this._row = 0;
    this._render();
  }

  async _start() {
    const program = { entry_id: this._entryId, program_id: this._draft.id };
    if (await this._flush()) this._call("start", program);
  }

  /** Run one row now, on its own or in the running program. */
  async _tap(r) {
    if (!this._state?.connected || !tappable(this._draft?.rows[r])) return;
    const row = { entry_id: this._entryId, program_id: this._draft.id, row: r };
    if (this._running || (await this._flush())) this._call("tap", row);
  }

  /** The keys 1 to 6 tap the rows, except where somebody writes or chooses something. */
  _key(event) {
    const r = Number(event.key) - 1;
    if (!this.isConnected || this._dialog.open || !(r >= 0 && r < MAX_ROWS)) return;
    if (event.repeat || event.defaultPrevented || event.ctrlKey || event.altKey || event.metaKey) return;
    const busy = (el) => el.isContentEditable || /input|textarea|select|dialog/.test(el.localName ?? "");
    if (event.composedPath().some(busy)) return;
    this._sounds.unlock();
    this._tap(r);
  }

  async _sendByHand(color) {
    const connect = this._connects.find((c) => c.entry_id === this._entryId);
    try {
      await this._hass.callService(
        DOMAIN,
        "send_signal",
        { device_id: connect.device_id, target: "all", color },
        undefined,
        false,
      );
    } catch (err) {
      this._fail(err);
    }
  }

  // Stopwatches

  /** Take over how long the clock of each row has been running, and let them go on. */
  _setClocks(elapsed) {
    const now = performance.now();
    this._clocks = elapsed.map((seconds) => (seconds === null ? null : now - seconds * 1000));
    clearInterval(this._ticking);
    this._ticking = this._clocks.some((began) => began !== null) ? setInterval(() => this._showClocks(), TICK) : null;
  }

  /** What a stopwatch has measured so far. */
  _timesOf(row) {
    const known = this._times[this._draft.id] ?? [];
    return known.find(({ start, stop }) => sameMatch(start, row.start) && sameMatch(stop, row.stop))?.times;
  }

  /** Show the time that is running, or else the last one. */
  _showClocks() {
    if (!this._draft) return;
    for (const clock of this._stage.querySelectorAll(".clock")) {
      const r = Number(clock.closest(".row").dataset.row);
      const times = this._timesOf(this._draft.rows[r]);
      const began = this._running ? (this._clocks[r] ?? null) : null;
      const last = times?.latest[0];
      const seconds = began === null ? last : Math.floor((performance.now() - began) / 100) / 10;
      const label = began !== null ? "running" : last === undefined ? "none" : last === times.best ? "record" : "last";
      const texts = {
        label: this.t(`clock.${label}`),
        time: seconds === undefined ? "–" : this._time(seconds),
        best: times && this._time(times.best),
        last: times && this._time(last),
        count: times && `${times.count}×`,
      };
      for (const node of clock.querySelectorAll("[data-time]")) {
        const text = texts[node.dataset.time] ?? "";
        // Ten times a second, so only what is different.
        if (node.textContent !== text) node.textContent = text;
      }
      clock.classList.toggle("measured", Boolean(times));
      clock.classList.toggle("ticking", began !== null);
    }
  }

  /** A time with tenths, from a minute on with minutes. */
  _time(value) {
    const seconds = Math.round(value * 10) / 10;
    const minutes = Math.floor(seconds / 60);
    const rest = new Intl.NumberFormat(this._hass.language, {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
      minimumIntegerDigits: minutes ? 2 : 1,
    }).format(seconds - 60 * minutes);
    return minutes ? `${minutes}:${rest} min` : `${rest} s`;
  }

  // Things at home

  _thing(id) {
    return this._shared.find((thing) => thing.id === id);
  }

  /** The things that can do something, or that something can happen to. */
  _things(field) {
    return this._shared.filter((thing) => thing[field].length);
  }

  /** What can play sounds. */
  get _speakers() {
    return this._shared.filter((thing) => thing.kind === "speaker");
  }

  /** Whether the volume can be set where a sound plays: always on this page. */
  _adjustable(sound) {
    return onPage(sound) || speakersOf(sound).some((id) => this._thing(id)?.volume);
  }

  /** Whether a speaker of a sound is not there any more, or not shared. */
  _isLost(sound) {
    return speakersOf(sound).some((id) => !this._thing(id));
  }

  /** Whether it can be set how bright a lamp gets. */
  _dimmable({ thing, deed }) {
    return LIT.includes(deed) && Boolean(this._thing(thing)?.brightness);
  }

  /** The thing to begin with, and what it keeps of the last choice. */
  _pick(field, id, wanted) {
    const things = this._things(field);
    const thing = this._thing(id) ?? (things.length > FEW ? undefined : things[0]);
    const known = thing?.[field] ?? ["on"];
    return { thing: thing?.id ?? null, [field === "deeds" ? "deed" : "change"]: known.includes(wanted) ? wanted : known[0] };
  }

  /** A block to begin with. */
  _newBlock(type) {
    const block = clone(NEW_BLOCK[type]);
    return type === "act" ? { ...block, ...this._pick("deeds") } : block;
  }

  // Words

  t(key, values) {
    return this._insertValues(this._texts[`component.${DOMAIN}.config_panel.${key}`] ?? "", values);
  }

  _insertValues(text, values) {
    return text.replace(/{(\w+)}/g, (_, name) => values?.[name] ?? "");
  }

  /** Say what somebody listens for, in as few words as possible. */
  _what(match) {
    if (atHome(match)) {
      const thing = this._thing(match.thing);
      if (!thing) return this.t("home.choose");
      return this.t("sentence.part", { whole: thing.name, part: this.t(`change.${changeOf(thing, match.change)}`) });
    }
    const [, name] = this._signalFace(match);
    if (ofMarble(match.source)) return name;
    const whole = this._who("source", match.source);
    return match.color === "any" ? whole : this.t("sentence.part", { whole, part: this.t(`color.${match.color}`) });
  }

  /** Say what a block does. */
  _sentence(block) {
    switch (block.type) {
      case "send":
        return this.t("sentence.send", {
          color: this.t(`color.${block.color}`),
          target: this._who("target", block.target),
        });
      case "act": {
        const thing = this._thing(block.thing);
        if (!thing) return this.t("home.choose_help");
        let deed = this.t(block.deed === "color" ? `tint.${block.tint}` : `deed.${block.deed}`);
        if (block.brightness && this._dimmable(block))
          deed = this.t("sentence.deed_brightness", { deed, brightness: this._percent(block.brightness) });
        return this.t("sentence.act", { thing: thing.name, deed });
      }
      case "wait":
        if (atHome(block))
          return this._changeSentence(block.count > 1 ? "sentence.change_many" : "sentence.change", block);
        return this.t(block.count > 1 ? "sentence.wait_many" : "sentence.wait", {
          ...this._from(block),
          count: block.count,
        });
      case "pause":
        return this.t("sentence.pause", { time: this._seconds(block.seconds, "long") });
      default: {
        let sound = this.t(`sound.${block.sound}`);
        if (block.volume && this._adjustable(block))
          sound = this.t("sentence.sound_volume", { sound, volume: this._percent(block.volume) });
        if (!speakersOf(block).length) return this.t("sentence.sound", { sound });
        if (this._isLost(block)) return this.t("home.choose_help");
        const places = speakersOf(block).map((id) => this._thing(id).name);
        if (onPage(block)) places.unshift(this.t("home.this_page"));
        return this.t("sentence.sound_on", { sound, thing: new Intl.ListFormat(this._hass.language).format(places) });
      }
    }
  }

  _startSentence(start) {
    if (!start) return this.t("sentence.start");
    if (start.tap) return this.t("sentence.start_tap");
    if (atHome(start)) return this._changeSentence("sentence.start_change", start);
    return this.t("sentence.start_signal", this._from(start));
  }

  _changeSentence(key, { thing: id, change, count }) {
    const thing = this._thing(id);
    if (!thing) return this.t("home.choose_help");
    return this.t(key, { thing: thing.name, change: this.t(`change.${changeOf(thing, change)}`), count });
  }

  _percent(value) {
    return new Intl.NumberFormat(this._hass.language, { style: "percent" }).format(value / 100);
  }

  _seconds(value, unitDisplay = "narrow") {
    return new Intl.NumberFormat(this._hass.language, { style: "unit", unit: "second", unitDisplay }).format(value);
  }

  // Rendering

  _build() {
    this._header = h("header");
    this._switcher = h("nav", { class: "connects" });
    this._shelf = h("nav");
    this._stage = h("main");
    this._dock = h("footer");
    this._heard = h("div", { class: "heard", role: "status" });
    this._toastBox = h("div", { class: "toast", role: "alert" });
    this._dialog = h("dialog", {
      tabindex: -1,
      onclose: () => {
        this._sheet = null;
      },
      onclick: (event) => {
        if (event.target === this._dialog) this._dialog.close();
      },
    });
    this._file = h("input", {
      type: "file",
      accept: ".json,application/json",
      hidden: true,
      onchange: () => this._import(),
    });
    const style = h("style");
    style.textContent = STYLE;
    this.shadowRoot.replaceChildren(
      style,
      this._header,
      h("div", { class: "page", onpointerdown: () => this._sounds.unlock() }, [
        this._switcher,
        this._shelf,
        this._stage,
        this._dock,
      ]),
      this._heard,
      this._toastBox,
      this._dialog,
      this._file,
    );
    this._resized.observe(this);
  }

  get _running() {
    return Boolean(this._draft) && this._state?.running === this._draft.id;
  }

  _render() {
    if (!this._active) return;
    this._renderHeader();
    this._renderSwitcher();
    this._renderShelf();
    this._renderStage();
    this._renderDock();
    this._renderSheet();
    this._place(false);
  }

  _renderHeader() {
    const [connect] = this._connects;
    fill(
      this._header,
      h(
        "button",
        {
          class: "menu",
          "aria-label": this.t("menu"),
          onclick: () =>
            this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true })),
        },
        icon("mdi:menu"),
      ),
      h("h1", {}, this.t("title")),
      this._connects.length < 2 && this._status(connect),
      this._muteButton(),
    );
  }

  _muteButton() {
    const { muted } = this._sounds;
    const label = this.t(muted ? "mute.off" : "mute.on");
    return h(
      "button",
      {
        class: "mute",
        title: label,
        "aria-label": label,
        "data-focus": "mute",
        onclick: () => {
          this._sounds.muted = !muted;
          if (muted) this._sounds.unlock();
          this._toast(this.t(muted ? "mute.loud" : "mute.silent"));
          this._renderHeader();
          this._renderSheet();
        },
      },
      icon(muted ? "mdi:volume-off" : "mdi:volume-high"),
    );
  }

  /** A marble for a running program. It lies still while the program waits for the Connect. */
  _ball(busy) {
    return h("i", { class: `marble ${busy ? "busy" : ""}` });
  }

  /** What a Connect is doing: its program, or else its connection. */
  _status(connect) {
    if (connect?.running)
      return h(
        "span",
        { class: "status" },
        this._ball(connect.connected),
        h("span", {}, this.t(connect.connected ? "connection.running" : "connection.waiting", { program: connect.running })),
      );
    const status = connect?.connected ? "connected" : connect && !connect.enabled ? "disabled" : "missing";
    return h("span", { class: `status dot ${status}` }, h("span", {}, this.t(`connection.${status}`)));
  }

  /** One button for each Connect, as soon as there are several. */
  _renderSwitcher() {
    this._switcher.hidden = this._connects.length < 2;
    this._switcher.setAttribute("aria-label", this.t("connection.choose"));
    if (this._switcher.hidden) return;
    fill(
      this._switcher,
      this._connects.map((connect) =>
        h(
          "button",
          {
            class: "connect",
            "aria-current": connect.entry_id === this._entryId ? "true" : undefined,
            onclick: () => {
              this._wanted = connect.entry_id;
              localStorage.setItem(CHOICE, this._wanted);
              this._choose();
            },
          },
          h("strong", {}, connect.name),
          this._status(connect),
        ),
      ),
    );
  }

  _renderShelf() {
    const programs = this._state?.programs ?? [];
    this._shelf.hidden = !programs.length;
    fill(
      this._shelf,
      ...programs.map((program) => {
        const shown = program.id === this._draft?.id ? this._draft : program;
        return h(
          "button",
          {
            class: "program",
            "aria-current": program.id === this._draft?.id ? "true" : undefined,
            onclick: () => this._select(program),
          },
          icon(`picture:${shown.icon}`),
          h("span", {}, shown.name),
          program.id === this._state.running && h("i", { class: "marble", title: this.t("editor.running") }),
        );
      }),
      programs.length > 0 &&
        h(
          "button",
          { class: "program add", onclick: () => this._openSheet({ kind: "new" }) },
          icon("mdi:plus"),
          h("span", {}, this.t("programs.new")),
        ),
    );
  }

  _renderStage() {
    // A new field for the name would close the keyboard of whoever is typing.
    const { programs, positions, clocks, ...state } = this._state ?? {};
    const seen = JSON.stringify([this._entryId, state, this._shared, { ...this._draft, name: null }, this._undo.length]);
    const typing = this.shadowRoot.activeElement?.matches(".title input") && this.shadowRoot.activeElement;
    if (seen === this._seen && typing) return;
    this._seen = seen;
    if (!this._state) {
      // Nothing at all while the programs are on their way.
      fill(
        this._stage,
        !this._entryId && this._message("stone:connect", this.t("connection.none"), this.t("connection.none_help")),
      );
      return;
    }
    const problems = [];
    const active = this._state.programs.find((p) => p.id === this._state.running);
    if (active && !this._state.connected) problems.push(this.t("connection.waiting_help", { program: active.name }));
    else if (!this._state.enabled) problems.push(this.t("connection.disabled_help"));
    else if (!this._state.connected) problems.push(this.t("connection.missing_help"));
    if (this._state.error) problems.push(this.t(`error.${this._state.error}`));
    const banner = problems.map((text) => h("p", { class: "banner" }, icon("mdi:alert-circle"), text));
    const other = !this._running && active;
    if (other)
      banner.push(
        h(
          "div",
          { class: "banner other" },
          this._ball(this._state.connected),
          h("p", {}, this.t("editor.other_running", { program: other.name })),
          h("button", { onclick: () => this._call("stop") }, icon("mdi:stop"), this.t("editor.stop")),
        ),
      );
    if (!this._draft) {
      fill(
        this._stage,
        ...banner,
        this._message("mdi:puzzle", this.t("programs.empty"), this.t("programs.empty_help")),
        this._choices(),
      );
      return;
    }
    this._stage.replaceChildren(...banner, this._title(), ...this._rows());
    if (!typing) return;
    const field = this._stage.querySelector(".title input");
    field.focus({ preventScroll: true });
    field.setSelectionRange(typing.selectionStart, typing.selectionEnd);
  }

  _message(name, title, text) {
    return h("div", { class: "message" }, icon(name), h("h2", {}, title), h("p", {}, text));
  }

  /** The examples, an empty program or one from a file, to begin with. */
  _choices() {
    const create = (name, program) => {
      this._dialog.close();
      this._create({ exclusive: true, ...clone(program), name });
    };
    const choice = (key, picture, onclick) =>
      h(
        "button",
        { class: "choice", onclick },
        icon(picture),
        h("strong", {}, this.t(`example.${key}`)),
        h("span", {}, this.t(`example.${key}_help`)),
      );
    return h(
      "div",
      { class: "choices" },
      choice("empty", "mdi:plus", () =>
        create(this.t("programs.new_name"), {
          icon: "track",
          rows: [{ start: null, repeat: false, blocks: [] }],
        }),
      ),
      Object.entries(EXAMPLES).map(([key, program]) =>
        choice(key, `picture:${program.icon}`, () => create(this.t(`example.${key}`), program)),
      ),
      choice("file", "mdi:folder-open", () => this._file.click()),
    );
  }

  _title() {
    const draft = this._draft;
    const running = this._running;
    return h(
      "div",
      { class: "title" },
      h(
        "button",
        {
          class: "picture",
          disabled: running,
          "aria-label": this.t("editor.picture"),
          onclick: () => this._openSheet({ kind: "picture" }),
        },
        icon(`picture:${draft.icon}`),
      ),
      h("input", {
        value: draft.name,
        maxlength: MAX_NAME_LENGTH,
        disabled: running,
        "aria-label": this.t("editor.name"),
        oninput: (event) => {
          // Not `draft`: the field outlives it while somebody is typing.
          this._draft.name = event.target.value;
          this._save();
          this._renderShelf();
        },
        onchange: (event) => {
          if (event.target.value.trim()) return;
          this._draft.name = event.target.value = this.t("programs.new_name");
          this._renderShelf();
        },
      }),
      h(
        "button",
        {
          class: "toggle",
          role: "switch",
          "aria-checked": String(draft.exclusive),
          disabled: running,
          title: this.t("editor.exclusive_help"),
          onclick: () => this._edit((p) => (p.exclusive = !p.exclusive)),
        },
        icon(draft.exclusive ? "mdi:lock" : "mdi:lock-open-variant"),
        h("span", {}, this.t(draft.exclusive ? "editor.exclusive" : "editor.shared")),
      ),
      h(
        "div",
        { class: "tools" },
        this._tool("mdi:undo", "editor.undo", () => this._undoLast(), running || !this._undo.length),
        this._tool("mdi:content-copy", "editor.copy", () =>
          this._connects.length > 1 ? this._openSheet({ kind: "copy" }) : this._copy(this._entryId),
        ),
        this._tool("mdi:download", "editor.export", () => this._export()),
        this._tool("mdi:delete", "editor.delete", () => this._openSheet({ kind: "delete" }), running),
      ),
    );
  }

  _copy(entryId) {
    const { id, ...program } = this._program();
    // On another Connect the name is still free.
    if (entryId === this._entryId)
      program.name = this.t("editor.copy_name", { name: program.name }).slice(0, MAX_NAME_LENGTH);
    this._create(program, entryId);
  }

  _tool(name, key, onclick, disabled) {
    return h(
      "button",
      { class: "tool", title: this.t(key), "aria-label": this.t(key), disabled, onclick },
      icon(name),
    );
  }

  _undoLast() {
    const before = JSON.parse(this._undo.pop());
    this._draft = before;
    this._row = Math.min(this._row, Math.max(0, before.rows.length - 1));
    this._save();
    this._render();
  }

  _rows() {
    const running = this._running;
    const rows = this._draft.rows.map((row, r) => {
      const { stop } = row;
      const selected = r === this._row && !running;
      return h(
        "section",
        {
          class: `row${selected ? " selected" : ""}`,
          "data-row": r,
          "aria-label": this.t("row.name", { number: r + 1 }),
          // Not when it is touched: rows change their height, and the tap would miss.
          onclick: (event) => event.currentTarget.isConnected && !this._dragged && this._selectRow(r),
        },
        h(
          "div",
          { class: "track" },
          stop ? this._stopwatch(row, r) : this._cell(-1, this._startTile(row, r)),
          row.blocks.map((block, i) => this._cell(i, this._blockTile(block, r, i, Boolean(stop)))),
          h("div", { class: "cell slot", "data-at": "end" }, h("span", { class: "tile ghost" }, icon("mdi:plus"))),
          h(
            "div",
            { class: "cell end" },
            row.start
              ? h(
                  "span",
                  { class: "loop on", title: this.t(stop ? "row.measures" : row.start.tap ? "row.again_tap" : "row.again") },
                  icon("mdi:repeat"),
                )
              : h(
                  "button",
                  {
                    class: `loop${row.repeat ? " on" : ""}`,
                    role: "switch",
                    "aria-checked": String(row.repeat),
                    "aria-label": this.t("row.repeat"),
                    title: this.t("row.repeat"),
                    disabled: running,
                    onclick: () => {
                      this._row = r;
                      this._edit((p) => (p.rows[r].repeat = !row.repeat));
                    },
                  },
                  icon(row.repeat ? "mdi:repeat" : "mdi:flag-variant"),
                ),
          ),
          this._draft.rows.length > 1 &&
            !running &&
            h(
              "button",
              {
                class: "tool remove",
                title: this.t("row.delete"),
                "aria-label": this.t("row.delete"),
                onclick: () => {
                  this._row = Math.max(0, r - 1);
                  this._edit((p) => p.rows.splice(r, 1));
                },
              },
              icon("mdi:delete"),
            ),
          h("i", { class: "marble rolling" }),
        ),
      );
    });
    if (rows.length < MAX_ROWS && !running) {
      const more = (picture, key, row, sheet) =>
        h(
          "button",
          {
            class: "more",
            onclick: () => {
              this._row = this._draft.rows.length;
              this._edit((p) => p.rows.push(clone(row)));
              this._openSheet({ ...sheet, row: this._row });
            },
          },
          icon(picture),
          this.t(key),
        );
      rows.push(
        h(
          "div",
          { class: "adds" },
          more("mdi:plus", "row.add", { start: { source: "trigger", color: "red" }, repeat: false, blocks: [] }, { kind: "start" }),
          more("mdi:timer-outline", "row.add_stopwatch", NEW_STOPWATCH, { kind: "stopwatch", end: "start" }),
        ),
      );
    }
    return rows;
  }

  /** The beginning of a row that measures: from what, to what, and the clock. */
  _stopwatch(row, r) {
    const fact = (name, key, picture) =>
      h("span", { class: name, title: this.t(key) }, icon(picture), h("span", { "data-time": name }));
    return [
      this._cell(-1, this._endTile(row, r, "start")),
      this._cell("stop", this._endTile(row, r, "stop")),
      h(
        "div",
        { class: "cell wide" },
        h(
          "button",
          { class: "clock", title: this.t("clock.open"), onclick: () => !this._dragged && this._openSheet({ kind: "times", row: r }) },
          h("span", { class: "now" }, h("small", { "data-time": "label" }), h("strong", { "data-time": "time" })),
          h(
            "span",
            { class: "facts" },
            fact("best", "clock.best", "mdi:trophy"),
            fact("last", "clock.last", "mdi:history"),
            fact("count", "clock.count", "mdi:counter"),
          ),
        ),
      ),
    ];
  }

  _endTile(row, r, end) {
    const match = row[end];
    const sentence = this.t(`stopwatch.${end}`, { what: this._what(match) });
    return h(
      "button",
      {
        class: `tile end listen ${end === "stop" ? "to" : ""} ${this._tone(match)}`,
        "aria-label": sentence,
        title: sentence,
        onclick: () => this._tapped({ kind: "stopwatch", row: r, end }),
      },
      this._listenFace(match, this.t(end === "start" ? "row.from" : "row.to")),
    );
  }

  _selectRow(r) {
    if (this._running || r === this._row) return;
    this._row = r;
    this._stage
      .querySelectorAll(".row")
      .forEach((el) => el.classList.toggle("selected", Number(el.dataset.row) === r));
    this._place(false);
  }

  _cell(at, tile) {
    return h("div", { class: "cell", "data-at": at }, tile);
  }

  /** The beginning of a row: on the left it runs at once, on the right it can be changed. */
  _startTile(row, r) {
    const { start } = row;
    const sentence = this._startSentence(start);
    const label = this.t("row.play", { number: r + 1 });
    const signal = start && !start.tap;
    return h(
      "div",
      { class: `tile start ${signal ? `listen ${this._tone(start)}` : ""}` },
      h(
        "button",
        {
          class: "play",
          "aria-label": label,
          "aria-keyshortcuts": r + 1,
          title: label,
          disabled: !this._state.connected || !tappable(row),
          onclick: () => !this._dragged && this._tap(r),
        },
        icon("mdi:play"),
        h("kbd", { "aria-hidden": "true" }, r + 1),
      ),
      h(
        "button",
        { class: "what", "aria-label": sentence, title: sentence, onclick: () => this._tapped({ kind: "start", row: r }) },
        signal
          ? this._listenFace(start, this.t("row.whenever"))
          : [icon(start ? "mdi:gesture-tap" : "mdi:flag-checkered"), h("small", {}, this.t(start ? "row.tap" : "row.start"))],
      ),
    );
  }

  _tone(match) {
    if (atHome(match)) return "home";
    return COLORLESS.includes(match.source) ? match.source : match.color;
  }

  /** The picture and the name of who sends a signal. The Color Detector tells about a marble, so that is what counts. */
  _signalFace({ source, color }) {
    if (!ofMarble(source) || COLORLESS.includes(source)) return [SOURCES[source], this._short("source", source)];
    if (!COLORS.includes(color)) return [SOURCES[source], this.t("variant.color_sensor")];
    return [`stone:${color}`, this.t(`marble.${color}`)];
  }

  /** What a row listens for before anything else happens. */
  _listenFace(match, word) {
    const [picture, name] = atHome(match)
      ? this._thingFace(match, match.change)
      : this._signalFace(match);
    return [h("b", {}, word), icon(picture), h("small", {}, name)];
  }

  _blockTile(block, r, i, measures) {
    const record = measures && block.record;
    const what = this._sentence(block);
    const sentence = record ? this.t("sentence.on_record", { what }) : what;
    return h(
      "button",
      {
        class: `tile ${block.type} ${this._tone(block) ?? ""}`,
        "aria-label": sentence,
        title: sentence,
        onclick: () => this._tapped({ kind: "block", row: r, index: i }),
        onpointerdown: (event) => this._grab(event, { row: r, index: i }),
        // Keeps the page from scrolling along.
        ontouchmove: (event) => this._drag?.ghost && event.preventDefault(),
      },
      this._face(block),
      record && h("em", { class: "record" }, icon("mdi:trophy")),
    );
  }

  /** The picture and the name of a thing, or a question if there is none. */
  _thingFace({ thing: id }, what) {
    const thing = this._thing(id);
    if (!thing) return ["mdi:help", this.t("home.choose")];
    return [thing.icon ?? CHANGES[`${thing.kind}_${what}`] ?? KINDS[thing.kind], thing.name];
  }

  _face(block) {
    switch (block.type) {
      case "act": {
        const [picture, name] = this._thingFace(block, block.deed === "color" ? "on" : block.deed);
        const badges = {
          on: () =>
            h("em", {}, block.brightness && this._dimmable(block) ? this._percent(block.brightness) : this.t("deed.on")),
          off: () => h("em", {}, this.t("deed.off")),
          ...Object.fromEntries(
            ["toggle", "open", "close", "stop"].map((deed) => [deed, () => h("em", {}, icon(DEEDS[deed]))]),
          ),
          color: () => h("em", { class: "tint", style: { background: TINTS[block.tint] } }),
        };
        return [icon(VERBS.act, "verb"), icon(picture), h("small", {}, name), badges[block.deed]?.()];
      }
      case "send":
        return [
          icon(VERBS.send, "verb"),
          icon(TARGETS[block.target]),
          h("small", {}, this._short("target", block.target)),
        ];
      case "wait": {
        const [picture, name] = atHome(block)
          ? this._thingFace(block, block.change)
          : this._signalFace(block);
        return [
          icon(VERBS.wait, "verb"),
          icon(picture),
          h("small", {}, name),
          h("em", { "data-count": block.count, hidden: block.count < 2 }, `${block.count}×`),
        ];
      }
      case "pause":
        return [
          h("i", { class: "sand", style: { "--seconds": `${block.seconds}s` } }),
          icon(VERBS.pause),
          h("small", {}, this._seconds(block.seconds)),
        ];
      default: {
        const lost = this._isLost(block);
        const speakers = speakersOf(block).length;
        return [
          icon(lost ? "mdi:help" : SOUNDS[block.sound]),
          h("small", {}, this.t(lost ? "home.choose" : `sound.${block.sound}`)),
          speakers > 0 && !lost && h("em", {}, icon(speakers > 1 ? "mdi:speaker-multiple" : KINDS.speaker)),
        ];
      }
    }
  }

  _tapped(sheet) {
    if (this._dragged) return;
    if (this._running) this._toast(this.t("editor.stop_first"));
    else this._openSheet(sheet);
  }

  _renderDock() {
    const usable = Boolean(this._state && this._draft);
    this._dock.hidden = !usable;
    if (!usable) return;
    const running = this._running;
    fill(
      this._dock,
      h(
        "div",
        { class: "hand", role: "group", "aria-label": this.t("hand.title") },
        COLORS.map((color) =>
          h(
            "button",
            {
              class: `call ${color}`,
              disabled: !this._state.connected,
              title: this.t(`hand.${color}`),
              "aria-label": this.t(`hand.${color}`),
              onclick: () => this._sendByHand(color),
            },
            icon(VERBS.send),
          ),
        ),
      ),
      h(
        "div",
        { class: "palette", role: "group", "aria-label": this.t("block.title") },
        Object.keys(NEW_BLOCK).map((type) =>
          h(
            "button",
            {
              class: `piece ${type}`,
              disabled: running,
              hidden: type === "act" && !this._things("deeds").length,
              title: this.t(`block.${type}_help`),
              onclick: () => this._append(type),
              onpointerdown: (event) => this._grab(event, { type }),
            },
            icon(VERBS[type]),
            h("small", {}, this.t(`block.${type}`)),
          ),
        ),
        h("div", { class: "bin", "aria-hidden": "true" }, icon("mdi:delete"), this.t("editor.bin")),
      ),
      running
        ? h(
            "button",
            { class: "go stop", onclick: () => this._call("stop") },
            icon("mdi:stop"),
            h("span", {}, this.t("editor.stop")),
          )
        : h(
            "button",
            {
              class: "go",
              disabled: !this._state.connected || !this._draft.rows.some((row) => row.stop || row.blocks.length),
              onclick: () => this._start(),
            },
            icon("mdi:play"),
            h("span", {}, this.t("editor.start")),
          ),
    );
  }

  _append(type) {
    if (this._dragged) return;
    if (!this._draft.rows.length) this._draft.rows.push({ start: null, repeat: false, blocks: [] });
    const row = this._row;
    this._insert(row, this._draft.rows[row].blocks.length, this._newBlock(type));
  }

  _insert(row, index, block) {
    if (this._draft.rows[row].blocks.length >= MAX_BLOCKS) {
      this._toast(this.t("row.full", { count: MAX_BLOCKS }));
      return;
    }
    this._row = row;
    this._edit((p) => p.rows[row].blocks.splice(index, 0, block));
    this._openSheet({ kind: "block", row, index });
  }

  /** Let the marbles show where the program is. */
  _place(rolling) {
    const running = this._running;
    this.classList.toggle("running", running);
    this._stage?.querySelectorAll(".row").forEach((row) => {
      const r = Number(row.dataset.row);
      let [at, left] = (running && this._state.positions[r]) || [-1, 0];
      // A row that is not listening lies still at its start until it is tapped.
      const waits = at !== -1 || left > 0;
      row.classList.toggle("busy", running && at !== null && at !== -1);
      // A stopwatch that is running waits for its end.
      if (running && at === -1 && (this._clocks[r] ?? null) !== null) at = "stop";
      let current = null;
      for (const cell of row.querySelectorAll(".cell[data-at]")) {
        const active = running && waits && cell.dataset.at === String(at);
        if (cell.dataset.at === String(at ?? "end")) current = cell;
        if (cell.classList.contains("active") !== active) cell.classList.toggle("active", active);
        const badge = cell.querySelector("[data-count]");
        if (badge) {
          const count = active ? left : Number(badge.dataset.count);
          badge.hidden = Number(badge.dataset.count) < 2;
          badge.textContent = `${count}×`;
        }
      }
      if (running && at === null) current = row.querySelector(".end");
      const marble = row.querySelector(".marble.rolling");
      if (!current || !marble) return;
      marble.classList.toggle("still", !rolling);
      marble.style.transform = `translate(${current.offsetLeft + current.offsetWidth / 2}px, ${
        current.offsetTop + current.offsetHeight
      }px)`;
    });
    this._showClocks();
  }

  _hear({ source, color }) {
    const words =
      source in SOURCES
        ? this._from({ source, color })
        : { color: this.t(`color.${color}`), source: this.t("source.unknown") };
    this._heard.className = `heard shown ${this._tone({ source, color })}`;
    // The color is all around it, so the element says more here than a marble.
    fill(this._heard, icon(SOURCES[ELEMENTS[source] ?? source] ?? "mdi:help-circle"), this.t("heard", words));
    clearTimeout(this._heardTimer);
    this._heardTimer = setTimeout(() => this._heard.classList.remove("shown"), 2500);
  }

  _toast(text) {
    this._toastBox.textContent = text;
    this._toastBox.classList.add("shown");
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => this._toastBox.classList.remove("shown"), 5000);
  }

  // The sheet that changes one thing

  _openSheet(sheet) {
    this._sheet = sheet;
    this._renderSheet();
    if (this._dialog.open) return;
    this._dialog.showModal();
    // It would still be where the last one was scrolled to.
    this._dialog.scrollTop = 0;
    // The keyboard of a phone would cover what there is to choose.
    if (this.shadowRoot.activeElement?.type === "search") this._dialog.focus();
  }

  _renderSheet() {
    // A slider that is replaced slips out of the hand.
    if (!this._sheet || this._sliding) return;
    const content = this._sheetContent();
    if (!content) {
      this._dialog.close();
      return;
    }
    const before = this.shadowRoot.activeElement;
    const focused = before?.dataset.focus;
    fill(this._dialog, ...content);
    const after = focused && this._dialog.querySelector(`[data-focus="${CSS.escape(focused)}"]`);
    if (!after) return;
    after.focus({ preventScroll: true });
    if (after.type === "search") after.setSelectionRange(before.selectionStart, before.selectionEnd);
  }

  _sheetContent() {
    const { kind, row, index } = this._sheet;
    const close = () => this._dialog.close();
    const done = h(
      "div",
      { class: "actions" },
      h("button", { class: "done", "data-focus": "done", onclick: close }, this.t("action.done")),
    );
    if (kind === "new") return this._state && [h("h2", {}, this.t("programs.new")), this._choices()];
    if (kind === "copy")
      return (
        this._draft && [
          h("h2", {}, this.t("editor.copy_question")),
          h(
            "div",
            { class: "grid wide" },
            this._connects.map((connect) =>
              this._option(connect.entry_id, false, "stone:connect", connect.name, () => {
                close();
                this._copy(connect.entry_id);
              }),
            ),
          ),
          h("div", { class: "actions" }, h("button", { class: "done", onclick: close }, this.t("action.cancel"))),
        ]
      );
    if (kind === "times" || kind === "clear") {
      const measured = this._draft?.rows[row];
      if (!measured?.stop) return null;
      return kind === "times" ? this._timesSheet(measured, row, done) : this._clearSheet(measured, row);
    }
    if (!this._draft || this._running) return null;
    if (kind === "delete")
      return [
        h("h2", {}, this.t("editor.delete_question", { name: this._draft.name })),
        h(
          "div",
          { class: "actions" },
          h("button", { onclick: close }, this.t("action.keep")),
          h(
            "button",
            {
              class: "done",
              onclick: () => {
                const id = this._draft.id;
                clearTimeout(this._saving?.timer);
                this._saving = null;
                this._draft = null;
                close();
                this._call("delete", { program_id: id });
              },
            },
            this.t("editor.delete"),
          ),
        ),
      ];
    if (kind === "picture")
      return [
        h("h2", {}, this.t("editor.picture")),
        this._grid(
          "icon",
          Object.fromEntries(Object.keys(PICTURES).map((key) => [key, `picture:${key}`])),
          this._draft.icon,
          (key) => this.t(`picture.${key}`),
          (key) => this._edit((p) => (p.icon = key)),
        ),
        done,
      ];
    const data = this._draft.rows[row];
    if (!data) return null;
    if (kind === "start") {
      const set = (start) => this._edit((p) => (p.rows[row].start = start));
      const tap = Boolean(data.start?.tap);
      const listens = Boolean(data.start) && !tap;
      const signal = listens ? data.start : { source: "trigger", color: "red" };
      return [
        h("h2", {}, this._startSentence(data.start)),
        h(
          "div",
          { class: "either" },
          this._option("start-button", !data.start, "mdi:flag-checkered", this.t("row.start_button"), () => set(null)),
          this._option("start-signal", listens, VERBS.wait, this.t("row.start_signal"), () => set(signal)),
          this._option("start-tap", tap, "mdi:gesture-tap", this.t("row.start_tap"), () => set({ tap: true })),
        ),
        h("p", { class: "note" }, this.t("row.play_note"), KEYBOARD.matches && ` ${this.t("row.key_note", { number: row + 1 })}`),
        listens && this._listen(data.start, { source: "trigger", color: "red" }, set),
        done,
      ];
    }
    if (kind === "stopwatch") {
      if (!data.stop) return null;
      const { end } = this._sheet;
      const choose = (key) =>
        this._option(`end-${key}`, key === end, null, this.t(key === "start" ? "row.from" : "row.to"), () => {
          this._sheet.end = key;
          this._renderSheet();
        });
      return [
        h("h2", {}, this.t(`stopwatch.${end}`, { what: this._what(data[end]) })),
        h("div", { class: "either ends" }, choose("start"), choose("stop")),
        this._listen(data[end], NEW_STOPWATCH[end], (match) => this._edit((p) => (p.rows[row][end] = match))),
        done,
      ];
    }
    const block = data.blocks[index];
    if (!block) return null;
    const set = (changes) => this._edit((p) => Object.assign(p.rows[row].blocks[index], changes));
    const fields = {
      send: () => [
        this._colors(block.color, false, (color) => set({ color })),
        this._elements("target", TARGETS, block.target, (target) => set({ target })),
      ],
      wait: () => [
        this._listen(block, NEW_BLOCK.wait, (next) =>
          this._edit((p) => (p.rows[row].blocks[index] = { ...next, type: "wait", count: block.count, record: block.record })),
        ),
        this._stepper("field.count", `${block.count}×`, (step) =>
          set({ count: Math.min(MAX_COUNT, Math.max(1, block.count + step)) }),
        ),
      ],
      pause: () => [
        this._stepper("field.seconds", this._seconds(block.seconds), (step) => {
          const size = block.seconds + step > 10 ? 5 : block.seconds + step > 3 ? 1 : 0.5;
          const next = Math.round((block.seconds + step * size) / size) * size;
          set({ seconds: Math.min(60, Math.max(0.5, next)) });
        }),
        h("p", { class: "note" }, this.t("block.pause_note")),
      ],
      sound: () => [
        this._grid("sound", SOUNDS, block.sound, (key) => this.t(`sound.${key}`), (sound) => {
          this._sounds.unlock();
          this._sounds.play(sound, block.volume);
          set({ sound });
        }),
        (this._speakers.length > 0 || speakersOf(block).length > 0) && this._places(block, set),
        this._adjustable(block) &&
          this._level("volume", VOLUME, block.volume, (volume) => {
            // Speakers at home stay silent while somebody builds.
            if (volume && onPage(block)) this._sounds.play(block.sound, volume);
            set({ volume });
          }),
        onPage(block) && h("p", { class: "note" }, this.t(this._sounds.muted ? "block.muted_note" : "block.sound_note")),
        speakersOf(block).length > 0 &&
          h("p", { class: "note" }, this.t(block.volume && this._adjustable(block) ? "block.volume_note" : "block.speaker_note")),
      ],
      act: () => {
        const thing = this._thing(block.thing);
        return [
          this._thingGrid("deeds", block.thing, (id) => set(this._pick("deeds", id, block.deed))),
          thing?.deeds.length > 1 &&
            this._labelled("field.deed", "either", thing.deeds, (deed) =>
              this._option(`deed-${deed}`, deed === block.deed, CHANGES[`${thing.kind}_${deed}`] ?? DEEDS[deed], this.t(`deed.${deed}`), () =>
                set({
                  deed,
                  tint: deed === "color" ? "purple" : undefined,
                  brightness: LIT.includes(deed) ? block.brightness : undefined,
                }),
              ),
            ),
          block.deed === "color" &&
            thing &&
            this._labelled("field.tint", "tints", Object.keys(TINTS), (tint) =>
              h("button", {
                "aria-pressed": String(tint === block.tint),
                "aria-label": this.t(`tint.${tint}`),
                title: this.t(`tint.${tint}`),
                "data-focus": `tint-${tint}`,
                style: { background: TINTS[tint] },
                onclick: () => set({ tint }),
              }),
            ),
          this._dimmable(block) &&
            this._level("brightness", BRIGHTNESS, block.brightness, (brightness) => set({ brightness })),
          this._dimmable(block) &&
            block.brightness &&
            block.deed === "toggle" &&
            h("p", { class: "note" }, this.t("block.brightness_note")),
        ];
      },
    }[block.type]();
    const move = (step) => {
      this._sheet.index += step;
      this._edit((p) => {
        const blocks = p.rows[row].blocks;
        blocks.splice(index + step, 0, ...blocks.splice(index, 1));
      });
    };
    return [
      h("h2", {}, this._sentence(block)),
      ...fields,
      data.stop &&
        this._labelled("field.when", "either", [false, true], (record) =>
          this._option(`when-${record}`, record === Boolean(block.record), record ? "mdi:trophy" : "mdi:repeat", this.t(record ? "clock.on_record" : "clock.always"), () =>
            set({ record: record || undefined }),
          ),
        ),
      h(
        "div",
        { class: "actions" },
        h(
          "button",
          {
            class: "delete",
            "aria-label": this.t("action.delete"),
            onclick: () => {
              close();
              this._edit((p) => p.rows[row].blocks.splice(index, 1));
            },
          },
          icon("mdi:delete"),
          h("span", {}, this.t("action.delete")),
        ),
        this._mover("left", "mdi:arrow-left", index === 0, () => move(-1)),
        this._mover("right", "mdi:arrow-right", index === data.blocks.length - 1, () => move(1)),
        h("button", { class: "done", "data-focus": "done", onclick: close }, this.t("action.done")),
      ),
    ];
  }

  /** All about the times of a stopwatch. */
  _timesSheet(row, r, done) {
    const title = h("h2", {}, this.t("sentence.stopwatch", { start: this._what(row.start), stop: this._what(row.stop) }));
    const times = this._timesOf(row);
    if (!times) return [title, h("p", { class: "note" }, this.t("clock.none_help")), done];
    const { count, total, best, latest } = times;
    const slowest = Math.max(...latest);
    const fact = (picture, key, value) => h("div", {}, icon(picture), h("strong", {}, this._time(value)), h("small", {}, this.t(key)));
    return [
      title,
      h(
        "div",
        { class: "stats" },
        fact("mdi:trophy", "clock.best", best),
        fact("mdi:history", "clock.last", latest[0]),
        fact("mdi:approximately-equal", "clock.average", total / count),
      ),
      h(
        "ol",
        { class: "runs", "aria-label": this.t("clock.latest") },
        latest.map((seconds, i) =>
          h(
            "li",
            { class: seconds === best ? "best" : "" },
            h("span", {}, `${count - i}.`),
            h("i", { class: "bar" }, h("i", { style: { width: `${(seconds / slowest) * 100}%` } })),
            h("strong", {}, this._time(seconds)),
            seconds === best && icon("mdi:trophy"),
          ),
        ),
      ),
      h(
        "div",
        { class: "actions" },
        h(
          "button",
          { class: "delete", "aria-label": this.t("clock.clear"), onclick: () => this._openSheet({ kind: "clear", row: r }) },
          icon("mdi:delete"),
          h("span", {}, this.t("clock.clear")),
        ),
        done.firstChild,
      ),
    ];
  }

  /** Nobody gets a record back, so ask first. */
  _clearSheet(row, r) {
    const back = () => this._openSheet({ kind: "times", row: r });
    return [
      h("h2", {}, this.t("clock.clear_question")),
      h("p", { class: "note" }, this.t("clock.clear_help")),
      h(
        "div",
        { class: "actions" },
        h("button", { onclick: back }, this.t("action.keep")),
        h(
          "button",
          {
            class: "done",
            onclick: () => {
              this._call("clear_times", { program_id: this._draft.id, stopwatch: { start: row.start, stop: row.stop } });
              back();
            },
          },
          this.t("clock.clear"),
        ),
      ),
    ];
  }

  _mover(key, name, disabled, onclick) {
    return h(
      "button",
      { class: "square", "data-focus": key, disabled, onclick, "aria-label": this.t(`action.${key}`), title: this.t(`action.${key}`) },
      icon(name),
    );
  }

  _option(key, chosen, name, text, onclick, cls = "") {
    return h(
      "button",
      { class: `option ${cls}`, "aria-pressed": String(chosen), "data-focus": key, onclick },
      name && icon(name),
      h("span", {}, text),
    );
  }

  _colors(chosen, any, onchange) {
    return h(
      "div",
      { class: "colors", role: "group", "aria-label": this.t("field.color") },
      [...COLORS, ...(any ? ["any"] : [])].map((color) =>
        this._option(`color-${color}`, color === chosen, null, this.t(`color.${color}`), () => onchange(color), color),
      ),
    );
  }

  /** What to listen for: a signal of the track, or something that happens at home. */
  _listen(data, signal, onchange) {
    const home = atHome(data);
    const thing = home ? this._thing(data.thing) : undefined;
    const nothing = !this._things("changes").length;
    const side = (chosen, name, key, onclick) =>
      h("button", { "aria-pressed": String(chosen), "data-focus": key, class: key === "from.home" ? "home" : "", onclick }, icon(name), this.t(key));
    return h(
      "div",
      { class: "fields" },
      h(
        "div",
        { class: "sides", role: "group", "aria-label": this.t("field.source") },
        side(!home, "mdi:circle-multiple", "from.track", () => home && onchange({ source: signal.source, color: signal.color })),
        side(home, VERBS.act, "from.home", () => !home && onchange(this._pick("changes"))),
      ),
      !home && !COLORLESS.includes(data.source) && this._colors(data.color, true, (color) => onchange({ source: data.source, color })),
      !home && this._sources(data.source, (source) => onchange({ source, color: COLORLESS.includes(source) ? "any" : data.color })),
      home && nothing && h("p", { class: "note" }, this.t("home.nothing_shared")),
      home && !nothing && this._thingGrid("changes", data.thing, (id) => onchange(this._pick("changes", id, data.change))),
      thing?.changes.length > 1 &&
        this._labelled("field.change", "either", thing.changes, (change) =>
          this._option(
            `change-${change}`,
            change === data.change,
            CHANGES[changeOf(thing, change)],
            this.t(`change.${changeOf(thing, change)}`),
            () => onchange({ thing: data.thing, change }),
          ),
        ),
    );
  }

  _thingGrid(field, chosen, onchange) {
    const things = this._things(field);
    const choose = (thing) => {
      onchange(thing.id);
      this._dialog
        .querySelector('[data-focus^="deed-"], [data-focus^="change-"]')
        ?.scrollIntoView({ block: "nearest" });
    };
    const option = (thing) =>
      this._option(`thing-${thing.id}`, thing.id === chosen, thing.icon ?? KINDS[thing.kind], thing.name, () => choose(thing));
    if (things.length <= FEW) return this._labelled("field.thing", "grid", things, option);

    const find = (this._sheet.find ??= { text: "", kind: null });
    const found = h("div", { class: "fields" });
    const show = () => {
      const words = plain(find.text).split(/\s+/);
      const matches = things.filter(
        (thing) => (!find.kind || thing.kind === find.kind) && words.every((word) => plain(thing.name).includes(word)),
      );
      const shown = matches.slice(0, FEW);
      // What is chosen stays in sight.
      const current = this._thing(chosen);
      if (current && !shown.includes(current)) shown.unshift(current);
      const more = matches.length - FEW;
      fill(
        found,
        shown.length > 0 && h("div", { class: "grid" }, shown.map(option)),
        !matches.length && h("p", { class: "note", role: "status" }, this.t("find.nothing")),
        more > 0 && h("p", { class: "note" }, this.t("find.more", { count: more })),
      );
    };
    show();
    const kinds = Object.keys(KINDS).filter((kind) => things.some((thing) => thing.kind === kind));
    return h(
      "div",
      { class: "labelled", role: "group", "aria-label": this.t("field.thing") },
      h("strong", {}, this.t("field.thing")),
      h("input", {
        type: "search",
        value: find.text,
        placeholder: this.t("find.text"),
        "aria-label": this.t("find.text"),
        "data-focus": "find",
        oninput: (event) => {
          find.text = event.target.value;
          show();
        },
      }),
      kinds.length > 1 &&
        h(
          "div",
          { class: "kinds" },
          kinds.map((kind) =>
            h(
              "button",
              {
                "aria-pressed": String(kind === find.kind),
                "data-focus": `kind-${kind}`,
                onclick: () => {
                  find.kind = kind === find.kind ? null : kind;
                  this._renderSheet();
                },
              },
              icon(KINDS[kind]),
              this.t(`kind.${kind}`),
            ),
          ),
        ),
      found,
    );
  }

  /** Where a sound comes from: this page, speakers at home, or both. */
  _places(block, set) {
    const chosen = speakersOf(block);
    const choose = (page, speakers) =>
      // Somebody has to play it.
      set({ page: page || !speakers.length ? undefined : false, speakers: speakers.length ? speakers : undefined });
    // Whoever chooses again does not want those that are gone.
    const there = chosen.filter((id) => this._thing(id));
    return this._labelled("field.speaker", "grid", ["", ...this._speakers.map((thing) => thing.id)], (id) => {
      if (!id)
        return this._option("speaker-page", onPage(block), "mdi:tablet-cellphone", this.t("home.page"), () =>
          choose(!onPage(block), there),
        );
      const { name, icon: own } = this._thing(id);
      return this._option(`speaker-${id}`, chosen.includes(id), own ?? KINDS.speaker, name, () =>
        choose(onPage(block), there.includes(id) ? there.filter((other) => other !== id) : [...there, id]),
      );
    });
  }

  /** A tick to set how loud or how bright, and then a slider. Without it nothing changes. */
  _level(name, first, chosen, onchange) {
    const output = h("output", {}, chosen && this._percent(chosen));
    const release = () => (this._sliding = false);
    return h(
      "div",
      { class: "level" },
      h(
        "label",
        {},
        h("input", {
          type: "checkbox",
          checked: Boolean(chosen),
          "data-focus": name,
          onchange: (event) => onchange(event.target.checked ? first : undefined),
        }),
        this.t(`block.${name}`),
      ),
      chosen &&
        h("input", {
          type: "range",
          min: LEVEL_STEP,
          max: 100,
          step: LEVEL_STEP,
          value: chosen,
          "aria-label": this.t(`field.${name}`),
          "data-focus": "level",
          onpointerdown: () => {
            this._sliding = true;
            for (const end of ["pointerup", "pointercancel"]) window.addEventListener(end, release, { once: true });
          },
          oninput: (event) => (output.textContent = this._percent(event.target.value)),
          onchange: (event) => {
            release();
            onchange(Number(event.target.value));
          },
        }),
      chosen && output,
    );
  }

  /** Choices below a question. */
  _labelled(key, cls, choices, option) {
    return h(
      "div",
      { class: "labelled", role: "group", "aria-label": this.t(key) },
      h("strong", {}, this.t(key)),
      h("div", { class: cls }, choices.map(option)),
    );
  }

  _sources(chosen, onchange) {
    return this._elements("source", SOURCES, chosen, onchange);
  }

  /** Choose an element first, and then what exactly it tells or does. */
  _elements(name, choices, chosen, onchange) {
    const element = ELEMENTS[chosen] ?? chosen;
    const elements = Object.entries(choices).filter(([key]) => (ELEMENTS[key] ?? key) === key);
    const variants = (VARIANTS[element] ?? []).filter((key) => key in choices);
    return [
      this._grid(
        name,
        Object.fromEntries(elements),
        element,
        (key) => this._short(name, key),
        // Another tap on the same element does not undo the choice below.
        (key) => {
          if (key === element) return;
          onchange(key);
          this._dialog.querySelector('[data-focus^="variant-"]')?.scrollIntoView({ block: "nearest" });
        },
      ),
      variants.length > 1 &&
        this._labelled("field.variant", "either", variants, (key) =>
          this._option(`variant-${key}`, key === chosen, choices[key], this.t(`variant.${key}`), () => onchange(key)),
        ),
    ];
  }

  /** What fits on a block: the element, or what is special about it. */
  _short(name, key) {
    if ((ELEMENTS[key] ?? key) !== key) return this.t(`variant.${key}`);
    return name === "target" ? this.t(`target.${key}`) : this.t(`source.${key}`);
  }

  /** What is listened for, and where it comes from. A marble takes the place of the color. */
  _from({ source, color }) {
    if (ofMarble(source)) return { color: this._signalFace({ source, color })[1], source: this.t("source.color_sensor") };
    return { color: this.t(`color.${color}`), source: this._who("source", source) };
  }

  /** The element, with what is special about it. */
  _who(name, key) {
    const element = ELEMENTS[key] ?? key;
    if (element === key) return this._short(name, key);
    return this.t("variant.of", { element: this._short(name, element), variant: this._short(name, key) });
  }

  _grid(name, choices, chosen, text, onchange) {
    return h(
      "div",
      { class: "grid", role: "group", "aria-label": this.t(`field.${name}`) },
      Object.entries(choices).map(([key, picture]) =>
        this._option(`${name}-${key}`, key === chosen, picture, text(key), () => onchange(key)),
      ),
    );
  }

  _stepper(key, value, onstep) {
    const button = (step, name, label) =>
      h(
        "button",
        { class: "square", "data-focus": `${key}${step}`, "aria-label": this.t(label), onclick: () => onstep(step) },
        icon(name),
      );
    return h(
      "div",
      { class: "stepper", role: "group", "aria-label": this.t(key) },
      button(-1, "mdi:minus", "action.less"),
      h("output", {}, value),
      button(1, "mdi:plus", "action.more"),
    );
  }

  // Dragging, with a finger or a mouse

  _grab(event, source) {
    this._dragged = false;
    if (event.button || this._running || this._drag) return;
    const move = (e) => e.pointerId === event.pointerId && this._dragTo(e);
    const drop = (e) => e.pointerId === event.pointerId && this._drop();
    const cancel = (e) => e.pointerId === event.pointerId && this._cancelDrag();
    this._drag = { source, tile: event.currentTarget, x: event.clientX, y: event.clientY };
    // A finger on a block of the program scrolls the page, unless it rests first.
    if (event.pointerType === "touch" && source.index !== undefined)
      this._drag.hold = setTimeout(() => {
        this._drag.hold = null;
        this._lift();
      }, HOLD_TIME);
    this._drag.release = () => {
      clearTimeout(this._drag.hold);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", drop);
      window.removeEventListener("pointercancel", cancel);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", drop);
    window.addEventListener("pointercancel", cancel);
  }

  _dragTo(event) {
    const drag = this._drag;
    if (!drag.ghost) {
      if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < DRAG_DISTANCE) return;
      if (drag.hold) {
        this._cancelDrag();
        return;
      }
      this._lift();
    }
    this._float(event.clientX, event.clientY);
    const view = this._stage.getBoundingClientRect();
    if (event.clientY < view.top + SCROLL_EDGE) this._stage.scrollBy(0, -SCROLL_EDGE / 4);
    else if (event.clientY > view.bottom - SCROLL_EDGE) this._stage.scrollBy(0, SCROLL_EDGE / 4);
    this._stage.querySelectorAll(".drop").forEach((el) => el.classList.remove("drop"));
    drag.to = this._target(event.clientX, event.clientY);
    drag.to?.cell?.classList.add("drop");
    this.classList.toggle("binning", Boolean(drag.to?.bin));
  }

  _lift() {
    const drag = this._drag;
    const box = drag.tile.getBoundingClientRect();
    drag.dx = drag.x - box.left;
    drag.dy = drag.y - box.top;
    drag.ghost = drag.tile.cloneNode(true);
    drag.ghost.classList.add("flying");
    drag.ghost.style.width = `${box.width}px`;
    drag.ghost.style.height = `${box.height}px`;
    this.shadowRoot.append(drag.ghost);
    drag.tile.classList.add("lifted");
    this.classList.add("dragging");
    this.classList.toggle("binnable", drag.source.index !== undefined);
    this._dragged = true;
    this._float(drag.x, drag.y);
  }

  _float(x, y) {
    const { ghost, dx, dy } = this._drag;
    ghost.style.transform = `translate(${x - dx}px, ${y - dy}px) rotate(-3deg)`;
  }

  _target(x, y) {
    if (y > this._dock.getBoundingClientRect().top) return this._drag.source.index === undefined ? null : { bin: true };
    for (const row of this._stage.querySelectorAll(".row")) {
      const box = row.getBoundingClientRect();
      if (y < box.top || y > box.bottom) continue;
      const cells = [...row.querySelectorAll('.cell[data-at]:not([data-at="-1"], [data-at="stop"])')];
      const cell =
        cells.find((el) => {
          const place = el.getBoundingClientRect();
          return y < place.bottom && x < place.left + place.width / 2;
        }) ?? cells.at(-1);
      const index = cell.dataset.at === "end" ? cells.length - 1 : Number(cell.dataset.at);
      return { cell, row: Number(row.dataset.row), index };
    }
    return null;
  }

  _drop() {
    const { source, to, ghost } = this._drag;
    this._cancelDrag();
    if (!ghost) return;
    // The click that follows belongs to the drag.
    setTimeout(() => (this._dragged = false));
    if (!to) return;
    if (source.type) {
      this._insert(to.row, to.index, this._newBlock(source.type));
      return;
    }
    if (!to.bin && to.row !== source.row && this._draft.rows[to.row].blocks.length >= MAX_BLOCKS) {
      this._toast(this.t("row.full", { count: MAX_BLOCKS }));
      return;
    }
    if (!to.bin) this._row = to.row;
    this._edit((p) => {
      const [block] = p.rows[source.row].blocks.splice(source.index, 1);
      if (to.bin) return;
      const index = to.row === source.row && to.index > source.index ? to.index - 1 : to.index;
      p.rows[to.row].blocks.splice(index, 0, block);
    });
  }

  _cancelDrag() {
    if (!this._drag) return;
    this._drag.release();
    this._drag.ghost?.remove();
    this._drag.tile.classList.remove("lifted");
    this._drag = null;
    this.classList.remove("dragging", "binnable", "binning");
    this._stage.querySelectorAll(".drop").forEach((el) => el.classList.remove("drop"));
    if (this._renderAfterDrag) {
      this._renderAfterDrag = false;
      this._render();
    }
  }
}

/* A colour always means the same. Red, green and blue are the signals, like on the elements,
 * light blue is what is at home, in the colour of Home Assistant, and yellow is sound. All
 * else is quiet: slate and light gold, like the icon. Filled means doing something, outlined
 * means listening. Backgrounds and text are those of the theme, with a tint. */
const STYLE = `
:host {
  --red: #db3233;
  --green: #168942;
  --blue: #2f6ae0;
  --yellow: #f7c548;
  --home: #18bcf2;
  --home-dark: #0089b3;
  --silver-dark: #66727f;
  --gold-dark: #97690b;
  --page: #2e4559;
  --on-color: #fff;
  --pause: #efe6d4;
  --sand: #e3c78f;
  --on-pause: #2a2620;
  --rail: #ecd7ab;
  --rail-dark: #cfb179;
  --surface: var(--card-background-color, #fff);
  --ground: color-mix(in srgb, #e8c88a 16%, var(--primary-background-color, #fafafa));
  --ink: color-mix(in srgb, var(--page) 45%, var(--primary-text-color, #141414));
  --soft: color-mix(in srgb, var(--page) 50%, var(--secondary-text-color, #5e5e5e));
  --line: color-mix(in srgb, #e0c58e 45%, var(--divider-color, #e0e0e0));
  --quiet: color-mix(in srgb, #e8c88a 20%, var(--surface));
  --edge: inset 0 -5px 0 rgb(0 0 0 / .13);
  --tile: 78px;
  --gap: 12px;
  --loop: 46px;
  display: flex;
  flex-direction: column;
  height: 100vh;
  height: 100dvh;
  color: var(--ink);
  background: var(--ground);
  font: 500 16px/1.35 ui-rounded, "SF Pro Rounded", Quicksand, Nunito, var(--ha-font-family-body, Roboto), sans-serif;
  -webkit-user-select: none;
  user-select: none;
  -webkit-touch-callout: none;
}
:host(.dark) {
  --red: #fb756e;
  --green: #54ce76;
  --blue: #75a3f9;
  --home-dark: #18bcf2;
  --silver-dark: #aab4bf;
  --gold-dark: #f3c14b;
  --page: #ecd09a;
  --on-color: #16202a;
  --pause: #cbbfa6;
  --sand: #a8925f;
  --rail: #8d7c56;
  --rail-dark: #5d5238;
  --surface: color-mix(in srgb, #2e4559 34%, var(--card-background-color, #1c1c1c));
  --ground: color-mix(in srgb, #2e4559 26%, var(--primary-background-color, #111));
  --ink: color-mix(in srgb, var(--page) 14%, var(--primary-text-color, #e1e1e1));
  --soft: color-mix(in srgb, var(--page) 14%, var(--secondary-text-color, #9b9b9b));
  --line: color-mix(in srgb, #7f97ab 45%, var(--divider-color, #2e2e2e));
  --quiet: color-mix(in srgb, #3f5d77 55%, var(--surface));
}
* { box-sizing: border-box; }
[hidden] { display: none !important; }
button, input { font: inherit; color: inherit; }
button { border: 0; background: none; padding: 0; cursor: pointer; }
button:disabled { cursor: default; opacity: .45; }
:focus-visible { outline: 3px solid var(--ink); outline-offset: 2px; }
h1, h2, p { margin: 0; }
/* With a size of its own nothing jumps while the picture is loaded. */
ha-icon { display: inline-flex; flex: none; width: var(--mdc-icon-size); height: var(--mdc-icon-size); --mdc-icon-size: 24px; }

header {
  display: flex; align-items: center; gap: 12px; flex: none;
  height: var(--header-height, 56px); padding: 0 4px;
  background: var(--app-header-background-color, var(--ground));
  color: var(--app-header-text-color, var(--ink));
  border-bottom: 1px solid var(--line);
}
header h1 { font-size: 20px; font-weight: 600; flex: 1; min-width: 5em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
header .menu, header .mute { flex: none; width: 48px; height: 48px; display: grid; place-items: center; border-radius: 50%; }
header .menu { display: none; }
:host(.narrow) header .menu { display: grid; }
:host(:not(.narrow)) header { padding-left: 24px; }
.stone { width: 24px; height: 24px; }
.stone .red { fill: var(--red); } .stone .green { fill: var(--green); } .stone .blue { fill: var(--blue); }
.stone [class] { stroke: var(--surface); stroke-width: 1.6; }
.status { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 14px; white-space: nowrap; }
.status > span { overflow: hidden; text-overflow: ellipsis; }
.status.dot::before { content: ""; flex: none; width: 10px; height: 10px; border-radius: 50%; border: 2px solid currentColor; }
.status.connected::before { background: currentColor; }
header .status { max-width: 60%; }

.page { flex: 1; min-height: 0; display: flex; flex-direction: column; }
nav { display: flex; gap: 10px; padding: 14px 24px 4px; overflow-x: auto; flex: none; }
nav.connects { padding-bottom: 6px; background: var(--quiet); border-bottom: 1px solid var(--line); }
.connect {
  display: grid; align-content: center; gap: 2px; flex: 0 1 auto; min-width: 128px; max-width: 300px; min-height: 56px; padding: 6px 16px 8px;
  border-radius: 16px 16px 6px 6px; border-bottom: 5px solid transparent; text-align: left; color: var(--soft);
}
.connect strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.connect[aria-current] { background: var(--surface); border-color: var(--page); color: var(--ink); }
.program {
  display: flex; align-items: center; gap: 8px; flex: none; min-height: 48px; padding: 0 16px 0 12px;
  border-radius: 24px; background: var(--surface); border: 2px solid var(--line); font-weight: 600;
}
.program[aria-current] { border-color: var(--page); background: var(--quiet); }
.program.add { border-style: dashed; background: none; color: var(--soft); }
main { flex: 1; min-height: 0; overflow-y: auto; padding: 14px 24px 24px; display: flex; flex-direction: column; gap: 14px; }
.title { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.badge {
  --size: 30px; flex: none; width: var(--size); height: var(--size); display: grid; place-items: center; border-radius: calc(var(--size) * .27);
  background-image: linear-gradient(rgb(255 255 255 / .18), transparent 60%); box-shadow: inset 0 calc(var(--size) * -.035) 0 rgb(0 0 0 / .2);
}
.badge .stone { width: 86%; height: 86%; }
.badge ha-icon { --mdc-icon-size: calc(var(--size) * .68); color: inherit; }
.picture { border-radius: 16px; }
.picture .badge { --size: 52px; }
.picture:disabled { opacity: 1; }
.title input {
  flex: 1 1 140px; min-width: 0; height: 48px; padding: 0 10px; font-size: 25px; font-weight: 700;
  border: 0; border-radius: 12px; background: none; -webkit-user-select: text; user-select: text;
}
.title input:hover:enabled, .title input:focus { background: var(--surface); }
.toggle { display: flex; align-items: center; gap: 8px; min-height: 48px; padding: 0 16px 0 12px; border-radius: 24px; border: 2px solid var(--line); color: var(--soft); font-weight: 600; text-align: left; line-height: 1.2; }
.toggle[aria-checked="true"] { border-color: var(--page); background: var(--quiet); color: var(--ink); }
.tools { display: flex; }
.tool { width: 48px; height: 48px; border-radius: 50%; display: grid; place-items: center; color: var(--soft); }
.tool:hover:enabled { background: var(--line); color: var(--ink); }

.row { padding: 18px 20px 12px; border-radius: 24px; background: var(--surface); border: 2px solid transparent; }
.row.selected { border-color: var(--rail); }
.row .remove { margin-top: calc((var(--tile) - 48px) / 2); }
.track { position: relative; display: flex; flex-wrap: wrap; row-gap: 14px; }
/* A station above, the rail below. The rail is part of every cell, so it can wrap. */
.cell { position: relative; padding: 0 calc(var(--gap) / 2) 34px; }
.cell::after {
  content: ""; position: absolute; left: -.5px; right: -.5px; bottom: 6px; height: 12px;
  background: linear-gradient(var(--rail-dark), var(--rail) 35%, var(--rail) 65%, var(--rail-dark));
}
.cell:first-child::after { border-radius: 6px 0 0 6px; left: calc(var(--gap) / 2); }
.cell.end::after { right: 50%; border-radius: 0 6px 6px 0; }
.cell.slot { display: none; }
.row.selected .cell.slot, :host(.dragging) .cell.slot { display: block; }
.cell.drop::before { content: ""; position: absolute; left: -3px; top: 0; bottom: 30px; width: 6px; border-radius: 3px; background: var(--page); }

.tile {
  position: relative; width: var(--tile); height: var(--tile); border-radius: 18px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px;
  background: var(--quiet); touch-action: pan-y; transition: transform .15s;
}
.tile > ha-icon { --mdc-icon-size: 31px; position: relative; }
.tile > .stone { width: 35px; height: 35px; margin: -2px 0; position: relative; flex: none; }
.tile small { position: relative; max-width: 100%; padding: 0 1px; font-size: 12px; font-weight: 700; line-height: 1.2; text-align: center; hyphens: auto; overflow-wrap: anywhere; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.tile .verb { position: absolute; top: 5px; left: 6px; --mdc-icon-size: 15px; opacity: .85; }
.tile b { font-size: 11px; font-weight: 700; line-height: 1; color: var(--soft); }
.tile em {
  position: absolute; top: -8px; right: -8px; min-width: 28px; height: 25px; padding: 0 6px; border-radius: 13px;
  display: grid; place-items: center; background: var(--ink); color: var(--surface); font-style: normal; font-size: 13px; font-weight: 800;
}
.red { --c: var(--red); } .green { --c: var(--green); } .blue { --c: var(--blue); } .any { --c: var(--page); } .home { --c: var(--home); }
.silver { --c: #aab4bf; --on-color: #1d2733; } .gold { --c: #f3c14b; --on-color: #3d2a00; }
.tile.send { background: var(--c); color: var(--on-color); box-shadow: var(--edge); }
.tile.act, .piece.act { background: var(--home); color: #00263a; box-shadow: var(--edge); }
.tile em.tint { min-width: 25px; padding: 0; border: 4px solid var(--surface); box-shadow: 0 0 0 2px var(--ink); }
.tile em ha-icon { --mdc-icon-size: 18px; }
/* In the middle: to the left is what the block does, to the right how. */
.tile em.record { top: -14px; right: auto; left: 50%; translate: -50%; background: var(--page); color: var(--on-color); }
.tile.wait, .tile.listen { background: var(--surface); color: var(--c); border: 4.5px solid var(--c); }
.tile.wait small, .tile.listen small { color: var(--ink); }
.tile.wait.home, .tile.listen.home { color: var(--home-dark); }
.tile.wait.silver, .tile.listen.silver { color: var(--silver-dark); }
.tile.wait.gold, .tile.listen.gold { color: var(--gold-dark); }
.tile.any { border-color: transparent; background: linear-gradient(var(--surface), var(--surface)) padding-box, conic-gradient(var(--red) 0 33%, var(--green) 0 66%, var(--blue) 0) border-box; }
.tile.pause, .piece.pause { background: var(--pause); color: var(--on-pause); box-shadow: var(--edge); }
.tile.pause { overflow: hidden; }
.tile.sound, .piece.sound { background: var(--yellow); color: #3d2a00; box-shadow: var(--edge); }
.tile.listen { width: calc(var(--tile) + 30px); border-radius: 32px 18px 18px 32px; }
.tile.end.to { border-radius: 18px 32px 32px 18px; }
/* Two buttons: play on the left, what the row waits for on the right. */
.tile.start { width: 132px; border-radius: 44px 18px 18px 44px; flex-direction: row; align-items: stretch; gap: 0; }
.tile.start:not(.listen) { --c: var(--page); background: var(--surface); color: var(--c); border: 4.5px solid var(--c); }
.play { position: relative; flex: none; width: 46px; display: grid; place-items: center; border-radius: 38px 0 0 38px; background: var(--c); color: var(--on-color); }
.home > .play { color: #00263a; }
.play ha-icon { --mdc-icon-size: 34px; transition: transform .15s; }
.play:hover:enabled ha-icon { transform: scale(1.15); }
.play:disabled { opacity: 1; }
.play:disabled ha-icon, .row.busy .play ha-icon { opacity: .4; }
.play kbd { display: none; position: absolute; bottom: 2px; left: 50%; translate: -50%; min-width: 15px; padding: 0 3px; border-radius: 4px; background: color-mix(in srgb, currentColor 28%, transparent); font: inherit; font-size: 10.5px; font-weight: 800; line-height: 15px; text-align: center; }
.what { flex: 1; min-width: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; padding: 0 2px; border-radius: 0 13px 13px 0; }
.what > ha-icon { --mdc-icon-size: 27px; }
.what > .stone { width: 26px; height: 26px; flex: none; }
.tile .what small { font-size: 11px; line-height: 1.1; color: var(--ink); }
.tile .what b { font-size: 10px; white-space: nowrap; }
@media (hover: hover) and (pointer: fine) {
  :host(:not(.phone)) .play kbd { display: block; }
  :host(:not(.phone)) .play ha-icon { margin-bottom: 13px; }
}
.tile.ghost { background: none; border: 3px dashed var(--line); color: var(--soft); }
.tile.lifted { opacity: .25; }
.sand { position: absolute; inset: 0; background: var(--sand); transform: scaleY(0); transform-origin: bottom; }
.active .sand { animation: sand var(--seconds) linear forwards; }
@keyframes sand { from { transform: scaleY(0); } to { transform: scaleY(1); } }
.active .tile { transform: translateY(-6px) scale(1.06); }
:host(.running) .row .cell:not(.active) :is(.tile:not(.start), .what) { opacity: .55; }
.cell.wide { flex: 0 1 330px; }
.clock {
  display: flex; align-items: stretch; width: 100%; height: var(--tile); border-radius: 18px; overflow: hidden; text-align: left;
  background: var(--quiet); box-shadow: inset 0 0 0 3px var(--page); font-variant-numeric: tabular-nums;
}
.clock .now { flex: 1; min-width: 0; display: grid; align-content: center; padding-left: 18px; white-space: nowrap; }
.clock small { font-size: 12px; font-weight: 700; line-height: 1.2; color: var(--soft); }
.clock strong { font-size: 32px; font-weight: 800; line-height: 1.15; }
.clock .facts { display: none; align-content: center; gap: 2px; padding: 0 14px 0 10px; font-size: 14px; font-weight: 700; white-space: nowrap; }
.clock.measured .facts { display: grid; }
.clock .facts > span { display: flex; align-items: center; gap: 6px; }
.clock:not(.ticking) .last { display: none; }
.clock ha-icon { --mdc-icon-size: 17px; color: var(--soft); }
.clock .best ha-icon { color: var(--page); }
.loop { width: var(--loop); height: var(--loop); margin-top: calc((var(--tile) - var(--loop)) / 2); border-radius: 50%; display: grid; place-items: center; border: 3px dashed var(--line); color: var(--soft); }
.loop.on { border: 3px solid var(--page); background: var(--quiet); color: var(--page); }
.cell.end { padding-bottom: calc(34px + (var(--tile) - var(--loop)) / 2); }

.marble { display: block; flex: none; width: 14px; height: 14px; border-radius: 50%; background: radial-gradient(circle at 34% 28%, #fff 0 9%, #dfe4ea 22%, #8b95a3 58%, #3d444e 86%, #79828f); }
.marble.rolling {
  position: absolute; left: -13px; top: -26px; width: 26px; height: 26px; margin-top: 1px; pointer-events: none;
  box-shadow: 0 3px 5px rgb(0 0 0 / .35); transition: transform .4s cubic-bezier(.45, .05, .4, 1);
}
.marble.still { transition: none; }
.marble.busy { animation: busy 1.2s ease-in-out infinite alternate; }
@keyframes busy { from { transform: translateX(-2px); } to { transform: translateX(4px); } }

.adds { display: flex; flex-wrap: wrap; gap: 12px; }
.more { display: flex; align-items: center; gap: 8px; min-height: 48px; padding: 0 18px 0 12px; border-radius: 24px; border: 2px dashed var(--line); color: var(--soft); font-weight: 600; }
.banner { display: flex; align-items: center; gap: 12px; padding: 14px 18px; border-radius: 16px; background: var(--surface); border: 2px solid var(--page); }
.banner.other { padding: 8px 10px 8px 20px; }
.banner.other p { flex: 1; }
.banner button { display: flex; align-items: center; gap: 6px; min-height: 44px; padding: 0 16px 0 10px; border-radius: 22px; border: 2px solid var(--page); font-weight: 700; }
.message { display: grid; justify-items: center; gap: 8px; text-align: center; max-width: 460px; margin: 5vh auto 8px; }
.message ha-icon { --mdc-icon-size: 64px; color: var(--page); }
.message .stone { width: 72px; height: 72px; color: var(--page); }
.message h2 { font-size: 26px; font-weight: 700; }
.message p { color: var(--soft); }
.choices { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; width: 100%; max-width: 940px; margin: 8px auto; }
.choice { display: grid; gap: 4px; justify-items: start; align-content: start; text-align: left; padding: 18px; border-radius: 20px; background: var(--surface); border: 2px solid var(--line); }
.choice:hover { border-color: var(--page); }
.choice > ha-icon { --mdc-icon-size: 44px; color: var(--page); }
.choice .badge { --size: 44px; }
.choice strong { font-size: 18px; }
.choice span { font-size: 14px; color: var(--soft); }

footer { flex: none; display: flex; align-items: center; justify-content: center; gap: 24px; padding: 12px 24px max(12px, env(safe-area-inset-bottom)); background: var(--surface); border-top: 1px solid var(--line); }
.hand { display: flex; gap: 10px; }
.call { width: 50px; height: 50px; border-radius: 50%; display: grid; place-items: center; background: var(--c); color: var(--on-color); box-shadow: var(--edge); }
.call:active:enabled { transform: scale(.92); }
.palette { position: relative; display: flex; gap: 10px; flex: 0 1 auto; padding: 0 24px; border: solid var(--line); border-width: 0 1px; }
.piece { width: 78px; height: 64px; border-radius: 16px; display: grid; place-items: center; align-content: center; gap: 2px; touch-action: none; background: var(--quiet); }
.piece ha-icon { --mdc-icon-size: 26px; }
.piece small { font-size: 12.5px; font-weight: 700; }
.piece.send { background: var(--page); color: var(--on-color); box-shadow: var(--edge); }
.piece.wait { background: none; border: 4px solid var(--page); color: var(--page); }
.piece.wait small { color: var(--ink); }
.bin { display: none; position: absolute; inset: 0 14px; border-radius: 18px; align-items: center; justify-content: center; gap: 8px; border: 3px dashed var(--page); background: var(--surface); font-weight: 700; }
:host(.binnable) .bin { display: flex; }
:host(.binning) .bin { background: var(--page); color: var(--on-color); }
.go { display: flex; align-items: center; justify-content: center; gap: 8px; min-width: 140px; height: 64px; padding: 0 26px 0 18px; border-radius: 32px; background: var(--page); color: var(--on-color); box-shadow: var(--edge); font-size: 19px; font-weight: 800; }
.go ha-icon { --mdc-icon-size: 34px; }
.go.stop { background: var(--surface); color: var(--page); border: 4px solid var(--page); box-shadow: none; }

.flying { position: fixed; left: 0; top: 0; z-index: 9; pointer-events: none; box-shadow: 0 14px 28px rgb(0 0 0 / .35); transition: none; }
.heard, .toast { position: fixed; left: 50%; z-index: 8; display: flex; align-items: center; gap: 10px; padding: 10px 20px; border-radius: 24px; font-weight: 700; opacity: 0; transform: translate(-50%, -12px); transition: opacity .2s, transform .2s; pointer-events: none; }
.heard { top: calc((var(--header-height, 56px) - 42px) / 2); min-height: 42px; padding: 0 18px; white-space: nowrap; background: var(--c); color: var(--on-color); }
.toast { bottom: 108px; max-width: min(560px, 90vw); background: var(--ink); color: var(--surface); }
.heard.shown, .toast.shown { opacity: 1; transform: translate(-50%, 0); }

dialog {
  width: min(620px, 100vw); max-width: none; max-height: 92vh; overflow-y: auto; margin: auto; padding: 24px; border: 0; border-radius: 28px;
  background: var(--surface); color: var(--ink); box-shadow: 0 20px 60px rgb(0 0 0 / .4);
}
dialog:focus { outline: none; }
dialog[open] { display: grid; grid-template-columns: minmax(0, 1fr); gap: 18px; }
dialog::backdrop { background: rgb(0 0 0 / .45); }
dialog h2 { font-size: 22px; font-weight: 700; text-wrap: balance; }
.colors, .either { display: flex; gap: 10px; }
.colors > *, .either > * { flex: 1; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 10px; }
.option { min-height: 76px; padding: 8px 4px; border-radius: 18px; display: grid; place-items: center; align-content: center; gap: 4px; background: var(--quiet); border: 4px solid transparent; font-size: 14px; font-weight: 700; text-align: center; }
.option > ha-icon { --mdc-icon-size: 28px; }
.option > .stone { width: 35px; height: 35px; }
.option .badge { --size: 50px; }
.grid.wide { grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); }
.option[aria-pressed="true"] { border-color: var(--page); }
.colors .option { min-height: 56px; background: var(--c); color: var(--on-color); font-size: 16px; }
.colors .option[aria-pressed="true"] { border-color: var(--ink); }
.colors .option.any { background: conic-gradient(from 210deg, var(--red) 0 33%, var(--green) 0 66%, var(--blue) 0) border-box; }
.colors .option.any span { padding: 2px 10px; border-radius: 12px; background: var(--surface); color: var(--ink); }
.option span { max-width: 100%; hyphens: auto; overflow-wrap: anywhere; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; }
.fields { display: grid; grid-template-columns: minmax(0, 1fr); gap: 18px; }
.labelled { display: grid; grid-template-columns: minmax(0, 1fr); gap: 8px; }
.labelled [type="search"] { min-width: 0; font: inherit; min-height: 48px; padding: 6px 12px; border-radius: 12px; border: 1px solid var(--line); background: var(--surface); color: var(--ink); }
.kinds { display: flex; flex-wrap: wrap; gap: 8px; }
.kinds button { display: flex; align-items: center; gap: 6px; min-height: 44px; padding: 0 14px 0 10px; border-radius: 22px; background: var(--quiet); font-size: 14px; font-weight: 700; }
.kinds ha-icon { --mdc-icon-size: 20px; }
.kinds [aria-pressed="true"] { background: var(--home); color: #00263a; }
.level { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; min-height: 48px; }
.level label { display: flex; align-items: center; gap: 12px; min-height: 48px; font-weight: 700; cursor: pointer; }
.level input { accent-color: var(--page); cursor: pointer; }
.level [type="checkbox"] { width: 26px; height: 26px; margin: 0; }
.level [type="range"] { flex: 1 1 150px; min-width: 0; height: 40px; margin: 0; }
.level output { min-width: 58px; text-align: right; font-weight: 800; font-variant-numeric: tabular-nums; }
.sides { display: flex; padding: 4px; border-radius: 28px; background: var(--quiet); }
.sides button { flex: 1; display: flex; align-items: center; justify-content: center; gap: 8px; min-height: 48px; border-radius: 24px; font-weight: 700; }
.sides [aria-pressed="true"] { background: var(--page); color: var(--on-color); }
.sides .home[aria-pressed="true"] { background: var(--home); color: #00263a; }
.tints { display: grid; grid-template-columns: repeat(auto-fit, 48px); justify-content: space-between; gap: 12px; padding: 6px; }
.tints button { width: 48px; height: 48px; border-radius: 50%; border: 2px solid var(--line); }
.tints [aria-pressed="true"] { box-shadow: 0 0 0 3px var(--surface), 0 0 0 7px var(--ink); }
.ends .option { min-height: 52px; font-size: 16px; }
.stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.stats > div { display: grid; justify-items: center; gap: 2px; padding: 12px 4px; border-radius: 18px; background: var(--quiet); text-align: center; }
.stats > :first-child { box-shadow: inset 0 0 0 3px var(--page); }
.stats strong { font-size: 24px; font-weight: 800; white-space: nowrap; font-variant-numeric: tabular-nums; }
.stats small { font-size: 14px; font-weight: 700; color: var(--soft); }
.stats ha-icon { color: var(--page); }
.runs { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; font-variant-numeric: tabular-nums; }
.runs li { display: grid; grid-template-columns: 44px minmax(0, 1fr) 92px 22px; align-items: center; gap: 10px; }
.runs span, .runs strong { text-align: right; white-space: nowrap; }
.runs span { font-weight: 700; color: var(--soft); }
.runs .bar { height: 14px; border-radius: 7px; background: var(--quiet); overflow: hidden; }
.runs .bar i { display: block; height: 100%; border-radius: 7px; background: var(--rail); }
.runs .best .bar i { background: var(--page); }
.runs ha-icon { --mdc-icon-size: 20px; color: var(--page); }
.stepper { display: flex; align-items: center; justify-content: center; gap: 20px; }
.stepper output { min-width: 110px; text-align: center; font-size: 30px; font-weight: 800; font-variant-numeric: tabular-nums; }
.note { color: var(--soft); font-size: 14px; }
.actions { display: flex; align-items: center; gap: 10px; }
.actions button { min-height: 52px; padding: 0 18px; border-radius: 26px; border: 2px solid var(--line); display: flex; align-items: center; justify-content: center; gap: 8px; font-weight: 700; }
.square { width: 50px; height: 50px; padding: 0 !important; border-radius: 25px; display: grid !important; place-items: center; border: 2px solid var(--line); }
.actions .done { margin-left: auto; min-width: 120px; background: var(--page); color: var(--on-color); border-color: var(--page); }

:host(.small) { --tile: 70px; --gap: 10px; }
:host(.small) nav { padding: 12px 12px 4px; }
:host(.small) nav.connects { padding-bottom: 6px; }
:host(.small) .connect { flex: 1 0 128px; max-width: 200px; padding: 6px 12px 8px; }
:host(.small) .connect strong { white-space: normal; line-height: 1.2; overflow-wrap: anywhere; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; }
:host(.small) main { padding: 12px 12px 20px; }
:host(.small) .row { padding: 18px 7px 10px; }
:host(.small) .title input { font-size: 21px; }
:host(.small) .toggle { flex: 1 1 150px; font-size: 14.5px; }
:host(.small) .tools .tool { width: 40px; }
:host(.small) .tile > ha-icon:not(.verb) { --mdc-icon-size: 28px; }
:host(.small) .tile > .stone { width: 31px; height: 31px; }
:host(.small) .cell.wide { flex: 1 0 100%; }
:host(.small) .tile.listen > ha-icon { --mdc-icon-size: 24px; }
:host(.small) .tile.listen > .stone { width: 26px; height: 26px; }
:host(.small) .tile small { font-size: 11px; padding: 0; }
:host(.small) .what { gap: 0; }
:host(.small) .what > ha-icon { --mdc-icon-size: 23px; }
:host(.small) .what > .stone { width: 22px; height: 22px; }
:host(.small) footer { flex-wrap: wrap; gap: 10px 12px; padding: 10px 12px max(10px, env(safe-area-inset-bottom)); }
:host(.small) .palette { order: -1; flex: 1 0 100%; padding: 0; border: 0; }
:host(.small) .piece { flex: 1; width: auto; height: 56px; }
:host(.small) .bin { inset: 0; }
:host(.small) .call { width: 46px; height: 46px; }
:host(.small) .go { flex: 1; min-width: 0; height: 50px; }
:host(.small) .toast { bottom: 142px; }
/* Five blocks side by side on a phone. Nothing to tap gets smaller than a finger. */
:host(.phone) { --tile: 60px; --gap: 9px; --loop: 44px; }
:host(.phone) .picture .badge { --size: 44px; }
:host(.phone) .title { gap: 8px 10px; }
:host(.phone) .title input { flex-basis: calc(100% - 54px); height: 44px; font-size: 20px; }
:host(.phone) .toggle { min-height: 44px; padding: 0 12px 0 10px; font-size: 13px; }
:host(.phone) .toggle ha-icon, :host(.phone) .tools ha-icon { --mdc-icon-size: 21px; }
:host(.phone) .program { min-height: 42px; padding: 0 14px 0 9px; font-size: 15px; }
:host(.phone) .program .badge { --size: 26px; }
:host(.phone) .more { min-height: 44px; font-size: 15px; }
:host(.phone) .tile { border-radius: 15px; gap: 1px; }
:host(.phone) .tile.wait, :host(.phone) .tile.listen, :host(.phone) .tile.start { border-width: 4px; }
:host(.phone) .tile.start { width: 128px; border-radius: 32px 15px 15px 32px; }
:host(.phone) .play { width: 44px; border-radius: 28px 0 0 28px; }
:host(.phone) .play ha-icon { --mdc-icon-size: 29px; }
:host(.phone) .what > ha-icon { --mdc-icon-size: 18px; }
:host(.phone) .what > .stone { width: 18px; height: 18px; }
:host(.phone) .tile .what small { font-size: 10px; line-height: 1.05; }
:host(.phone) .tile .what b { font-size: 9px; }
:host(.phone) .tile.end.to { border-radius: 15px 28px 28px 15px; }
:host(.phone) .tile > ha-icon:not(.verb) { --mdc-icon-size: 24px; }
:host(.phone) .tile > .stone { width: 27px; height: 27px; }
:host(.phone) .tile.listen > ha-icon:not(.verb) { --mdc-icon-size: 20px; }
:host(.phone) .tile.listen > .stone { width: 21px; height: 21px; }
:host(.phone) .tile.end { width: calc(var(--tile) + 26px); }
:host(.phone) .tile .verb { top: 4px; left: 4px; --mdc-icon-size: 12px; }
:host(.phone) .tile small { font-size: 10.5px; }
:host(.phone) .tile.listen small { font-size: 10px; }
:host(.phone) .tile b { font-size: 9px; }
:host(.phone) .tile em { min-width: 25px; height: 22px; padding: 0 5px; font-size: 12px; }
:host(.phone) .tile em.tint { min-width: 22px; padding: 0; }
:host(.phone) .clock strong { font-size: 26px; }
:host(.phone) .piece { height: 50px; border-radius: 14px; }
:host(.phone) .piece ha-icon { --mdc-icon-size: 22px; }
:host(.phone) .piece small { font-size: 11.5px; }
:host(.phone) .call { width: 44px; height: 44px; }
:host(.phone) .go { height: 46px; font-size: 17px; }
:host(.phone) .go ha-icon { --mdc-icon-size: 28px; }
:host(.phone) .toast { bottom: 130px; }
:host(.phone) .grid:not(.wide) { grid-template-columns: repeat(auto-fill, minmax(76px, 1fr)); gap: 8px; }
:host(.phone) .option { min-height: 68px; padding: 6px 2px; border-width: 3px; border-radius: 15px; font-size: 12.5px; }
:host(.phone) .option > ha-icon { --mdc-icon-size: 25px; }
:host(.phone) .option > .stone { width: 30px; height: 30px; }
:host(.phone) .option .badge { --size: 44px; }
:host(.phone) .option span { -webkit-line-clamp: 3; }
:host(.phone) .colors .option { min-height: 48px; font-size: 14px; }
:host(.phone) .ends .option { min-height: 48px; font-size: 14px; }
@media (max-width: 640px) {
  dialog { margin-bottom: 0; border-radius: 28px 28px 0 0; padding: 18px; }
  .actions .delete { width: 56px; padding: 0; }
  .actions .delete span { display: none; }
  .colors .option { font-size: 15px; }
  .stats strong { font-size: 20px; }
  .runs li { grid-template-columns: 38px minmax(0, 1fr) 84px 22px; gap: 8px; }
  .level label { flex: 1 0 100%; }
}
@media (prefers-reduced-motion: reduce) {
  .marble.rolling, .tile, .heard, .toast { transition: none; }
  .marble.busy { animation: none; }
}
`;

// After an update an open page loads this file again, but a name can be used only once.
// The page that is open stays as it is until the browser loads it anew.
if (!customElements.get("marble-run-panel")) {
  customElements.define("marble-run-page", Page);
  customElements.define("marble-run-panel", Frame);
}
