import type {CSSProperties, FC, ReactNode} from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import {FONT, Palette} from './theme';

const CLAMP = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

// Muncul bertahap dari 0 ke 1 mulai frame `start`.
export const fadeIn = (f: number, start: number, dur = 12) =>
  interpolate(f, [start, start + dur], [0, 1], CLAMP);

// Ketikan: potong teks sesuai jumlah karakter yang sudah "diketik".
export const typed = (text: string, f: number, start: number, perChar: number) =>
  text.slice(0, Math.max(0, Math.min(text.length, Math.floor((f - start) / perChar))));

// Kedip kursor, nyala 15 frame, mati 15 frame.
export const blink = (f: number) => Math.floor(f / 15) % 2 === 0;

export const clampRange = CLAMP;

// Pembungkus adegan: fade masuk dan keluar, dengan warna latar.
export const SceneFade: FC<{dur: number; bg: string; children: ReactNode; style?: CSSProperties}> = ({
  dur,
  bg,
  children,
  style,
}) => {
  const f = useCurrentFrame();
  const opacity = interpolate(f, [0, 8, dur - 8, dur], [0, 1, 1, 0], CLAMP);
  return (
    <AbsoluteFill style={{opacity, background: bg, fontFamily: FONT, ...style}}>{children}</AbsoluteFill>
  );
};

// Judul dan subjudul di bagian atas setiap demo.
export const Caption: FC<{p: Palette; title: string; sub: string}> = ({p, title, sub}) => {
  const f = useCurrentFrame();
  const o = fadeIn(f, 0, 14);
  return (
    <div
      style={{
        position: 'absolute',
        left: 80,
        top: 48,
        opacity: o,
        transform: `translateY(${(1 - o) * 12}px)`,
        fontFamily: FONT,
      }}
    >
      <div style={{width: 48, height: 5, borderRadius: 3, background: p.accent, marginBottom: 14}} />
      <div style={{fontSize: 42, fontWeight: 700, color: p.fg, letterSpacing: -0.5}}>{title}</div>
      <div style={{fontSize: 20, color: p.muted, marginTop: 6}}>{sub}</div>
    </div>
  );
};
