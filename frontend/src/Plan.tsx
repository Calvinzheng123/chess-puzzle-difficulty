import { useState, useEffect } from "react";
import { api, pct } from "./client";
type Config = {
  name: string;
  control: string;
  event: string;
  days: number[];
  minutes: number;
  objective: string;
};
type Day = { day: string; reason: string; task: string; done: number };
type Report = {
  retention: Record<string, { n: number; rate: number | null }>;
  later: { opportunities: number; misses: number; conversion: number | null };
  settings: Config | null;
  today: string;
  schedule: Day[];
  attempts: number;
  success: number | null;
  assessment: number;
  first: number | null;
  depth: number | null;
  seconds: number | null;
  themes: Record<string, number | null>;
};
export function Plan({
  player,
  start,
}: {
  player: string;
  start: (task: string) => void;
}) {
  const root = "/preparation/" + player;
  const [report, set] = useState<Report>(),
    [days, period] = useState("30"),
    [tick, refresh] = useState(0),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  useEffect(() => {
    let active = true;
    api<Report>(root + "?days=" + days)
      .then((x) => {
        if (active) set(x);
      })
      .catch((e) => {
        if (active) fail(String(e));
      });
    return () => {
      active = false;
    };
  }, [root, days, tick]);
  async function send(path: string, body: object) {
    wait(true);
    fail("");
    try {
      await api(root + path, body);
      refresh((x) => x + 1);
    } catch (e) {
      fail(String(e));
    } finally {
      wait(false);
    }
  }
  const s = report?.settings;
  const rate = (v: number | null) => (v === null ? "—" : pct(v));
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {!report ? (
        <p>Loading plan…</p>
      ) : (
        <>
          <article>
            <h2>{s?.name || "Tournament preparation"}</h2>
            {s && (
              <p>
                {s.event} · {s.control} · {s.minutes} min per training day ·{" "}
                {report.schedule.filter((d) => d.done).length}{" "}
                {report.schedule.filter((d) => d.done).length === 1
                  ? "session"
                  : "sessions"}{" "}
                marked complete
              </p>
            )}
            <details open={!s}>
              <summary>
                {s ? "Adjust schedule" : "Set your training days"}
              </summary>
              <form
                key={tick}
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  send("", {
                    ...Object.fromEntries(f),
                    days: f.getAll("days").map(Number),
                    minutes: Number(f.get("minutes")),
                  });
                }}
              >
                <div className="controls">
                  <input
                    aria-label="Tournament name"
                    placeholder="Tournament name"
                    required
                    maxLength={120}
                    defaultValue={s?.name}
                    name="name"
                  />
                  <input
                    type="date"
                    aria-label="Tournament date"
                    min={report.today}
                    name="event"
                    required
                    defaultValue={s?.event}
                  />
                  <input
                    aria-label="Time control"
                    placeholder="Time control"
                    required
                    name="control"
                    defaultValue={s?.control}
                  />
                  <label>
                    Minutes
                    <input
                      name="minutes"
                      type="number"
                      min={5}
                      max={240}
                      required
                      defaultValue={s?.minutes || 25}
                    />
                  </label>
                  <select
                    aria-label="Focus"
                    name="objective"
                    defaultValue={s?.objective || "otb"}
                  >
                    {[
                      "otb",
                      "defense",
                      "calculation",
                      "endgame",
                      "mistakes",
                    ].map((t) => (
                      <option key={t}>{t}</option>
                    ))}
                  </select>
                </div>
                <div className="controls">
                  {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(
                    (d, i) => (
                      <label key={d}>
                        <input
                          name="days"
                          type="checkbox"
                          value={i}
                          defaultChecked={(s?.days || [0, 2, 4, 6]).includes(i)}
                        />
                        {d}
                      </label>
                    ),
                  )}
                </div>
                <button className="green" disabled={busy}>
                  {s ? "Rebuild unfinished upcoming days" : "Create plan"}
                </button>
              </form>
            </details>
            <div className="bounded">
              {report.schedule
                .filter((d) => d.day >= report.today)
                .map((d) => (
                  <div className="line" key={d.day}>
                    <div>
                      <b>
                        {d.day === report.today ? "Today" : d.day} · {d.task}
                      </b>
                      <small>{d.reason}</small>
                    </div>
                    <div className="controls">
                      {!d.done && d.task !== "rest" && (
                        <>
                          <button onClick={() => start(d.task)}>Start</button>
                          <button
                            disabled={busy}
                            onClick={() =>
                              send("/" + d.day, { action: "rest" })
                            }
                          >
                            Rest
                          </button>
                        </>
                      )}
                      {!d.done && (
                        <form
                          className="controls"
                          onSubmit={(e) => {
                            e.preventDefault();
                            send("/" + d.day, {
                              action: "move",
                              to: new FormData(e.currentTarget).get("to"),
                            });
                          }}
                        >
                          <input
                            type="date"
                            name="to"
                            aria-label="Reschedule to"
                            required
                            min={report.today}
                          />
                          <button disabled={busy}>Move</button>
                        </form>
                      )}
                      {d.task !== "rest" && (
                        <button
                          disabled={busy}
                          onClick={() =>
                            send("/" + d.day, {
                              action: d.done ? "undo" : "done",
                            })
                          }
                        >
                          {d.done ? "Undo completion" : "Mark done"}
                        </button>
                      )}
                    </div>
                  </div>
                ))}
            </div>
          </article>
          <article>
            <div className="line">
              <h2>Weekly assessment</h2>
              <select
                aria-label="Report period"
                value={days}
                onChange={(e) => period(e.target.value)}
              >
                {["7", "30", "90", "all"].map((v) => (
                  <option key={v} value={v}>
                    {v === "all" ? "All history" : v + " days"}
                  </option>
                ))}
              </select>
            </div>
            <p>
              Three unseen positions each week. Starting reserves twelve puzzles
              for four sets. Each issued puzzle counts toward this week’s limit.
            </p>
            <button onClick={() => start("weekly")}>Open assessment</button>
            <p>
              Practice · {report.attempts} attempts · {rate(report.success)}{" "}
              solved
            </p>
            <p>
              Assessment · {report.assessment} completed · first move{" "}
              {rate(report.first)} · median matching plies {report.depth ?? "—"}{" "}
              · median time{" "}
              {report.seconds === null
                ? "—"
                : Math.round(report.seconds) + " s"}
            </p>
            <details>
              <summary>Repeat retention and later games</summary>
              {Object.entries(report.retention).map(([d, v]) => (
                <p key={d}>
                  Day {d} · {rate(v.rate)} solved on {v.n} repeated positions
                </p>
              ))}
              <p>
                Previously missed themes · {report.later.misses} misses in{" "}
                {report.later.opportunities} later classified opportunities ·{" "}
                {rate(report.later.conversion)} converted
              </p>
              <p>
                These observations use completed practice and dated games. They
                cannot establish a training effect.
              </p>
            </details>
            {Object.entries(report.themes).map(([t, v]) => (
              <small key={t}>
                {t} · {rate(v)}
              </small>
            ))}
          </article>
        </>
      )}
    </>
  );
}
