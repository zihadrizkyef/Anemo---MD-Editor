import type {FC} from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {AppWindow} from '../AppWindow';
import {Md, Source} from '../Markdown';
import {Caption, clampRange, SceneFade} from '../helpers';
import {palette} from '../theme';

export const DEMO_THEME_DUR = 120;

const DOC = '# Catatan Rilis 2.0\n\nTema terang dan gelap, dipilih sekali, diingat terus.\n\n- UI ikut berubah\n- Preview ikut berubah\n- Ekspor HTML ikut tema';

export const DemoTheme: FC = () => {
  const f = useCurrentFrame();
  // 0 = terang, 1 = gelap. Beralih di tengah demo.
  const t = interpolate(f, [30, 60], [0, 1], clampRange);
  const p = palette(t);

  return (
    <SceneFade dur={DEMO_THEME_DUR} bg={p.bg}>
      <Caption
        p={p}
        title="Tema terang & gelap"
        sub="Berlaku untuk UI, preview, sampai file HTML hasil ekspor."
      />
      <AppWindow
        p={p}
        tabs={['catatan.md']}
        active={0}
        mode="split"
        srcFrac={0.5}
        source={<Source text={DOC} p={p} />}
        preview={<Md text={DOC} p={p} />}
        status={<span>{t < 0.5 ? 'Tema terang' : 'Tema gelap'}</span>}
        toolbarRight={
          <span
            style={{
              padding: '4px 12px',
              borderRadius: 999,
              border: `1px solid ${p.border}`,
              color: p.fg,
              fontSize: 13,
            }}
          >
            {t < 0.5 ? '☾ Mode gelap' : '☀ Mode terang'}
          </span>
        }
      />
    </SceneFade>
  );
};
