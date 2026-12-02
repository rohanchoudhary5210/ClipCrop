import { test } from "node:test";
import assert from "node:assert/strict";
import {
  cutWords, draftFor, keepWords, keptMask, nudge, removeSegment, sentences, totalSeconds,
  type Segment, type SourceClip,
} from "../src/cut.ts";

const TIMES: [number, number][] = [[0.5, 0.8], [0.9, 1.2], [1.3, 1.6], [2.5, 2.8], [2.9, 3.2], [4.0, 4.3], [4.4, 4.7], [4.8, 5.1]];
const clip: SourceClip = {
  index: 0, path: "a.mp4", name: "a.mp4", duration: 10, has_audio: true,
  words: TIMES.map(([start, end], i) => ({text: i === 2 ? "kaam." : `w${i}`, start, end})),
};
const seg = (inn: number, out: number, zoom?: number): Segment =>
  zoom === undefined ? {clip: "a.mp4", in: inn, out} : {clip: "a.mp4", in: inn, out, zoom};

test("keptMask uses midpoints", () => {
  assert.deepEqual(keptMask(clip, [seg(0.42, 1.68)]), [true, true, true, false, false, false, false, false]);
});

test("sentences split on punctuation, gaps and a word cap", () => {
  assert.deepEqual(sentences(clip), [[0, 2], [3, 4], [5, 7]]);
  const long: SourceClip = {...clip, words: Array.from({length: 40}, (_, i) => ({text: `x${i}`, start: i * 0.1, end: i * 0.1 + 0.08}))};
  const ranges = sentences(long);
  assert.ok(ranges.every(([a, b]) => b - a + 1 <= 15));
  assert.deepEqual(ranges.flatMap(([a, b]) => Array.from({length: b - a + 1}, (_, k) => a + k)), Array.from({length: 40}, (_, i) => i));
});

test("cut in the middle splits a segment", () => {
  assert.deepEqual(cutWords([seg(0.42, 5.18, 1.2)], clip, 3, 4), [seg(0.42, 2.5, 1.2), seg(3.2, 5.18, 1.2)]);
});

test("cutting all words of a piece drops it", () => {
  assert.deepEqual(cutWords([seg(0.42, 1.68), seg(3.92, 5.18)], clip, 0, 2), [seg(3.92, 5.18)]);
});

test("keep pads, splits at gaps and merges", () => {
  assert.deepEqual(keepWords([seg(0.42, 1.68, 1.2)], clip, 2, 6),
    [seg(0.42, 1.68, 1.2), seg(2.42, 3.28, 1), seg(3.92, 4.78, 1)]);
});

test("keep inserts in clip-time order", () => {
  assert.deepEqual(keepWords([seg(3.92, 5.18)], clip, 0, 1), [seg(0.42, 1.28, 1), seg(3.92, 5.18)]);
});

test("nudge clamps", () => {
  assert.equal(nudge([seg(0.05, 1)], 0, "in", -0.1, [clip])[0].in, 0);
  assert.equal(nudge([seg(1, 9.95)], 0, "out", 0.1, [clip])[0].out, 10);
  const tight = [seg(1, 1.05)];
  assert.deepEqual(nudge(tight, 0, "in", 0.1, [clip]), tight);
});

test("keeping already-kept words changes nothing", () => {
  const segs = [seg(0.42, 1.68, 1.3), seg(3.92, 5.18)];
  const out = keepWords(segs, clip, 0, 2);
  assert.deepEqual(out, segs);
  assert.notEqual(out, segs);
});

test("removeSegment and totalSeconds", () => {
  const segs = [seg(0, 1), seg(2, 3.5)];
  assert.deepEqual(removeSegment(segs, 0), [seg(2, 3.5)]);
  assert.equal(totalSeconds(segs), 2.5);
});

test("draftFor rejects a stale base", () => {
  const base = [seg(0.42, 1.68)];
  const edited = [seg(0.42, 1.2)];
  assert.deepEqual(draftFor({base, segments: edited}, [seg(0.42, 1.68)]), edited);
  assert.equal(draftFor({base, segments: edited}, [seg(0.5, 1.68)]), null);
  for (const bad of [null, "x", {base: 1}, {base, segments: []}]) assert.equal(draftFor(bad, base), null);
});
