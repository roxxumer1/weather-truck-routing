import { useCallback, useEffect, useRef, useState } from "react";
import { CheckpointTable } from "./components/CheckpointTable";
import { ForecastSlider } from "./components/ForecastSlider";
import { MapView } from "./components/MapView";
import { RouteList } from "./components/RouteList";
import { TripForm } from "./components/TripForm";
import { type Plan, type PlanRequest, loadHeatmap, planTrip } from "./lib/api";

export function App() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [heat, setHeat] = useState<number[][] | null>(null);
  const [heatFailed, setHeatFailed] = useState(false);
  const [selected, setSelected] = useState(0);
  const [active, setActive] = useState<number | null>(null);
  const [hour, setHour] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef<AbortController>(null);

  const run = async (trip: PlanRequest) => {
    request.current?.abort();
    const current = new AbortController();
    request.current = current;
    setBusy(true);
    setError("");
    try {
      const found = await planTrip(trip, current.signal);
      setPlan(found);
      setSelected(found.recommended ?? 0);
      setActive(null);
      setHour(0);
    } catch (problem) {
      if (!current.signal.aborted) setError((problem as Error).message);
    } finally {
      if (request.current === current) setBusy(false);
    }
  };

  // Routes show first. The heatmap needs more weather data, so it follows on its own.
  const fetchHeat = useCallback((trip: Plan) => {
    const current = new AbortController();
    setHeat(null);
    setHeatFailed(false);
    loadHeatmap(trip, current.signal).then(setHeat, () => {
      if (!current.signal.aborted) setHeatFailed(true);
    });
    return () => current.abort();
  }, []);
  useEffect(() => (plan ? fetchHeat(plan) : undefined), [plan, fetchHeat]);

  const select = useCallback((id: number) => {
    setSelected(id);
    setActive(null);
  }, []);

  return (
    <main>
      <aside>
        <h1>Weather-aware truck routing</h1>
        <TripForm busy={busy} onPlan={run} onError={setError} />
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {plan && (
          <div className={busy ? "results stale" : "results"}>
            <RouteList plan={plan} selected={selected} onSelect={select} />
            <CheckpointTable route={plan.routes[selected]} active={active} onActive={setActive} />
            <p className="note">
              Times are driving time only, without rest breaks. Routes follow public road data and do not check bridge heights,
              weight limits or closures.
            </p>
          </div>
        )}
      </aside>
      <div className="stage">
        <MapView plan={plan} heat={heat} hour={hour} selected={selected} active={active} onSelect={select} onActive={setActive} />
        {plan && (
          <ForecastSlider
            plan={plan}
            selected={selected}
            hour={hour}
            status={heat ? "ready" : heatFailed ? "failed" : "loading"}
            onHour={setHour}
            onRetry={() => fetchHeat(plan)}
          />
        )}
      </div>
    </main>
  );
}
