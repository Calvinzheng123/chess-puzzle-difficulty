import { useState, useEffect } from "react";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  Tooltip,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";
import { ArrowRight } from "lucide-react";
import {
  api,
  date,
  pct,
  initial,
  modes,
  names,
  algorithms,
  type Profile,
  type Settings,
  type Stats,
  type Rec,
  type Review,
} from "./client";

function Chart({
  data,
  y = "elo_after",
  x = "label",
}: {
  data: object[];
  y?: string;
  x?: string;
}) {
  return (
    <ResponsiveContainer width="100%" height={215}>
      <LineChart data={data} margin={{ left: 0, right: 18, top: 15 }}>
        <CartesianGrid vertical={false} stroke="#273140" />
        <XAxis dataKey={x} minTickGap={40} />
        <YAxis width={48} domain={["auto", "auto"]} />
        <Tooltip
          contentStyle={{ background: "#10151c", border: "1px solid #334155" }}
        />
        <Line
          isAnimationActive={false}
          type="monotone"
          dataKey={y}
          dot={data.length < 15}
          stroke="#44d48c"
          strokeWidth={2}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
export function Dashboard({ stats }: { stats: Stats }) {
  const h = stats.history;
  if (!h.length)
    return (
      <article>
        Complete a puzzle to see your rating history and tactical performance.
      </article>
    );
  const times = h.flatMap((e) => (e.duration === null ? [] : [e.duration]));
  const streak = h.length - 1 - h.findLastIndex((e) => !e.solved);
  const daily: Record<string, number> = {};
  h.forEach((e) => {
    let d = e.attempted_at.slice(0, 10);
    daily[d] = (daily[d] || 0) + 1;
  });
  const end = new Date(h.at(-1)!.attempted_at).getTime();
  const themes = Object.entries(stats.skills).sort(
    (a, b) => b[1].attempts - a[1].attempts,
  );
  return (
    <>
      <div className="tiles">
        {Object.entries({
          Rating: Math.round(stats.elo),
          Attempts: h.length,
          Success: pct(h.filter((e) => e.solved).length / h.length),
          "Avg. time": times.length
            ? Math.round(times.reduce((a, b) => a + b) / times.length) + "s"
            : "—",
          "Win streak": streak,
        }).map(([k, v]) => (
          <article key={k}>
            <small>{k}</small>
            <strong>{v}</strong>
          </article>
        ))}
      </div>
      <article>
        <h2>Rating history</h2>
        <Chart data={h.map((e) => ({ ...e, label: date(e.attempted_at) }))} />
      </article>
      <div className="pair">
        <article>
          <h2>Tactical performance</h2>
          <p>Theme Elo relative to your global rating</p>
          {!themes.length && "No tracked themes yet."}
          {themes.map(([t, s]) => (
            <div className="line" key={t}>
              <span>
                {t} · {s.solved}/{s.attempts}
              </span>
              <meter min={-400} max={400} value={s.elo - stats.elo} />
              <b>{Math.round(s.elo)}</b>
            </div>
          ))}
        </article>
        <div>
          <article>
            <h2>Activity</h2>
            <p>Last 84 days ending {date(h.at(-1)!.attempted_at)} · UTC</p>
            <div className="heat">
              {Array.from({ length: 84 }, (_, i) => {
                const d = new Date(end - (83 - i) * 86400000)
                  .toISOString()
                  .slice(0, 10);
                return (
                  <i
                    key={i}
                    title={d + " · " + (daily[d] || 0)}
                    style={{
                      background: daily[d]
                        ? "rgba(34,197,94," +
                          Math.min(1, 0.3 + daily[d] / 12) +
                          ")"
                        : undefined,
                    }}
                  />
                );
              })}
            </div>
          </article>
          <article>
            <h2>Success by difficulty</h2>
            {[0, 1000, 1300, 1600, 1900, 2200].map((n, i, a) => {
              const rows = h.filter(
                (e) =>
                  e.puzzle_rating >= n &&
                  e.puzzle_rating < (a[i + 1] || Infinity),
              );
              return rows.length ? (
                <div key={n} className="line">
                  <span>
                    {n}
                    {a[i + 1] ? "–" + (a[i + 1] - 1) : "+"}
                  </span>
                  <b>
                    {pct(rows.filter((e) => e.solved).length / rows.length)}
                  </b>
                </div>
              ) : null;
            })}
          </article>
        </div>
      </div>
      <article>
        <h2>Recent practice</h2>
        {h
          .slice(-12)
          .reverse()
          .map((e, i) => (
            <div key={i} className="line">
              <span>
                {date(e.attempted_at)} · #{e.puzzle}
              </span>
              {e.solved ? "Solved" : "Missed"}
              <b>{Math.round(e.elo_after)}</b>
            </div>
          ))}
      </article>
    </>
  );
}
export function Reviews({
  rows,
  go,
  stats,
}: {
  rows: Review[];
  go: () => void;
  stats: Stats;
}) {
  const due = rows.filter((r) => r.due).length;
  return (
    <>
      <article>
        <h2>{due} due for review</h2>
        <p>
          {rows.reduce((s, r) => s + r.total - 1, 0)} repeat attempts ·{" "}
          {rows.length - due} up to date
        </p>
        <button className="green" disabled={!due} onClick={go}>
          Start review <ArrowRight />
        </button>
      </article>
      {["Due now", "Upcoming"].map((s, i) => (
        <article key={s}>
          <h2>{s}</h2>
          {rows
            .filter((r) => r.due === !i)
            .map((r) => (
              <div key={r.puzzle} className="line">
                <b>#{r.puzzle}</b>
                {r.outcome} · {r.total} attempts <span>{date(r.next_at)}</span>
              </div>
            ))}
        </article>
      ))}
      <article>
        <h2>Previously missed</h2>
        {stats.history
          .filter((e) => !e.solved)
          .slice(-20)
          .reverse()
          .map((e, i) => (
            <div key={i} className="line">
              #{e.puzzle} <span>{date(e.attempted_at)}</span>
            </div>
          ))}
      </article>
    </>
  );
}
export function Explorer({ get }: { get: (alg: string) => Promise<Rec[]> }) {
  const [alg, set] = useState("mmr"),
    [list, show] = useState<Rec[]>([]),
    [error, fail] = useState("");
  useEffect(() => {
    let valid = true;
    show([]);
    get(alg)
      .then((r) => valid && show(r))
      .catch((e) => fail(e.message));
    return () => {
      valid = false;
    };
  }, [alg]);
  return (
    <>
      <article>
        <h2>Ranking comparison</h2>
        <p>
          Analysis mode shows tactical tags. The training board keeps these
          hidden.
        </p>
        <select
          aria-label="Algorithm"
          value={alg}
          onChange={(e) => set(e.target.value)}
        >
          {algorithms.map((a) => (
            <option key={a} value={a}>
              {names[a]}
            </option>
          ))}
        </select>{" "}
        {error}
      </article>
      {list.map((r) => (
        <article key={r.id}>
          <div className="line">
            <h2>
              {r.position}. #{r.id} · {r.rating}
            </h2>
            <b>
              {pct(r.probability)} solve · {r.analysis!.score.toFixed(3)}
            </b>
          </div>
          <p>
            {r.reason} · {r.analysis!.sources.join(", ")} ·{" "}
            {r.analysis!.version}
          </p>
          <div className="flex flex-wrap gap-4">
            {Object.entries(r.analysis!.components).map(([key, v]) => (
              <span key={key}>
                {key} {pct(v)}
              </span>
            ))}
          </div>
        </article>
      ))}
    </>
  );
}
export function Preferences({
  config,
  apply,
}: {
  config: Settings;
  apply: (s: Settings) => void;
}) {
  const [s, set] = useState(config),
    [profiles, load] = useState<Profile[]>([]);
  useEffect(() => {
    api<Profile[]>("/users").then(load);
  }, []);
  return (
    <article className="form">
      <h2>Practice profile</h2>
      <label>
        Profile
        <select
          aria-label="Profile"
          value={
            s.source === "simulated"
              ? "demo"
              : profiles.some(
                    (p) => p.source === "real" && p.player === s.player,
                  )
                ? "real:" + s.player
                : "new"
          }
          onChange={(e) =>
            set(
              e.target.value === "demo"
                ? initial
                : {
                    ...s,
                    mode: "adaptive",
                    source: "real",
                    player: e.target.value.slice(5),
                  },
            )
          }
        >
          <option value="demo">Demo · synthetic</option>
          {profiles
            .filter((p) => p.source === "real")
            .map((p) => (
              <option value={"real:" + p.player} key={p.player}>
                {p.player} · real
              </option>
            ))}
          <option value="new">New real profile</option>
        </select>
      </label>
      {s.source === "real" && (
        <>
          <label>
            Player name
            <input
              value={s.player}
              onChange={(e) => set({ ...s, player: e.target.value })}
            />
          </label>
          <label>
            Starting rating (new players)
            <input
              type="number"
              value={s.rating}
              onChange={(e) => set({ ...s, rating: +e.target.value })}
            />
          </label>
        </>
      )}
      <label>
        Training mode
        <select
          value={s.mode}
          onChange={(e) => set({ ...s, mode: e.target.value })}
        >
          {modes.map((m) => (
            <option key={m} value={m}>
              {names[m]}
            </option>
          ))}
        </select>
      </label>
      {(["target", "diversity", "exploration"] as const).map((k) => (
        <label key={k}>
          {k} · {k === "exploration" ? s[k] : pct(s[k])}
          <input
            type="range"
            min={k === "target" ? 0.2 : 0}
            max={k === "exploration" ? 5 : 0.95}
            step={k === "exploration" ? 1 : 0.05}
            value={s[k]}
            onChange={(e) => set({ ...s, [k]: +e.target.value })}
          />
        </label>
      ))}
      <label>
        Batch ranking (baseline)
        <input
          type="checkbox"
          checked={!!s.batch}
          onChange={(e) => set({ ...s, batch: e.target.checked })}
        />
      </label>
      {(["spaced", "showRating", "showProb"] as const).map((k, i) => (
        <label key={k}>
          {
            [
              "Spaced reviews",
              "Show puzzle rating",
              "Show predicted probability",
            ][i]
          }
          <input
            type="checkbox"
            checked={s[k]}
            onChange={(e) => set({ ...s, [k]: e.target.checked })}
          />
        </label>
      ))}
      <button
        className="green"
        disabled={
          !/^[a-zA-Z0-9_-]+$/.test(s.player) ||
          s.rating < 100 ||
          s.rating > 4000
        }
        onClick={() => apply(s)}
      >
        Save & train
      </button>
    </article>
  );
}
type Metric = {
  log_loss: number;
  auc: number;
  curve: object[];
  coverage: number;
  diversity: number;
  rate: number;
  latency_ms: number;
};
export function Insights() {
  const [data, set] = useState<Record<string, any>>({});
  useEffect(() => {
    api<Record<string, any>>("/models/metrics").then(set);
  }, []);
  return (
    <>
      <article>
        <h2>Experiment reports</h2>
        <p>
          Difficulty uses Lichess ratings. Solve predictions and policy
          comparisons below use simulated players only.
        </p>
      </article>
      {data.difficulty?.rows.map((r: any, i: number) => (
        <div className="line" key={i}>
          {r.features} · seed {r.seed} · {r.stage}
          <b>{r.rmse.toFixed(2)} RMSE</b>
        </div>
      ))}
      {Object.entries<Metric>(data.solve?.metrics || {}).map(([name, m]) => (
        <article key={name}>
          <h2>{name} · calibration</h2>
          <p>
            Log loss {m.log_loss.toFixed(3)} · ROC AUC {m.auc.toFixed(3)} ·
            predicted vs observed
          </p>
          <Chart data={m.curve} x="pred" y="actual" />
        </article>
      ))}
      <article>
        <h2>Policy and ablation results</h2>
        {Object.entries<Metric>(data.policy?.policies || {}).map(([k, r]) => (
          <div className="line" key={k}>
            <b>{k}</b>
            <span>
              {pct(r.rate)} solved · {pct(r.coverage)} coverage ·{" "}
              {r.diversity.toFixed(2)} diversity · {r.latency_ms.toFixed(1)} ms
            </span>
          </div>
        ))}
        {Object.entries<Metric>(data.ablation || {}).map(([k, r]) => (
          <div className="line" key={k}>
            {k === "full" ? k : "Without " + k}
            <span>{r.log_loss.toFixed(4)} log loss</span>
          </div>
        ))}
      </article>
      {data.benchmark && (
        <article>
          <h2>
            Retrieval latency · {data.benchmark.size.toLocaleString()} puzzles
          </h2>
          {Object.entries<{ retrieval_ms: number[] }>(
            data.benchmark.backends,
          ).map(([k, v]) => (
            <div className="line" key={k}>
              <b>{k}</b>
              <span>
                p50 {v.retrieval_ms[0].toFixed(2)} ms · p95{" "}
                {v.retrieval_ms[1].toFixed(2)} ms
              </span>
            </div>
          ))}
        </article>
      )}
      {data.shap && (
        <article>
          <h2>Mean absolute SHAP · solve model</h2>
          {Object.entries<number>(data.shap.solve)
            .slice(0, 12)
            .map(([k, v]) => (
              <div className="line" key={k}>
                {k}
                <b>{v.toFixed(3)}</b>
              </div>
            ))}
        </article>
      )}
    </>
  );
}
