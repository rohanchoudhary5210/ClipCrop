// Edits a reel's edit-plan segments from its transcript. Pure functions with no imports, so Node runs the tests directly.

export type Word = {text: string; start: number; end: number};
export type SourceClip = {index: number; path: string; name: string; duration: number; has_audio: boolean; words: Word[]};
export type Segment = {clip: string; in: number; out: number; zoom?: number};
export type Draft = {base: Segment[]; segments: Segment[]};

// Mirrors PAD_SECONDS (creatoros/reels/jobs.py) and GAP_BREAK_SECONDS (creatoros/reels/captions.py).
export const PAD = 0.08, GAP = 0.4, NUDGE = 0.1, MAX_SENTENCE_WORDS = 15;
const SENTENCE_END = /[.?!।]$/;

const r3 = (value: number) => Math.round(value * 1000) / 1000;
const mid = (word: Word) => (word.start + word.end) / 2;
const holds = (segment: Segment, clip: SourceClip, time: number) =>
  segment.clip === clip.path && segment.in <= time && time <= segment.out;

export function keptMask(clip: SourceClip, segments: Segment[]): boolean[] {
  return clip.words.map((word) => segments.some((segment) => holds(segment, clip, mid(word))));
}

export function sentences(clip: SourceClip): [number, number][] {
  const out: [number, number][] = [];
  let start = 0;
  clip.words.forEach((word, i) => {
    const next = clip.words[i + 1];
    if (!next || SENTENCE_END.test(word.text) || next.start - word.end >= GAP || i - start + 1 >= MAX_SENTENCE_WORDS) {
      out.push([start, i]);
      start = i + 1;
    }
  });
  return out;
}

export function cutWords(segments: Segment[], clip: SourceClip, from: number, to: number): Segment[] {
  const a = clip.words[from].start, b = clip.words[to].end;
  return segments.flatMap((segment) => {
    if (segment.clip !== clip.path || segment.out <= a || segment.in >= b) return [segment];
    const pieces: Segment[] = [];
    if (segment.in < a) pieces.push({...segment, out: r3(a)});
    if (segment.out > b) pieces.push({...segment, in: r3(b)});
    // A piece of speech with no word left in it is only silence: drop it.
    return pieces.filter((piece) => clip.words.some((word) => holds(piece, clip, mid(word))));
  });
}

function ranges(clip: SourceClip, from: number, to: number): [number, number][] {
  const out: [number, number][] = [];
  for (let i = from; i <= to; i++) {
    const word = clip.words[i];
    const start = r3(Math.max(0, word.start - PAD)), end = r3(Math.min(clip.duration, word.end + PAD));
    if (i > from && word.start - clip.words[i - 1].end < GAP) out[out.length - 1][1] = end;
    else out.push([start, end]);
  }
  return out;
}

export function keepWords(segments: Segment[], clip: SourceClip, from: number, to: number): Segment[] {
  let result = [...segments];
  for (const [start, end] of ranges(clip, from, to)) {
    const touching = result.filter((s) => s.clip === clip.path && s.in <= end && s.out >= start);
    if (touching.length) {
      const first = touching[0];
      const merged = {...first, in: Math.min(start, ...touching.map((s) => s.in)), out: Math.max(end, ...touching.map((s) => s.out))};
      const same = merged.in === first.in && merged.out === first.out && touching.length === 1;
      result = result.flatMap((s) => s === first ? [same ? first : merged] : touching.includes(s) ? [] : [s]);
      continue;
    }
    const piece: Segment = {clip: clip.path, in: start, out: end, zoom: 1};
    const sameClip = result.map((s, i) => [s, i] as const).filter(([s]) => s.clip === clip.path);
    const before = sameClip.filter(([s]) => s.in < start);
    const at = before.length ? before[before.length - 1][1] + 1 : sameClip.length ? sameClip[0][1] : result.length;
    result.splice(at, 0, piece);
  }
  return result;
}

export function nudge(segments: Segment[], index: number, edge: "in" | "out", delta: number, clips: SourceClip[]): Segment[] {
  const segment = segments[index];
  const duration = clips.find((c) => c.path === segment.clip)?.duration ?? Infinity;
  const value = edge === "in" ? Math.max(0, r3(segment.in + delta)) : Math.min(duration, r3(segment.out + delta));
  const next = {...segment, [edge]: value};
  if (next.in >= next.out) return segments;
  return segments.map((s, i) => i === index ? next : s);
}

export function removeSegment(segments: Segment[], index: number): Segment[] {
  return segments.filter((_, i) => i !== index);
}

export function totalSeconds(segments: Segment[]): number {
  return r3(segments.reduce((sum, s) => sum + s.out - s.in, 0));
}

const isSegment = (value: unknown): value is Segment => {
  const s = value as Segment;
  return typeof s === "object" && s !== null && typeof s.clip === "string" && typeof s.in === "number" && typeof s.out === "number";
};

export function draftFor(stored: unknown, current: Segment[]): Segment[] | null {
  const draft = stored as Draft;
  if (typeof draft !== "object" || draft === null || !Array.isArray(draft.base) || !Array.isArray(draft.segments)) return null;
  if (!draft.segments.length || !draft.segments.every(isSegment)) return null;
  return JSON.stringify(draft.base) === JSON.stringify(current) ? draft.segments : null;
}
