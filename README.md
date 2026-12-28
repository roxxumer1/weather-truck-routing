# Weather-aware truck routing

A React and Django app that compares three truck routes and recommends the safest one for the weather, the load weight and the travel time.

Live app: https://weather-truck-routing-production-2f624e89.up.railway.app

Enter an origin, a destination, a departure time and a load weight. The app:

1. finds three clearly different routes,
2. places a checkpoint every 10, 25 or 50 miles and reads the forecast for the hour the truck arrives there,
3. applies the risk and load rules at each checkpoint,
4. recommends a route and says why,
5. draws a weather heatmap along the routes, with a 0 to 48 hour slider.

## Run it

You need Python 3.12 or newer and Node 22 or newer. No API keys are needed.

```bash
# Terminal 1
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export DJANGO_DEBUG=1                                # Windows: set DJANGO_DEBUG=1
python manage.py runserver

# Terminal 2
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

Run the tests with `python manage.py test` in `backend` and `npm test` in `frontend`. They need no network.

## Deploy it

The `Dockerfile` builds both halves into one container, so there is one URL and no cross-origin setup. On Railway, connect this repository and generate a domain. Elsewhere, set `DJANGO_ALLOWED_HOSTS`.

## How it works

| File | Job |
| --- | --- |
| `services/routing.py` | Three routes from OSRM |
| `services/weather.py` | Forecasts from Open-Meteo, batched and cached |
| `services/risk.py` | The risk table and load rules, as pure functions |
| `services/recommend.py` | Scoring and choosing a route |
| `services/planner.py` | Joins the steps above |
| `frontend/src/lib/heatfield.ts` | Draws the heatmap |

**Three routes.** OSRM often returns only one or two alternatives. The app then asks for routes through a point to each side of the trip, trims the short out-and-back drive to that point, and keeps routes that overlap by less than 75% and take at most 35% longer than the fastest. It relaxes both limits only if it cannot reach three.

**Weather at arrival.** OSRM gives the driving time for every piece of road, so each checkpoint has its own arrival time. Wind is interpolated between hours. Open-Meteo stores rain and snow as the total for the hour that has just ended, so the app reads the value stored at the end of the hour in which the truck passes.

**Recommendation.** Routes with a No Travel stretch are never recommended. The rest are compared by fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time. Each checkpoint speaks for the road halfway to its neighbours. Average risk runs from 0 (Low) to 4 (No Travel) and is weighted by distance.

**Heatmap.** The server sends the risk at about 180 points around the routes for all 49 hours in one response. The browser works out once which points affect which pixels, so moving the slider only repaints a small canvas and makes no requests.

## Choices where the brief left room

- **Shared endpoints.** Rain and snow ranges touch (0.10–0.25, 0.25–0.50). A value on the boundary takes the higher level. Exactly 1.00 in/hr of rain or 3.0 in/hr of snow stays Severe, because No Travel is written as "greater than".
- **Wind** means sustained wind. Gusts are shown but do not set the level.
- **Combined conditions.** The worst of wind, rain and snow sets the level.
- **Average risk** within 0.1 counts as equal, and then travel time decides. A detour over safe road lowers the average without avoiding any bad weather, so a tiny difference should not cost hours of driving.
- **Departure** is read in the origin's time zone. Arrival times are shown in each checkpoint's own zone.
- **The slider** starts at departure, not at the current time.

## Limits

- OSRM uses car road data. It does not check bridge heights, weight limits or truck bans.
- Travel time is driving time, without rest breaks.
- Departures are limited to 10 days ahead, so the forecast covers the trip and the 48 hour slider.
- Very long trips share forecasts between nearby checkpoints to stay within Open-Meteo's free limit.
- The public OSRM, Photon and OpenFreeMap servers are meant for light use. Set `OSRM_URL`, `OPEN_METEO_URL`, `PHOTON_URL` and `VITE_MAP_STYLE` to use other hosts.
