import { useEffect, useState } from "react";
import type { Plan } from "../lib/api";
import { LEVELS, routeLetter, wallClock } from "../lib/risk";

const HOURS_PER_SECOND = 4;

interface Props {
  plan: Plan;
  selected: number;
  hour: number;
  status: "loading" | "ready" | "failed";
  onHour: (hour: number) => void;
  onRetry: () => void;
}

export function ForecastSlider({ plan, selected, hour, status, onHour, onRetry }: Props) {
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    let last = performance.now();
    let now = hour >= 48 ? 0 : hour;
    const step = (time: number) => {
      now = Math.min(48, now + ((time - last) / 1000) * HOURS_PER_SECOND);
      last = time;
      onHour(now);
      if (now >= 48) setPlaying(false);
      else frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
    // The loop keeps its own time, so it must not restart when `hour` changes.
  }, [playing, onHour]);

  const arrival = plan.routes[selected].duration_minutes / 60;
  return (
    <div className="forecast">
      <div className="forecast-row">
        <button type="button" onClick={() => setPlaying(!playing)} disabled={status !== "ready"} aria-label={playing ? "Pause the forecast" : "Play the forecast"}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path fill="currentColor" d={playing ? "M6 5h4v14H6zM14 5h4v14h-4z" : "M8 5v14l11-7z"} />
          </svg>
        </button>
        <div className="forecast-time">
          <strong>{wallClock(plan.departure, hour)}</strong>
          <span>{hour < 0.05 ? "At departure" : `${hour.toFixed(hour % 1 < 0.05 ? 0 : 1)} h after departure`}, origin time</span>
        </div>
        <div className="legend">
          {LEVELS.map((level) => (
            <span key={level.name}>
              <i style={{ background: level.color }} />
              {level.name}
            </span>
          ))}
        </div>
      </div>
      <div className="track">
        <input
          type="range"
          min={0}
          max={48}
          step={0.25}
          value={hour}
          disabled={status !== "ready"}
          aria-label="Hours after departure"
          aria-valuetext={wallClock(plan.departure, hour)}
          onChange={(event) => {
            setPlaying(false);
            onHour(Number(event.target.value));
          }}
        />
        <div className="ticks" aria-hidden="true">
          {[0, 12, 24, 36, 48].map((tick) => (
            <span key={tick} style={{ left: `${(tick / 48) * 100}%` }}>
              {tick} h
            </span>
          ))}
          {arrival <= 48 && <i title={`Route ${routeLetter(selected)} arrives`} style={{ left: `${(arrival / 48) * 100}%` }} />}
        </div>
      </div>
      {status === "loading" && <p>Loading the 48 hour forecast</p>}
      {status === "failed" && (
        <p>
          The heatmap forecast did not load. The route results are complete.{" "}
          <button type="button" className="link" onClick={onRetry}>
            Load it again
          </button>
        </p>
      )}
    </div>
  );
}
