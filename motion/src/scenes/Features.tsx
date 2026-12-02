import type {FC} from 'react';
import {useCurrentFrame} from 'remotion';
import {Caption, fadeIn, SceneFade} from '../helpers';
import {palette} from '../theme';

export const FEATURES_DUR = 180;

const ITEMS: [string, string, string][] = [
  ['✍️', 'Preview yang bisa diedit', 'Klik, ketik, Markdown ikut berubah'],
  ['🗂️', 'Multi tab', 'Buffer dan autosave sendiri tiap tab'],
  ['🪟', 'Tiga tampilan', 'Edit, Split, atau Preview'],
  ['🌗', 'Tema terang & gelap', 'Berlaku sampai file HTML hasil ekspor'],
  ['💾', 'Autosave + status', 'Ctrl+S untuk simpan paksa'],
  ['👀', 'Deteksi perubahan', 'Muat ulang atau pertahankan versimu'],
  ['🖼️', 'Gambar tanpa ribet', 'Paste atau drag-drop ke editor'],
  ['📄', 'Ekspor HTML', 'Satu file mandiri, tema ikut'],
  ['🔗', 'Satu instance', 'File kedua terbuka jadi tab baru'],
  ['📊', 'Statistik tulisan', 'Kata, karakter, dan waktu baca'],
  ['↩️', 'Undo / redo', 'Riwayat terpisah untuk tiap tab'],
];

export const Features: FC = () => {
  const f = useCurrentFrame();
  const p = palette(0);
  return (
    <SceneFade dur={FEATURES_DUR} bg={p.bg}>
      <Caption p={p} title="Satu aplikasi, banyak kebutuhan" sub="Yang sering dipakai sudah ada di satu jendela." />
      <div
        style={{
          position: 'absolute',
          left: 80,
          top: 190,
          width: 1120,
          display: 'grid',
          gridTemplateColumns: 'repeat(4, 1fr)',
          gap: 16,
        }}
      >
        {ITEMS.map(([icon, title, detail], i) => {
          const o = fadeIn(f, 20 + i * 5, 12);
          return (
            <div
              key={title}
              style={{
                background: p.bgAlt,
                border: `1px solid ${p.border}`,
                borderRadius: 12,
                padding: '14px 16px',
                opacity: o,
                transform: `translateY(${(1 - o) * 18}px)`,
              }}
            >
              <div style={{fontSize: 26}}>{icon}</div>
              <div style={{fontSize: 17, fontWeight: 700, color: p.secondary, marginTop: 6}}>{title}</div>
              <div style={{fontSize: 14, color: p.muted, marginTop: 4, lineHeight: 1.4}}>{detail}</div>
            </div>
          );
        })}
      </div>
    </SceneFade>
  );
};
