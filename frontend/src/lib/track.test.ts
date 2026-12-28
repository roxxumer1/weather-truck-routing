import { expect, test } from "vitest";
import type { Checkpoint, TrackPoint } from "./api";
import { duration, wallClock } from "./risk";
import { pointAt, stretches } from "./track";

const track: TrackPoint[] = [
  [0, 0, 0, 0],
  [1, 0, 40, 60],
  [2, 0, 100, 120],
];
const stop = (mile: number, level: number) => ({ mile, level }) as Checkpoint;

test("finds a point by miles or by minutes", () => {
  expect(pointAt(track, 2, 70)).toEqual([1.5, 0]);
  expect(pointAt(track, 3, 30)).toEqual([0.5, 0]);
  expect(pointAt(track, 3, 999)).toEqual([2, 0]);
});

test("changes level halfway between checkpoints and leaves no gaps", () => {
  const found = stretches({ track, checkpoints: [stop(0, 0), stop(25, 0), stop(75, 3), stop(100, 3)] });
  expect(found.map((s) => s.level)).toEqual([0, 3]);
  expect(found[0].line.at(-1)).toEqual(found[1].line[0]);
  expect(found[0].line.at(-1)![0]).toBeCloseTo(1 + 10 / 60);
  expect(found[1].line.at(-1)).toEqual([2, 0]);
});

test("formats times without using the browser's zone", () => {
  expect(duration(599.6)).toBe("10 h 00 min");
  expect(wallClock("2026-12-29T08:00-06:00", 16.5)).toBe("Wed, Dec 30, 12:30 AM");
});
