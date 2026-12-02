import type {FC} from 'react';
import {FONT, MONO, Palette} from './theme';

export const Caret: FC<{color: string}> = ({color}) => (
  <span
    style={{
      display: 'inline-block',
      width: 2,
      height: '1.1em',
      background: color,
      verticalAlign: 'text-bottom',
      marginLeft: 2,
    }}
  />
);

// Render Markdown sederhana untuk preview: heading, daftar, kutipan, paragraf.
export const Md: FC<{text: string; p: Palette; caret?: boolean}> = ({text, p, caret}) => {
  const lines = text.split('\n');
  return (
    <div style={{fontFamily: FONT, fontSize: 18, lineHeight: 1.55, color: p.fg}}>
      {lines.map((ln, i) => {
        const cur = caret && i === lines.length - 1 ? <Caret color={p.accent} /> : null;
        if (/^#\s/.test(ln))
          return (
            <div key={i} style={{fontSize: 32, fontWeight: 700, color: p.secondary, margin: '4px 0 8px'}}>
              {ln.slice(2)}
              {cur}
            </div>
          );
        if (/^##\s/.test(ln))
          return (
            <div key={i} style={{fontSize: 24, fontWeight: 700, color: p.secondary, margin: '10px 0 6px'}}>
              {ln.slice(3)}
              {cur}
            </div>
          );
        if (/^>\s/.test(ln))
          return (
            <div key={i} style={{borderLeft: `3px solid ${p.accent}`, paddingLeft: 12, color: p.muted, margin: '6px 0'}}>
              {ln.slice(2)}
              {cur}
            </div>
          );
        if (/^- /.test(ln))
          return (
            <div key={i} style={{paddingLeft: 20, position: 'relative', margin: '2px 0'}}>
              <span style={{position: 'absolute', left: 4, color: p.accent}}>•</span>
              {ln.slice(2)}
              {cur}
            </div>
          );
        const num = ln.match(/^(\d+)\. (.*)$/);
        if (num)
          return (
            <div key={i} style={{paddingLeft: 24, position: 'relative', margin: '2px 0'}}>
              <span style={{position: 'absolute', left: 0, color: p.accent, fontWeight: 700}}>{num[1]}.</span>
              {num[2]}
              {cur}
            </div>
          );
        if (!ln.trim()) return <div key={i} style={{height: 12}}>{cur}</div>;
        return (
          <div key={i} style={{margin: '0 0 4px'}}>
            {ln}
            {cur}
          </div>
        );
      })}
    </div>
  );
};

// Panel sumber: teks Markdown mentah dengan font monospace.
export const Source: FC<{text: string; p: Palette; caret?: boolean}> = ({text, p, caret}) => (
  <pre
    style={{
      fontFamily: MONO,
      fontSize: 16,
      lineHeight: 1.7,
      color: p.fg,
      margin: 0,
      whiteSpace: 'pre-wrap',
    }}
  >
    {text}
    {caret ? <Caret color={p.accent} /> : null}
  </pre>
);
