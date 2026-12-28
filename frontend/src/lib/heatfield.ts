import type { Corridor, Route } from "./api";
import { LEVELS } from "./risk";

/**
 * Turns risk values on a coarse grid into a smooth image that follows the routes.
 *
 * The expensive part, which grid points affect which pixels, is worked out once per trip. Moving the
 * slider then only needs a weighted sum per pixel, so it stays smooth without any network calls.
 */
const LONG_SIDE = 260; // pixels; the map smooths the image when it scales it up
const NEIGHBOURS = 6;
const MILES_PER_DEGREE = 69;

const mercator = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
const latitude = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90;

/** Color for each 1/50 of a level, from 0 to 5. */
const PALETTE = (() => {
  const rgb = LEVELS.map(({ color }) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)));
  const opacity = [0.22, 0.5, 0.62, 0.72, 0.8];
  const table = new Uint8ClampedArray(251 * 4);
  for (let i = 0; i <= 250; i++) {
    // Each level shows its own color at its middle and blends toward its neighbours.
    const position = Math.min(4, Math.max(0, i / 50 - 0.5));
    const from = Math.min(3, Math.floor(position));
    const t = position - from;
    for (let c = 0; c < 3; c++) table[i * 4 + c] = rgb[from][c] + (rgb[from + 1][c] - rgb[from][c]) * t;
    table[i * 4 + 3] = 255 * (opacity[from] + (opacity[from + 1] - opacity[from]) * t);
  }
  return table;
})();

export class HeatField {
  readonly canvas = document.createElement("canvas");
  /** Top left, top right, bottom right, bottom left, as [lon, lat]. */
  readonly corners: [[number, number], [number, number], [number, number], [number, number]];
  private image: ImageData;
  private pixels: Uint32Array; // image index of each pixel inside the corridor
  private fade: Float32Array; // 1 near a route, falling to 0 at the corridor's edge
  private sources: Uint16Array;
  private weights: Float32Array;

  constructor(corridor: Corridor, routes: Route[]) {
    const { points, spacing_miles, width_miles } = corridor;
    const track = routes.flatMap((route) => route.track);
    const lats = track.map((p) => p[1]);
    const lons = track.map((p) => p[0]);
    const range = (values: number[]) => values.reduce(([low, high], v) => [Math.min(low, v), Math.max(high, v)], [Infinity, -Infinity]);
    const margin = width_miles / MILES_PER_DEGREE;
    const [south, north] = [range(lats)[0] - margin, range(lats)[1] + margin];
    const wide = margin / Math.cos((((south + north) / 2) * Math.PI) / 180);
    const [west, east] = [range(lons)[0] - wide, range(lons)[1] + wide];
    const [bottom, top] = [mercator(south), mercator(north)];
    const aspect = ((east - west) * Math.PI) / 180 / (top - bottom);
    const width = Math.max(16, Math.round(aspect >= 1 ? LONG_SIDE : LONG_SIDE * aspect));
    const height = Math.max(16, Math.round(aspect >= 1 ? LONG_SIDE / aspect : LONG_SIDE));
    this.canvas.width = width;
    this.canvas.height = height;
    this.corners = [
      [west, north],
      [east, north],
      [east, south],
      [west, south],
    ];
    this.image = new ImageData(width, height);

    // Work in miles on a flat plane, which is accurate enough for choosing neighbours.
    const xMiles = MILES_PER_DEGREE * Math.cos((((south + north) / 2) * Math.PI) / 180);
    const grid = points.map(([lat, lon]) => [lon * xMiles, lat * MILES_PER_DEGREE]);
    const road = routes.flatMap((route) => {
      const every = Math.max(4, route.distance_miles / 250);
      let last = -Infinity;
      return route.track.flatMap(([lon, lat, mile], i) => {
        // Long straight stretches keep few points, so fill the gaps.
        const before = route.track[i - 1];
        const filled: number[][] = [];
        while (before && mile - last > every * 1.5) {
          last += every;
          const t = (last - before[2]) / (mile - before[2]);
          if (t > 0 && t < 1) filled.push([(before[0] + (lon - before[0]) * t) * xMiles, (before[1] + (lat - before[1]) * t) * MILES_PER_DEGREE]);
        }
        if (mile - last >= every || i === route.track.length - 1) {
          last = mile;
          filled.push([lon * xMiles, lat * MILES_PER_DEGREE]);
        }
        return filled;
      });
    });

    const pixels: number[] = [];
    const fade: number[] = [];
    const sources: number[] = [];
    const weights: number[] = [];
    const spread = 2 * (0.55 * spacing_miles) ** 2;
    for (let row = 0; row < height; row++) {
      const y = latitude(top - ((row + 0.5) / height) * (top - bottom)) * MILES_PER_DEGREE;
      for (let column = 0; column < width; column++) {
        const x = (west + ((column + 0.5) / width) * (east - west)) * xMiles;
        let nearest = Infinity;
        for (const [rx, ry] of road) nearest = Math.min(nearest, (rx - x) ** 2 + (ry - y) ** 2);
        const edge = Math.min(1, Math.max(0, (1 - Math.sqrt(nearest) / width_miles) / 0.45));
        if (edge === 0) continue;

        const best: [number, number][] = []; // [distance squared, grid point], nearest first
        grid.forEach(([gx, gy], i) => {
          const away = (gx - x) ** 2 + (gy - y) ** 2;
          if (best.length === NEIGHBOURS && away >= best[NEIGHBOURS - 1][0]) return;
          let at = best.length;
          while (at > 0 && best[at - 1][0] > away) at--;
          best.splice(at, 0, [away, i]);
          if (best.length > NEIGHBOURS) best.pop();
        });
        const raw = best.map(([away]) => Math.exp(-(away - best[0][0]) / spread));
        const total = raw.reduce((sum, value) => sum + value, 0);
        for (let n = 0; n < NEIGHBOURS; n++) {
          sources.push(best[n]?.[1] ?? 0);
          weights.push(n < raw.length ? raw[n] / total : 0);
        }
        pixels.push(row * width + column);
        fade.push(edge * edge * (3 - 2 * edge));
      }
    }
    this.pixels = Uint32Array.from(pixels);
    this.fade = Float32Array.from(fade);
    this.sources = Uint16Array.from(sources);
    this.weights = Float32Array.from(weights);
  }

  /** Draws the forecast `hour` hours after departure, blending between the two nearest full hours. */
  paint(values: number[][], hour: number): void {
    const from = Math.min(values.length - 2, Math.floor(hour));
    const t = hour - from;
    const now = values[from].map((value, i) => value + (values[from + 1][i] - value) * t);
    const { data } = this.image;
    for (let p = 0; p < this.pixels.length; p++) {
      let value = 0;
      for (let n = p * NEIGHBOURS; n < (p + 1) * NEIGHBOURS; n++) value += now[this.sources[n]] * this.weights[n];
      const color = Math.min(250, Math.round(value * 50)) * 4;
      const at = this.pixels[p] * 4;
      data[at] = PALETTE[color];
      data[at + 1] = PALETTE[color + 1];
      data[at + 2] = PALETTE[color + 2];
      data[at + 3] = PALETTE[color + 3] * this.fade[p];
    }
    this.canvas.getContext("2d")!.putImageData(this.image, 0, 0);
  }
}
