import type {FC} from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import {AppWindow} from '../AppWindow';
import {Md, Source} from '../Markdown';
import {Caption, clampRange, SceneFade, blink, typed} from '../helpers';
import {palette} from '../theme';

export const DEMO_SAVE_DUR = 150;

const BASE = '# Catatan\n\nIsi awal dokumen.';
const EXTRA = '\n\nRapat pagi ini diundur ke Kamis.';
const UNDO_AT = 110;

const Key: FC<{label: string; p: ReturnType<typeof palette>}> = ({label, p}) => (
  <span
    style={{
      display: 'inline-block',
      minWidth: 44,
      padding: '6px 12px',
      borderRadius: 8,
      border: `1px solid ${p.border}`,
      borderBottomWidth: 3,
      background: p.bg,
      color: p.fg,
      fontSize: 18,
      fontWeight: 600,
      textAlign: 'center',
    }}
  >
    {label}
  </span>
);

export const DemoSave: FC = () => {
  const f = useCurrentFrame();
  const p = palette(0);

  const extra = f >= UNDO_AT ? '' : typed(EXTRA, f, 20, 1.2);
  const text = BASE + extra;
  const saving = (f >= 20 && f < 85) || (f >= UNDO_AT && f < UNDO_AT + 18);

  // Badge tombol Ctrl+Z muncul sebentar saat undo.
  const keysO = interpolate(f, [UNDO_AT - 8, UNDO_AT - 2, UNDO_AT + 16, UNDO_AT + 22], [0, 1, 1, 0], clampRange);

  return (
    <SceneFade dur={DEMO_SAVE_DUR} bg={p.bg}>
      <Caption p={p} title="Autosave dan undo" sub="Simpan otomatis setelah jeda. Ctrl+Z kembali ke versi sebelumnya." />
      <div
        style={{
          position: 'absolute',
          right: 80,
          top: 64,
          display: 'flex',
          gap: 8,
          alignItems: 'center',
          opacity: keysO,
        }}
      >
        <Key label="Ctrl" p={p} />
        <span style={{color: p.muted, fontSize: 18}}>+</span>
        <Key label="Z" p={p} />
      </div>
      <AppWindow
        p={p}
        tabs={['catatan.md']}
        active={0}
        mode="split"
        srcFrac={0.5}
        source={<Source text={text} p={p} caret={blink(f)} />}
        preview={<Md text={text} p={p} />}
        status={
          saving ? (
            <span style={{color: p.accent}}>● Menyimpan…</span>
          ) : (
            <span style={{color: p.secondary}}>✓ Tersimpan</span>
          )
        }
      />
    </SceneFade>
  );
};
