import type { Plan } from "../lib/api";
import { LEVELS, duration, routeLetter } from "../lib/risk";

interface Props {
  plan: Plan;
  selected: number;
  onSelect: (id: number) => void;
}

export function RouteList({ plan, selected, onSelect }: Props) {
  return (
    <section aria-label="Routes">
      <div className={plan.recommended === null ? "verdict stop" : "verdict"} role="status">
        <strong>{plan.recommended === null ? "Do not depart" : `Take Route ${routeLetter(plan.recommended)}`}</strong>
        <p>{plan.reason}</p>
      </div>
      {plan.routes.length < 3 && (
        <p className="note">
          Only {plan.routes.length} clearly different {plan.routes.length === 1 ? "route exists" : "routes exist"} between these places.
        </p>
      )}
      {plan.routes.map((route) => (
        <button key={route.id} type="button" className="route" aria-pressed={route.id === selected} onClick={() => onSelect(route.id)}>
          <span className="route-head">
            <b>Route {routeLetter(route.id)}</b>
            {route.id === plan.recommended && <em>Recommended</em>}
            <span className="roads">{route.roads.join(", ")}</span>
          </span>
          <span className="route-facts">
            <span>{duration(route.duration_minutes)}</span>
            <span>{Math.round(route.distance_miles).toLocaleString("en-US")} mi</span>
            <span>Average risk {route.average_risk.toFixed(2)}</span>
          </span>
          <span className="bar" aria-hidden="true">
            {route.miles_by_level.map((miles, level) =>
              miles > 0 ? <i key={level} style={{ flexGrow: miles, background: LEVELS[level].color }} /> : null,
            )}
          </span>
          <span className="miles">
            {route.miles_by_level.map((miles, level) =>
              miles > 0 ? (
                <span key={level}>
                  <i style={{ background: LEVELS[level].color }} />
                  {LEVELS[level].name} {Math.max(1, Math.round(miles)).toLocaleString("en-US")} mi
                </span>
              ) : null,
            )}
          </span>
        </button>
      ))}
    </section>
  );
}
