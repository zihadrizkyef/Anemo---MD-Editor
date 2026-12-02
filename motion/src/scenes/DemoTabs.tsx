import type {FC} from 'react';
import {interpolate, useCurrentFrame} from 'remotion';
import type {ViewMode} from '../AppWindow';
import {AppWindow} from '../AppWindow';
import {Md, Source} from '../Markdown';
import {Caption, clampRange, fadeIn, SceneFade} from '../helpers';
import {palette} from '../theme';

export const DEMO_TABS_DUR = 150;

const DOCS = [
  {
    name: 'catatan.md',
    text: '# Catatan Rilis 2.0\n\nTulis di kiri, lihat hasilnya di kanan.\n\n- Tab tanpa batas\n- Autosave otomatis\n- Tema terang dan gelap',
  },
  {name: 'roadmap.md', text: '# Roadmap Q4\n\n1. Pencarian di seluruh tab\n2. Sinkronisasi pengaturan\n3. Ekspor ke PDF'},
  {name: 'rilis.md', text: '## Yang baru\n\n> Tiap tab punya riwayat undo sendiri.\n\nGambar bisa di-paste langsung ke dokumen.'},
];

export const DemoTabs: FC = () => {
  const f = useCurrentFrame();
  const p = palette(0);

  const active = f < 45 ? 0 : f < 90 ? 1 : 2;
  const lastSwitch = f < 45 ? 0 : f < 90 ? 45 : 90;
  const mode: ViewMode = f < 95 ? 'split' : f < 120 ? 'edit' : f < 140 ? 'split' : 'preview';
  const srcFrac = interpolate(f, [0, 95, 107, 120, 132, 140, 152], [0.5, 0.5, 1, 1, 0.5, 0.5, 0], clampRange);
  const doc = DOCS[active];
  const fade = fadeIn(f, lastSwitch, 8);

  return (
    <SceneFade dur={DEMO_TABS_DUR} bg={p.bg}>
      <Caption
        p={p}
        title="Banyak tab, tiga tampilan"
        sub="Tiap tab punya buffer dan riwayat undo sendiri. Pilih Edit, Split, atau Preview."
      />
      <AppWindow
        p={p}
        tabs={DOCS.map((d) => d.name)}
        active={active}
        mode={mode}
        srcFrac={srcFrac}
        source={
          <div style={{opacity: fade}}>
            <Source text={doc.text} p={p} />
          </div>
        }
        preview={
          <div style={{opacity: fade}}>
            <Md text={doc.text} p={p} />
          </div>
        }
        status={<span style={{color: p.secondary}}>Tersimpan</span>}
      />
    </SceneFade>
  );
};
