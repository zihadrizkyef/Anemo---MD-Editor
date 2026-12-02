import type {FC} from 'react';
import {Composition} from 'remotion';
import {Promo, PROMO_DURATION} from './Promo';

export const RemotionRoot: FC = () => (
  <Composition id="AnemoPromo" component={Promo} durationInFrames={PROMO_DURATION} fps={30} width={1280} height={720} />
);
