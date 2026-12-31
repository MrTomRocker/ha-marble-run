/* The icons of the page in the sidebar: the marble on its track and the three colors
 * of the Connect, with a sign that tells whether a program runs.
 *
 * Every page of Home Assistant loads this file, so it does nothing else.
 */

const LOGO = [
  "M3.2 14.2A3.4 3.4 0 1 1 10 14.2A3.4 3.4 0 1 1 3.2 14.2Z",
  "M7.34 7.19A7.05 7.05 0 0 1 13.5 12.73A0.95 0.95 0 0 1 11.64 13.13A5.15 5.15 0 0 0 7.14 9.08A0.95 0.95 0 0 1 7.34 7.19Z",
  "M7.69 3.81A10.45 10.45 0 0 1 16.82 12.03A0.95 0.95 0 0 1 14.96 12.42A8.55 8.55 0 0 0 7.49 5.7A0.95 0.95 0 0 1 7.69 3.81Z",
  "M8.05 0.43A13.85 13.85 0 0 1 20.15 11.32A0.95 0.95 0 0 1 18.29 11.72A11.95 11.95 0 0 0 7.85 2.32A0.95 0.95 0 0 1 8.05 0.43Z",
  "M12.63 21.74A17.77 17.77 0 0 1 1.01 17.95A0.95 0.95 0 0 1 2.19 16.45A15.87 15.87 0 0 0 12.57 19.84A0.95 0.95 0 0 1 12.63 21.74Z",
].join("");
const ICONS = {
  running: `${LOGO}M16 15.2V22.6L22.07 18.9Z`,
  idle: `${LOGO}M15.8 16H21.8V22H15.8Z`,
};

window.customIcons ??= {};
window.customIcons.marble_run = { getIcon: async (name) => ({ path: ICONS[name] }) };
