export const C = { bg: "#0B1017", panel: "#121B26", raise: "#182433", line: "#22303F", grid: "#182230", text: "#E7EDF5", mute: "#9AABBF", dim: "#6C7F95", vwap: "#44C8FF", up: "#2EC4A6", dn: "#FF7566", amber: "#FFB547", gex: "#C59BFF", prev: "#8FA3BA" };
export const FONT = '"IBM Plex Sans Condensed","IBM Plex Sans",system-ui,sans-serif';
export const rgba = (h: string, a: number) => `rgba(${parseInt(h.slice(1, 3), 16)},${parseInt(h.slice(3, 5), 16)},${parseInt(h.slice(5, 7), 16)},${a})`;
