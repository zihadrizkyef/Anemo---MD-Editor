import type {FC} from 'react';
import {AbsoluteFill, Img, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {fadeIn, SceneFade} from '../helpers';
import {BRAND, FONT} from '../theme';

export const OUTRO_DUR = 150;

const CHIPS = ['100% offline', 'Portable, tanpa installer', 'Windows 10 & 11'];

export const Outro: FC = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const logo = spring({frame: f, fps, config: {damping: 14, stiffness: 120}});
  const cta = fadeIn(f, 90, 14);

  return (
    <SceneFade dur={OUTRO_DUR} bg={BRAND.plum}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 25% 80%, #5b1748 0%, ${BRAND.plum} 60%)`,
          alignItems: 'center',
          justifyContent: 'center',
          color: '#ffffff',
          fontFamily: FONT,
        }}
      >
        <Img
          src={staticFile('anemo.svg')}
          style={{width: 96, height: 96, transform: `scale(${logo})`, borderRadius: 22}}
        />
        <div style={{fontSize: 60, fontWeight: 700, letterSpacing: -1.5, marginTop: 18, opacity: fadeIn(f, 10, 14)}}>
          Satu jendela. Tab sebanyak yang kamu butuh.
        </div>
        <div style={{display: 'flex', gap: 14, marginTop: 30}}>
          {CHIPS.map((c, i) => {
            const o = fadeIn(f, 30 + i * 8, 12);
            return (
              <div
                key={c}
                style={{
                  padding: '10px 20px',
                  borderRadius: 999,
                  border: '1px solid rgba(255,255,255,0.25)',
                  background: 'rgba(255,255,255,0.08)',
                  fontSize: 22,
                  opacity: o,
                  transform: `translateY(${(1 - o) * 12}px)`,
                }}
              >
                {c}
              </div>
            );
          })}
        </div>
        <div
          style={{
            marginTop: 44,
            padding: '14px 28px',
            borderRadius: 12,
            background: BRAND.magenta,
            fontSize: 24,
            fontWeight: 600,
            opacity: cta,
            transform: `translateY(${(1 - cta) * 12}px)`,
          }}
        >
          Unduh folder Anemo, lalu jalankan Anemo.exe
        </div>
      </AbsoluteFill>
    </SceneFade>
  );
};
