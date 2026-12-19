import { useState, useEffect } from "react";
import { api } from "./client";
type Data = {
  themes: {
    theme: string;
    n: number;
    proficiency: number;
    confidence: number;
    opportunities: number;
    missed: number;
    by_source: Record<string, number>;
    days: number;
    trend: number | null;
  }[];
  plan: { count: number; mode: string; objective: string; focus?: string }[];
};
const pct = (x: number) => Math.round(x * 100) + "%";
export function Tactical({
  root,
  start,
}: {
  root: string;
  start: (mode: string, objective: string, theme?: string) => void;
}) {
  const [data, set] = useState<Data>(),
    [objective, choose] = useState("balanced"),
    [source, filter] = useState(""),
    [error, fail] = useState("");
  useEffect(() => {
    let active = true;
    api<Data>(root + "/tactics?otb=" + (objective === "otb"))
      .then((d) => {
        if (active) set(d);
      })
      .catch((e) => fail(String(e)));
    return () => {
      active = false;
    };
  }, [root, objective]);
  return (
    <>
      <article>
        <h2>Daily practice plan</h2>
        <p>
          Suggested lengths · stop each block when ready. Reviews require due
          puzzles.
        </p>
        {error}
        <div className="controls">
          {data?.plan.map((p, i) => (
            <button key={i} onClick={() => start(p.mode, p.objective)}>
              {p.count} × {p.mode} {p.focus && " · priority " + p.focus}
            </button>
          ))}
        </div>
        <div className="controls">
          <select
            aria-label="Training objective"
            onChange={(e) => choose(e.target.value)}
            value={objective}
          >
            {[
              "balanced",
              "otb",
              "defense",
              "endgame",
              "calculation",
              "mistakes",
            ].map((o) => (
              <option key={o}>{o}</option>
            ))}
          </select>
          <button
            className="green"
            onClick={() => start("adaptive", objective)}
          >
            Train objective
          </button>
        </div>
      </article>
      <article>
        <h2>Tactical evidence</h2>
        <p>
          Smoothed proficiency · confidence reflects weighted observations. Game
          counts include classified opportunities only.
        </p>
        {data && !data.themes.length && (
          <p>No evidence yet. Complete puzzles or analyze your games.</p>
        )}
        {!data && !error && <p role="status">Loading evidence…</p>}
        <select
          aria-label="Evidence source"
          value={source}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">All sources</option>
          {Array.from(
            new Set(data?.themes.flatMap((t) => Object.keys(t.by_source))),
          ).map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
        {data?.themes
          .filter((t) => !source || source in t.by_source)
          .map((t) => (
            <details key={t.theme}>
              <summary>
                {t.theme}{" "}
                <progress
                  max={1}
                  value={source ? t.by_source[source] : t.proficiency}
                />{" "}
                {pct(source ? t.by_source[source] : t.proficiency)} · {t.n}{" "}
                total {t.n === 1 ? "observation" : "observations"} ·{" "}
                {pct(t.confidence)} confidence
              </summary>
              <p>
                {t.n - t.opportunities} puzzles · {t.missed} missed of{" "}
                {t.opportunities} game opportunities · {Math.floor(t.days)} days
                ago · 30-day change{" "}
                {t.trend === null ? "unknown" : pct(t.trend)}
              </p>
              <button onClick={() => start("weakness", objective, t.theme)}>
                Practice this theme
              </button>
              {Object.entries(t.by_source).map(([k, v]) => (
                <p key={k}>
                  {k} · {pct(v)}
                </p>
              ))}
            </details>
          ))}
      </article>
    </>
  );
}
