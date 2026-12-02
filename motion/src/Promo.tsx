import type {FC} from 'react';
import {AbsoluteFill, Sequence} from 'remotion';
import {DemoEdit, DEMO_EDIT_DUR} from './scenes/DemoEdit';
import {DemoSave, DEMO_SAVE_DUR} from './scenes/DemoSave';
import {DemoTabs, DEMO_TABS_DUR} from './scenes/DemoTabs';
import {DemoTheme, DEMO_THEME_DUR} from './scenes/DemoTheme';
import {Features, FEATURES_DUR} from './scenes/Features';
import {Intro, INTRO_DUR} from './scenes/Intro';
import {Outro, OUTRO_DUR} from './scenes/Outro';

// Urutan adegan. Setiap adegan mulai tepat setelah adegan sebelumnya.
const SCENES: [FC, number][] = [
  [Intro, INTRO_DUR],
  [Features, FEATURES_DUR],
  [DemoEdit, DEMO_EDIT_DUR],
  [DemoTabs, DEMO_TABS_DUR],
  [DemoTheme, DEMO_THEME_DUR],
  [DemoSave, DEMO_SAVE_DUR],
  [Outro, OUTRO_DUR],
];

export const PROMO_DURATION = SCENES.reduce((sum, [, d]) => sum + d, 0);

export const Promo: FC = () => {
  let from = 0;
  return (
    <AbsoluteFill>
      {SCENES.map(([Scene, dur], i) => {
        const start = from;
        from += dur;
        return (
          <Sequence key={i} from={start} durationInFrames={dur}>
            <Scene />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
