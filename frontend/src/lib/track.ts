import type { Checkpoint, Route, TrackPoint } from "./api";

/** The point on a track where `value` is reached. `axis` 2 is miles and 3 is minutes. */
export function pointAt(track: TrackPoint[], axis: 2 | 3, value: number): [number, number] {
  let low = 0;
  let high = track.length - 1;
  while (high - low > 1) {
    const middle = (low + high) >> 1;
    if (track[middle][axis] <= value) low = middle;
    else high = middle;
  }
  const [a, b] = [track[low], track[high]];
  const span = b[axis] - a[axis];
  const t = span ? Math.min(1, Math.max(0, (value - a[axis]) / span)) : 0;
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
}

export interface Stretch {
  level: number;
  line: [number, number][];
}

/** Cuts a route into stretches of one risk level. Levels change halfway between checkpoints, as in the scoring. */
export function stretches(route: Pick<Route, "track" | "checkpoints">): Stretch[] {
  const { track, checkpoints } = route;
  const found: Stretch[] = [];
  let next = 0;
  checkpoints.forEach((stop: Checkpoint, i) => {
    const last = i === checkpoints.length - 1;
    const end = last ? Infinity : (stop.mile + checkpoints[i + 1].mile) / 2;
    if (!last && checkpoints[i + 1].level === stop.level) return;
    const line: [number, number][] = found.length ? [found[found.length - 1].line.at(-1)!] : [];
    while (next < track.length && track[next][2] <= end) line.push([track[next][0], track[next++][1]]);
    if (!last) line.push(pointAt(track, 2, end));
    if (line.length > 1) found.push({ level: stop.level, line });
  });
  return found;
}
