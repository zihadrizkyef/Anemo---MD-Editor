import type {FC} from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {AppWindow} from '../AppWindow';
import {Md, Source} from '../Markdown';
import {blink, Caption, clampRange, fadeIn, SceneFade, typed} from '../helpers';
import {palette} from '../theme';

export const DEMO_EDIT_DUR = 180;

const BASE = '## Rapat hari ini\n\n- Revisi anggaran\n- Kirim notulen ke tim';
const EXTRA = '\n\nTinggal klik di preview, lalu ketik. Markdown-nya ikut berubah.';
const SWITCH_AT = 100; // pindah dari ketik di sumber ke ketik di preview

export const DemoEdit: FC = () => {
  const f = useCurrentFrame();
  const p = palette(0);
  const onPreview = f >= SWITCH_AT;

  const text = typed(BASE, f, 8, 1.3) + typed(EXTRA, f, SWITCH_AT, 1.2);
  const words = text.split(/\s+/).filter(Boolean).length;

  // Pointer bergerak dari panel sumber ke preview, lalu klik.
  const px = interpolate(f, [80, SWITCH_AT], [260, 840], clampRange);
  const pointerO = fadeIn(f, 78, 8) * interpolate(f, [112, 124], [1, 0], clampRange);
  const clickScale = interpolate(f, [SWITCH_AT, SWITCH_AT + 18], [1, 3], clampRange);
  const clickO = interpolate(f, [SWITCH_AT, SWITCH_AT + 18], [0.6, 0], clampRange);

  return (
    <SceneFade dur={DEMO_EDIT_DUR} bg={p.bg}>
      <Caption
        p={p}
        title="Klik di preview, langsung ketik"
        sub="Hasil render bisa diedit. Yang kamu tulis ikut tersimpan sebagai Markdown."
      />
      <AppWindow
        p={p}
        tabs={['catatan.md']}
        active={0}
        mode="split"
        srcFrac={0.5}
        ring={fadeIn(f, SWITCH_AT - 4, 10)}
        source={<Source text={text} p={p} caret={!onPreview && blink(f)} />}
        preview={<Md text={text} p={p} caret={onPreview && blink(f)} />}
        status={<span>{`${words} kata · ${Math.max(1, Math.ceil(words / 200))} mnt baca`}</span>}
      />
      <div
        style={{
          position: 'absolute',
          left: 80 + px - 9,
          top: 180 + 250 - 9,
          width: 18,
          height: 18,
          borderRadius: '50%',
          background: 'rgba(214, 31, 105, 0.35)',
          border: `2px solid ${p.accent}`,
          opacity: pointerO,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: 80 + 840 - 9,
          top: 180 + 250 - 9,
          width: 18,
          height: 18,
          borderRadius: '50%',
          border: `2px solid ${p.accent}`,
          transform: `scale(${clickScale})`,
          opacity: clickO,
        }}
      />
    </SceneFade>
  );
};
