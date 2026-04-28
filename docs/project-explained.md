
## [0:00 — 0:20] Heads-up about Render (deployment note)

> Before we begin, I want to point out that since the backend is
> deployed on Render, it pauses after 15 minutes of inactivity. So when
> you're testing the project, the first request might take nearly a
> minute — this is because Render has to restart the backend — but
> after that, requests will proceed as usual.

---

## [0:20 — 1:00] What the project is

> This project is a Driver Daily Log generator for long-haul truck
> drivers. The driver gives me three things — where they currently are,
> where they need to pick up, and where they need to drop off — plus
> how many hours they've already worked in their cycle. From that, the
> app produces three outputs:
>
> First, a **real road route** drawn on a map, following actual
> highways. Second, the **operational stops** the trip needs: the
> one-hour pickup, the one-hour dropoff, fuel stops every 1,000 miles,
> the mandatory 30-minute break, the 10-hour daily reset, and the
> 34-hour restart whenever the cycle is exhausted. And third, the
> **Driver's Daily Log sheets** themselves — one for every 24 hours of
> the trip, with the duty grid filled in, totals always summing to 24
> hours, and remarks tied to every change of duty status.
>
> The hard part is **not** drawing the form. It's turning a real trip
> into a timeline that respects federal Hours-of-Service rules, then
> splitting it cleanly across day boundaries.

---

## [1:00 — 2:30] Sample scenarios — quick demo

> The form ships with five ready-to-submit presets in the *"Sample
> scenarios"* dropdown. Each one fills in every field automatically and
> demonstrates a different behavior. Let me walk through them quickly.
>
> **Scenario 1 — Short trip.** Chicago to Indianapolis to Louisville.
> Single day, no fuel stop because it's under 1,000 miles. The simplest
> output: one log, no rests.
>
> **Scenario 2 — Long trip.** Chicago to Atlanta to Miami. Long enough
> that the 11-hour driving cap kicks in. The planner inserts a fuel
> stop, takes a 10-hour reset, and continues the next day. Result: two
> or more daily logs, each summing to 24 hours, with the rest period
> clipped at midnight.
>
> **Scenario 3 — Cycle exhausted.** The driver has already used 70
> hours. By rule they cannot drive. Instead of refusing the trip, the
> planner **automatically inserts a 34-hour restart** at the start,
> resets the cycle, and plans normally. A warning explains it in the
> summary.
>
> **Scenario 4 — Adverse driving conditions.** Toggle is on. The
> driving cap rises from 11 to 13 hours, the window from 14 to 16. This
> preset also has a co-driver name, so you can see that field populated
> on the log.
>
> **Scenario 5 — Sleeper berth.** Toggle is on. The 10-hour reset draws
> on **row 2** of the grid, Sleeper Berth, instead of row 1, Off Duty.

---

## [2:30 — 3:50] HOS options explained

> The form has three HOS toggles. Each one changes both the planner and
> what gets drawn on the log.
>
> **Cycle type — 70/8 or 60/7.** This selects the rolling cycle limit.
> 70 hours over 8 days for carriers operating every day; 60 hours over
> 7 days for those that don't. When the cycle exhausts, the 34-hour
> restart kicks in automatically.
>
> **Adverse driving conditions.** When on, the trip's driving cap goes
> from 11 to 13 hours and the window from 14 to 16. The cycle limit is
> **not** raised — adverse conditions never give the driver more weekly
> hours.
>
> **Use sleeper berth.** When on, the 10-hour reset and the 34-hour
> restart are recorded as Sleeper Berth instead of Off Duty. The legal
> effect is identical — both fully reset the daily caps. The visual
> effect is what changes: those rest periods draw on row 2 of the grid
> instead of row 1, matching what a driver who actually sleeps in the
> cab would write.
>
> **Both on at once.** The two are independent. If both are checked,
> the trip uses the 13-hour driving cap and the 16-hour window from
> *Adverse driving*, and any rest or restart inserted by the planner
> renders as Sleeper Berth. The cycle limit is still enforced, and if
> the cycle exhausts mid-trip the auto-inserted 34-hour restart also
> draws as Sleeper Berth.

---

## [3:50 — 4:40] Testing — what's covered

> The system has **26 automated unit tests** that run in
> about two seconds. They focus on where mistakes would matter most:
> the rules of service and the trip-planning logic. The tests fall into
> three categories.
>
> **HOS-rule tests** pin down the federal rules in isolation: the
> driving cap, the window, the 30-minute break trigger, the daily
> reset, and the rolling cycle counter that survives the reset.
>
> **Trip-planner tests** verify the timeline walker. Happy paths:
> short trips, long trips, the right fuel stops and rests. Edge cases:
> cycle exhaustion at the start, the pickup absorbing the 30-minute
> break instead of duplicating it, every segment carrying a location,
> every daily log totaling exactly 24 hours, and every HOS toggle
> producing the right behavior alone and combined.
>
> **API integration tests** cover the HTTP layer end-to-end: the health
> endpoint, input validation, and a full plan request returning every
> required field with valid totals.
>
> **What's not in the suite** — the React rendering, the live calls to
> OSRM and Nominatim, and the map drawing. Tests use injected fake
> services so they're fast and deterministic. Visual changes are
> verified by hand in the browser. The map and the grid follow the
> planner's output deterministically, so as long as the planner is
> correct, what you see on screen is correct.

That wraps up the video. Thank you very much, and I hope we can work together.
