import type { Checkpoint, Route } from "../lib/api";
import { LEVELS, routeLetter, wallClock } from "../lib/risk";

export function conditions(stop: Checkpoint): string {
  const parts = [`wind ${Math.round(stop.wind_mph)} mph`];
  if (stop.rain_in >= 0.01) parts.push(`rain ${stop.rain_in.toFixed(2)} in/hr`);
  if (stop.snow_in >= 0.01) parts.push(`snow ${stop.snow_in.toFixed(2)} in/hr`);
  if (stop.load_raised) parts.push("raised by load weight");
  return parts.join(", ");
}

interface Props {
  route: Route;
  active: number | null;
  onActive: (index: number | null) => void;
}

export function CheckpointTable({ route, active, onActive }: Props) {
  return (
    <section aria-labelledby="checkpoints">
      <h2 id="checkpoints">Checkpoints on Route {routeLetter(route.id)}</h2>
      <table>
        <thead>
          <tr>
            <th scope="col">Mile</th>
            <th scope="col">Arrival, local time</th>
            <th scope="col">Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((stop, i) => (
            <tr key={stop.mile} className={i === active ? "active" : ""} onMouseEnter={() => onActive(i)} onMouseLeave={() => onActive(null)}>
              <td>{Math.round(stop.mile)}</td>
              <td>
                {wallClock(stop.eta)} {stop.zone}
                <small>{conditions(stop)}</small>
              </td>
              <td>
                <span className="level">
                  <i style={{ background: LEVELS[stop.level].color }} />
                  {LEVELS[stop.level].name}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
