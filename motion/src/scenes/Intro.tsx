import type {FC} from 'react';
import {AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {clampRange, fadeIn, SceneFade} from '../helpers';
import {BRAND, FONT} from '../theme';

export const INTRO_DUR = 150;

export const Intro: FC = () => {
  const f = useCurrentFrame();
  const {fps} = useVideoConfig();
  const logo = spring({frame: f, fps, config: {damping: 14, stiffness: 120}});
  const title = fadeIn(f, 14, 16);
  const drift = interpolate(f, [0, INTRO_DUR], [0, 120], clampRange);

  return (
    <SceneFade dur={INTRO_DUR} bg={BRAND.plum}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at 75% 20%, #5b1748 0%, ${BRAND.plum} 60%)`,
          alignItems: 'center',
          justifyContent: 'center',
          color: '#ffffff',
          fontFamily: FONT,
        }}
      >
        <div
          style={{
            position: 'absolute',
            width: 520,
            height: 520,
            borderRadius: '50%',
            background: BRAND.magenta,
            filter: 'blur(140px)',
            opacity: 0.3,
            left: 680 + drift,
            top: -160,
          }}
        />
        <Img
          src={staticFile('anemo.svg')}
          style={{width: 132, height: 132, transform: `scale(${logo})`, borderRadius: 30}}
        />
        <div
          style={{
            fontSize: 104,
            fontWeight: 700,
            letterSpacing: -3,
            marginTop: 20,
            opacity: title,
            transform: `translateY(${(1 - title) * 24}px)`,
          }}
        >
          Anemo
        </div>
        <div style={{fontSize: 30, marginTop: 8, color: '#eadcf2', opacity: fadeIn(f, 40, 16)}}>
          Editor Markdown desktop untuk Windows
        </div>
        <div style={{fontSize: 30, marginTop: 8, color: BRAND.pink, opacity: fadeIn(f, 70, 16)}}>
          Preview-nya bisa langsung diketik.
        </div>
      </AbsoluteFill>
    </SceneFade>
  );
};
