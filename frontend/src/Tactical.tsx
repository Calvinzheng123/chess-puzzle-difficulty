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
  start: (mode: string, objective: string) => void;
}) {
  const [data, set] = useState<Data>(),
    [objective, choose] = useState("balanced"),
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
        {data?.plan.map((p, i) => (
          <button key={i} onClick={() => start(p.mode, p.objective)}>
            {p.count} × {p.mode} {p.focus && " · priority " + p.focus}
          </button>
        ))}
        <p>
          <select onChange={(e) => choose(e.target.value)} value={objective}>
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
          <button onClick={() => start("adaptive", objective)}>
            Train objective
          </button>
        </p>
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
        {data?.themes.map((t) => (
          <details key={t.theme}>
            <summary>
              {t.theme} · {pct(t.proficiency)} · {t.n} observations ·{" "}
              {pct(t.confidence)} confidence
            </summary>
            <p>
              {t.missed} missed of {t.opportunities} game opportunities ·{" "}
              {Math.floor(t.days)} days ago · 30-day change{" "}
              {t.trend === null ? "unknown" : pct(t.trend)}
            </p>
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
