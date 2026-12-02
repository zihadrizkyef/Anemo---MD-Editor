import type {FC, ReactNode} from 'react';
import {FONT, Palette} from './theme';

export type ViewMode = 'edit' | 'split' | 'preview';

const MODES: ViewMode[] = ['edit', 'split', 'preview'];
const LABEL: Record<ViewMode, string> = {edit: 'Edit', split: 'Split', preview: 'Preview'};

// Bingkai mock-up jendela Anemo: strip tab, toolbar, dua pane, status bar.
// Dibuat ulang dari style.css, bukan screenshot, supaya bisa dianimasikan.
export const AppWindow: FC<{
  p: Palette;
  tabs: string[];
  active: number;
  mode: ViewMode;
  srcFrac: number;
  source: ReactNode;
  preview: ReactNode;
  status: ReactNode;
  ring?: number;
  toolbarRight?: ReactNode;
}> = ({p, tabs, active, mode, srcFrac, source, preview, status, ring = 0, toolbarRight}) => {
  const pad = (frac: number) => (frac > 0.01 ? '20px 24px' : '0');
  return (
    <div
      style={{
        position: 'absolute',
        left: 80,
        top: 180,
        width: 1120,
        height: 480,
        borderRadius: 14,
        overflow: 'hidden',
        background: p.bg,
        border: `1px solid ${p.border}`,
        boxShadow: '0 30px 80px rgba(20, 5, 35, 0.3)',
        display: 'flex',
        flexDirection: 'column',
        color: p.fg,
        fontFamily: FONT,
      }}
    >
      <div
        style={{
          height: 40,
          display: 'flex',
          alignItems: 'flex-end',
          gap: 4,
          padding: '0 8px',
          background: p.tabbar,
          borderBottom: `1px solid ${p.border}`,
        }}
      >
        {tabs.map((t, i) => {
          const on = i === active;
          return (
            <div
              key={t}
              style={{
                height: 36,
                padding: '0 16px',
                display: 'flex',
                alignItems: 'center',
                fontSize: 14,
                fontWeight: on ? 600 : 400,
                color: on ? p.secondary : p.muted,
                background: on ? p.bg : 'transparent',
                borderRadius: '8px 8px 0 0',
                borderBottom: `2px solid ${on ? p.accent : 'transparent'}`,
              }}
            >
              {t}
            </div>
          );
        })}
      </div>

      <div
        style={{
          height: 44,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 16px',
          borderBottom: `1px solid ${p.border}`,
        }}
      >
        <div style={{display: 'flex', gap: 6, fontSize: 14, color: p.muted}}>
          <span style={{padding: '2px 10px', border: `1px solid ${p.border}`, borderRadius: 6}}>B</span>
          <span style={{padding: '2px 10px', border: `1px solid ${p.border}`, borderRadius: 6}}>I</span>
          <span style={{padding: '2px 10px', border: `1px solid ${p.border}`, borderRadius: 6}}>Link</span>
        </div>
        <div style={{display: 'flex', background: p.tabbar, borderRadius: 8, padding: 3, gap: 2}}>
          {MODES.map((m) => {
            const on = m === mode;
            return (
              <div
                key={m}
                style={{
                  padding: '4px 14px',
                  borderRadius: 6,
                  fontSize: 13,
                  fontWeight: 600,
                  background: on ? p.secondary : 'transparent',
                  color: on ? p.bg : p.muted,
                }}
              >
                {LABEL[m]}
              </div>
            );
          })}
        </div>
        <div style={{fontSize: 14, color: p.muted, minWidth: 120, textAlign: 'right'}}>{toolbarRight}</div>
      </div>

      <div style={{flex: 1, display: 'flex', minHeight: 0}}>
        <div
          style={{
            flex: `0 0 ${srcFrac * 100}%`,
            overflow: 'hidden',
            padding: pad(srcFrac),
            boxSizing: 'border-box',
            borderRight: srcFrac > 0.01 ? `1px solid ${p.border}` : 'none',
          }}
        >
          {source}
        </div>
        <div
          style={{
            flex: 1,
            overflow: 'hidden',
            padding: pad(1 - srcFrac),
            boxSizing: 'border-box',
            background: p.bgAlt,
            boxShadow: ring > 0 ? `inset 0 0 0 ${2 * ring}px ${p.accent}` : undefined,
          }}
        >
          {preview}
        </div>
      </div>

      <div
        style={{
          height: 28,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 14px',
          background: p.tabbar,
          borderTop: `1px solid ${p.border}`,
          fontSize: 12,
          color: p.muted,
        }}
      >
        <span>Markdown</span>
        {status}
      </div>
    </div>
  );
};
