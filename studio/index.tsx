// One scene of a video: John, words and art, as paper cutouts on loud colour. Times are in frames.
import React from 'react';
import { AbsoluteFill, Composition, Img, OffthreadVideo, interpolate, registerRoot, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { loadFont } from '@remotion/google-fonts/Anton';
const { fontFamily } = loadFont('normal', { weights: ['400'], subsets: ['latin'] });
const INK = '#17130f', PAPER = '#f6efe0';
const BG: any = { yellow: ['#f6b728', '#eeab14'], pink: ['#f4a6b7', '#ef8da3'], teal: ['#12998c', '#0f8579'], red: ['#e4432f', '#cf3825'], blue: ['#2f5fd0', '#2852b8'] };
const STRIPS: any = { red: [PAPER, '#f6b728', INK], yellow: [PAPER, '#e4432f', INK] };
const strips = (color: string) => STRIPS[color] || [PAPER, '#e4432f', '#f6b728'];
const onto = (bg: string) => (bg === INK || bg === '#e4432f' ? PAPER : INK);
type Timed = { at: number };
type Props = { frames: number; tall: boolean; n: number; look: 'paper' | 'plain' | 'words'; cut?: boolean; color: string; media: string; thumb?: string;
  words: (Timed & { text: string })[]; art: (Timed & { src: string })[]; captions: { text: string; from: number; to: number }[] };
const q = (f: number) => Math.floor(f / 2.5) * 2.5; // twelve a second, like something cut out by hand
const rnd = (i: number) => { const x = Math.sin(i * 127.1) * 43758.5; return x - Math.floor(x); };
const torn = (seed: number, n = 26) => { const p: string[] = []; for (let i = 0; i <= n; i++) p.push(`${(i / n) * 100}% ${rnd(seed + i) * 2.4}%`); for (let i = 0; i <= n; i++) p.push(`${100 - (i / n) * 100}% ${100 - rnd(seed + 50 + i) * 2.4}%`); return `polygon(${p.join(',')})`; };
const SHADOW = 'drop-shadow(10px 14px 0 rgba(0,0,0,.28))';
const STICKER = [[7, 0], [-7, 0], [0, 7], [0, -7]].map(([x, y]) => `drop-shadow(${x}px ${y}px 0 ${PAPER})`).join(' ');

const In = ({ at, rot = 0, from = [0, 900], style, children }: any) => {
  const f = useCurrentFrame();
  if (f < at) return null;
  const k = spring({ frame: q(f - at), fps: 30, config: { damping: 13, stiffness: 160 } }), j = Math.floor(f / 5);
  return <div style={{ position: 'absolute', filter: SHADOW, transform: `translate(${(1 - k) * from[0]}px,${(1 - k) * from[1]}px) rotate(${rot + (1 - k) * 25 + (rnd(j + at) - 0.5) * 1.1}deg)`, ...style }}>{children}</div>;
};
const Strip = ({ text, size, i, seed, color }: any) => <div style={{ clipPath: torn(seed + i * 7), background: strips(color)[i % 3], color: onto(strips(color)[i % 3]), fontFamily, fontSize: size, lineHeight: 1, padding: `${size * 0.18}px ${size * 0.28}px ${size * 0.22}px`, whiteSpace: 'nowrap' }}>{text}</div>;
// Anton is about 0.45 as wide as it is tall, plus the paper either side.
const fit = (text: string, room: number, most: number) => Math.min(most, room / (text.length * 0.46 + 0.6));

const Stack = ({ words, room, most, style, seed, color, show }: { words: Props['words']; room: number; most: number; style: any; seed: number; color: string; show: number }) => {
  const f = useCurrentFrame(), shown = words.map((w, i) => ({ ...w, i })).filter((w) => f >= w.at).slice(-show);
  return <div style={{ position: 'absolute', display: 'flex', flexDirection: 'column', gap: 10, ...style }}>{shown.map((w) =>
    <In key={w.i} at={w.at} rot={w.i % 2 ? 2 : -3} from={[-500, 0]} style={{ position: 'relative' }}><Strip text={w.text} size={fit(w.text, room, most)} i={w.i} seed={seed} color={color} /></In>)}</div>;
};
const Art = ({ art, box, style }: any) => {
  const f = useCurrentFrame(), a = art.filter((x: any) => f >= x.at).slice(-1)[0];
  return a ? <In at={a.at} rot={a.at % 2 ? 5 : -5} style={style}><Img src={staticFile(a.src)} style={{ width: box[0], height: box[1], objectFit: 'contain', filter: STICKER }} /></In> : null;
};
const Caps = ({ captions, bottom }: any) => {
  const f = useCurrentFrame() / 30, c = captions.find((x: any) => f >= x.from && f < x.to);
  return c ? <div style={{ position: 'absolute', bottom, left: 70, right: 70, textAlign: 'center', fontFamily: 'Helvetica Neue, Arial, sans-serif', fontWeight: 800, fontSize: 62, lineHeight: 1.15, color: '#fff', WebkitTextStroke: '12px #17130f', paintOrder: 'stroke fill' } as any}>{c.text}</div> : null;
};

const Scene = (p: Props) => {
  const f = useCurrentFrame(), { width: W, height: H } = useVideoConfig(), j = Math.floor(f / 5), seed = p.n * 31 + 9;
  const left = p.n % 2 === 1, [a, b] = BG[p.color], push = interpolate(f, [0, Math.max(p.frames, 30)], [1, 1.06]);
  const words = p.thumb ? [] : p.words, art = p.art;
  const grain = <AbsoluteFill style={{ opacity: 0.12, mixBlendMode: 'multiply', backgroundImage: `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='400' height='400'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.7' numOctaves='3' seed='${j % 6}'/%3E%3CfeColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 .9 0 0 0 0'/%3E%3C/filter%3E%3Crect width='400' height='400' filter='url(%23n)'/%3E%3C/svg%3E")` }} />;
  if (p.look === 'plain' && !p.cut) return <AbsoluteFill style={{ background: INK, overflow: 'hidden' }}>
    <OffthreadVideo src={staticFile(`${p.media}.mp4`)} muted style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${push})` }} />
    <Art art={art} box={p.tall ? [380, 380] : [420, 420]} style={{ right: 70, top: p.tall ? 260 : 70 }} />
    <Stack words={words} room={W * (p.tall ? 0.8 : 0.45)} most={p.tall ? 120 : 110} seed={seed} color={p.color} show={p.tall ? 1 : 2} style={p.tall ? { left: 60, top: 150 } : { left: 70, bottom: 70 }} />
    <Caps captions={p.captions} bottom={430} />
  </AbsoluteFill>;
  const rays = <AbsoluteFill style={{ background: `repeating-conic-gradient(from ${q(f) * 0.5}deg at 50% 55%, ${a} 0 9deg, ${b} 9deg 18deg)`, scale: '1.2' }} />;
  const wordsOnly = p.look === 'words', side = left ? 'right' : 'left', some = art.length > 0;
  const floor = (h: number) => <div style={{ position: 'absolute', left: -40, right: -40, bottom: -60, height: h + 60, background: INK, clipPath: torn(9, 60) }} />;
  // In a Short, John stands behind a strip of black paper that the captions sit on.
  const col: any = p.tall ? { left: 0, right: 0, top: wordsOnly && !some ? 560 : 140, alignItems: 'center' }
    : wordsOnly ? { left: 0, right: 0, ...(some ? { bottom: 60 } : { top: 0, bottom: 0, justifyContent: 'center' }), alignItems: 'center' }
      : { [side]: 70, ...(some ? { top: 600 } : { top: 0, bottom: 0, justifyContent: 'center' }), alignItems: left ? 'flex-end' : 'flex-start' };
  return <AbsoluteFill style={{ background: a, overflow: 'hidden' }}>
    {rays}{!p.tall && !p.thumb && p.n % 3 === 0 ? floor(H * 0.22) : null}
    <AbsoluteFill style={{ transform: `scale(${push})`, transformOrigin: '50% 100%' }}>
      {!wordsOnly && <div style={{ position: 'absolute', bottom: p.tall ? 410 : -10, height: p.tall ? 880 : 980, display: 'flex', justifyContent: 'center', ...(p.tall ? { left: 0, right: 0 } : { [left ? 'left' : 'right']: -60, width: 1060 }), transform: `rotate(${(rnd(j) - 0.5) * 1.2}deg)`, filter: SHADOW }}>
        <OffthreadVideo src={staticFile(`${p.media}.webm`)} startFrom={p.thumb ? Math.floor(p.frames * 0.4) : 0} transparent muted style={{ height: '100%', width: 'auto', maxWidth: 'none', flexShrink: 0 }} /></div>}
      {!p.thumb && <Art art={art} box={p.tall ? (wordsOnly ? [760, 620] : [330, 330]) : wordsOnly ? [1100, 660] : [720, 500]} style={p.tall ? (wordsOnly ? { left: 160, top: 620 } : { [side]: 30, top: 540 }) : wordsOnly ? { left: 410, top: 60 } : { [side]: 120, top: 60 }} />}
      <Stack words={words} room={p.tall ? 960 : wordsOnly ? 1600 : 820} most={p.tall ? 130 : wordsOnly ? (some ? 170 : 220) : 135} seed={seed} color={p.color} show={p.tall ? 2 : wordsOnly ? (some ? 1 : 3) : some ? 2 : 3} style={col} />
    </AbsoluteFill>
    {p.tall && !wordsOnly ? floor(460) : null}
    {p.thumb && <div style={{ position: 'absolute', top: 0, bottom: 0, [side]: 60, width: 1000, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 20, transform: 'rotate(-3deg)' }}>{lines(p.thumb).map((t, i, l) => <div key={i} style={{ filter: SHADOW, alignSelf: 'flex-start' }}><Strip text={t} i={i} seed={seed} color={p.color} size={Math.min(fit(t, 960, 300), 900 / (l.length * 1.5))} /></div>)}</div>}
    {grain}
    <Caps captions={p.captions} bottom={wordsOnly ? 420 : 260} />
  </AbsoluteFill>;
};
// A thumbnail's words on up to three lines of about the same length.
const lines = (t: string) => {
  const said = t.toUpperCase().split(/(?<=[.?!])\s+/), w = t.toUpperCase().split(' ');
  if (said.length === 2 || said.length === 3) return said;
  for (let most = Math.max(9, Math.ceil(t.length / 3)); ; most++) {
    const out: string[] = [];
    for (const x of w) { const l = out[out.length - 1]; if (l && `${l} ${x}`.length <= most) out[out.length - 1] = `${l} ${x}`; else out.push(x); }
    if (out.length <= 3) return out;
  }
};

const blank: Props = { frames: 60, tall: false, n: 0, look: 'words', color: 'yellow', media: '', words: [{ text: 'HELLO', at: 5 }], art: [], captions: [] };
registerRoot(() => <Composition id="Scene" component={Scene as any} defaultProps={blank as any} fps={30} durationInFrames={60} width={1920} height={1080}
  calculateMetadata={({ props }: any) => ({ durationInFrames: props.thumb ? 1 : props.frames, width: props.tall ? 1080 : 1920, height: props.tall ? 1920 : 1080 })} />);
