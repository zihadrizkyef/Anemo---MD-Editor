import {interpolateColors} from 'remotion';

export const FONT = '"Segoe UI", "Segoe UI Variable", system-ui, sans-serif';
export const MONO = 'Consolas, "Cascadia Mono", monospace';

// Warna diambil dari style.css aplikasi. t = 0 terang, t = 1 gelap.
const LIGHT = {
  bg: '#fbfafd',
  bgAlt: '#f3f0f9',
  tabbar: '#efedf4',
  fg: '#1f1830',
  muted: '#6b6382',
  border: '#e0dcea',
  accent: '#d61f69',
  secondary: '#2b0a3d',
};

const DARK = {
  bg: '#15121d',
  bgAlt: '#1c1827',
  tabbar: '#1e1a29',
  fg: '#ede9f5',
  muted: '#a59dba',
  border: '#2e2940',
  accent: '#ff6fa8',
  secondary: '#e2c9f5',
};

export type Palette = typeof LIGHT;

export const palette = (t: number): Palette => {
  const out = {} as Record<keyof Palette, string>;
  for (const k of Object.keys(LIGHT) as (keyof Palette)[]) {
    out[k] = interpolateColors(t, [0, 1], [LIGHT[k], DARK[k]]);
  }
  return out as Palette;
};

export const BRAND = {
  plum: '#2b0a3d',
  magenta: '#d61f69',
  pink: '#ff6fa8',
};
