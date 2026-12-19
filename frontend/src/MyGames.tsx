import { useEffect, useState } from "react";
import { Chess } from "chess.js";
import { Chessboard } from "react-chessboard";
import { api } from "./client";
function notation(fen: string, line: string[]) {
  const b = new Chess(fen);
  return line.map((uci) => b.move(uci).san).join(" ");
}
function evaluation(cp: number) {
  if (Math.abs(cp) >= 9900)
    return (cp < 0 ? "−" : "") + "M" + (10000 - Math.abs(cp));
  return (cp > 0 ? "+" : "") + (cp / 100).toFixed(2);
}
type Summary = {
  id: number;
  white: string;
  black: string;
  event: string;
  played_at: string;
  category: string;
  platform: string;
  result: string;
  status: string;
  progress: number;
  total: number;
  critical: number;
  error: string;
};
type Position = {
  id: number;
  ply: number;
  fen: string;
  played: string;
  best: string;
  before_cp: number;
  after_cp: number;
  severity: string;
  kind: string;
  engine: string;
  depth: number;
  confidence: number;
  remaining: number | null;
  saved: number;
  evidence: {
    motifs: Record<string, string>;
    lines: { line: string[]; cp: number }[];
  };
};
type Replay = {
  side: string;
  frames: string[];
  san: string[];
  positions: Position[];
};
export function MyGames({
  root,
  practice,
}: {
  root: string;
  practice: (id: number) => void;
}) {
  const [page, turn] = useState(0),
    [filters, setFilters] = useState<Record<string, string>>({}),
    [ready, loaded] = useState(false);
  const [games, list] = useState<Summary[]>([]),
    [id, open] = useState(0),
    [ply, go] = useState(0),
    [q, search] = useState(""),
    [data, show] = useState<Replay>(),
    [mode, choose] = useState("standard"),
    [error, fail] = useState(""),
    [tick, refresh] = useState(0);
  const url = root + "/" + id;
  useEffect(() => {
    let active = true,
      t: number;
    async function load() {
      try {
        let rows = await api<Summary[]>(root);
        if (!active) return;
        list(rows);
        loaded(true);
        if (id) {
          let g = await api<Replay>(url);
          if (active) show(g);
        }
        if (active && rows.some((r) => r.status === "running"))
          t = window.setTimeout(load, 1200);
      } catch (e) {
        if (active) fail(String(e));
      }
    }
    load();
    return () => {
      active = false;
      clearTimeout(t);
    };
  }, [root, id, tick]);
  async function act(path: string) {
    try {
      fail("");
      await api(url + path, {});
      refresh((x) => x + 1);
    } catch (e) {
      fail(String(e));
    }
  }
  const row = games.find((x) => x.id === id),
    p = data?.positions.find((x) => x.ply === ply);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (!data || (e.target as HTMLElement).closest("input,textarea,select"))
        return;
      if (e.key === "ArrowRight") go((i) => Math.min(data.san.length, i + 1));
      if (e.key === "ArrowLeft") go((i) => Math.max(0, i - 1));
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [data]);
  const fields = ["platform", "category", "result", "status"] as const;
  const filtered = games.filter(
    (x) =>
      [x.white, x.black, x.event, x.played_at]
        .join(" ")
        .toLowerCase()
        .includes(q.toLowerCase()) &&
      fields.every((k) => !filters[k] || (x[k] || "pending") === filters[k]) &&
      (!filters.from || x.played_at >= filters.from) &&
      (!filters.to || x.played_at.slice(0, 10) <= filters.to),
  );
  if (filters.order) filtered.reverse();
  function filter(k: string, v: string) {
    turn(0);
    setFilters({ ...filters, [k]: v });
  }
  const offset = Math.min(
    page,
    Math.max(0, Math.ceil(filtered.length / 10) - 1),
  );
  return (
    <>
      {error && <p role="alert">{error}</p>}
      {!id && (
        <article>
          <h2>Completed games</h2>
          <div className="controls">
            <input
              aria-label="Search games"
              placeholder="Player or event"
              value={q}
              onChange={(e) => {
                turn(0);
                search(e.target.value);
              }}
            />
            {fields.map((k) => (
              <select
                key={k}
                aria-label={k}
                onChange={(e) => filter(k, e.target.value)}
                value={filters[k] || ""}
              >
                <option value="">Any {k}</option>
                {Array.from(new Set(games.map((x) => x[k] || "pending"))).map(
                  (v) => (
                    <option key={v}>{v}</option>
                  ),
                )}
              </select>
            ))}
            <select
              value={filters.order || ""}
              aria-label="Date order"
              onChange={(e) => filter("order", e.target.value)}
            >
              <option value="">Newest first</option>
              <option value="reverse">Oldest first</option>
            </select>
            {["from", "to"].map((k) => (
              <label key={k}>
                {k}
                <input
                  type="date"
                  value={filters[k] || ""}
                  onChange={(e) => filter(k, e.target.value)}
                />
              </label>
            ))}
          </div>
          {!ready && !error && <p role="status">Loading games…</p>}
          {ready && !filtered.length && (
            <p>
              {games.length
                ? "No matching games."
                : "Import a completed game in Connected Accounts."}
            </p>
          )}
          {filtered.slice(10 * offset, 10 * offset + 10).map((x) => (
            <button
              key={x.id}
              className="gameRow"
              onClick={() => {
                open(x.id);
                go(0);
                window.scrollTo(0, 0);
              }}
            >
              <span>
                {x.white} – {x.black}
                <small title={x.event}>{x.event}</small>
              </span>
              <span>
                {x.platform} · {x.category}
              </span>
              <span>
                {x.played_at.includes("?")
                  ? "Undated"
                  : x.played_at.slice(0, 10)}
              </span>
              <b>{x.result}</b>
              <span>
                {x.status === "running"
                  ? x.progress + "/" + x.total
                  : x.status || "Pending"}
              </span>
            </button>
          ))}
          {filtered.length > 10 && (
            <div className="controls">
              <button disabled={!offset} onClick={() => turn(offset - 1)}>
                Previous
              </button>
              {offset + 1} / {Math.ceil(filtered.length / 10)}
              <button
                disabled={10 * (offset + 1) >= filtered.length}
                onClick={() => turn(offset + 1)}
              >
                Next
              </button>
            </div>
          )}
        </article>
      )}
      {!!id && (
        <div className="controls">
          <button
            onClick={() => {
              open(0);
              show(undefined);
              fail("");
            }}
          >
            ← Games
          </button>
          {row && (
            <h2>
              {row.white} – {row.black}
            </h2>
          )}
          {!data && !error && <small>Loading moves…</small>}
        </div>
      )}
      {data && row && (
        <article className="gameDetail">
          <div className="controls">
            {row.status === "running" ? (
              <button onClick={() => act("/cancel")}>
                Cancel · {row.progress}/{row.total}
              </button>
            ) : (
              <>
                <select value={mode} onChange={(e) => choose(e.target.value)}>
                  {["quick", "standard", "deep"].map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
                <button onClick={() => act("/analyze?mode=" + mode)}>
                  Analyze with Stockfish
                </button>{" "}
                {row.error}
              </>
            )}
          </div>
          <div className="study">
            <div className="studyboard">
              <Chessboard
                options={{
                  position: data.frames[ply],
                  lightSquareStyle: { backgroundColor: "#e6ecdc" },
                  darkSquareStyle: { backgroundColor: "#73998b" },
                  allowDragging: false,
                  boardOrientation: data.side === "White" ? "white" : "black",
                }}
              />
              <div className="controls">
                <button disabled={!ply} onClick={() => go(ply - 1)}>
                  Previous
                </button>{" "}
                {ply}/{data.san.length}{" "}
                <button
                  disabled={ply === data.san.length}
                  onClick={() => go(ply + 1)}
                >
                  Next move
                </button>
              </div>
            </div>
            <div style={{ flex: "1 1 240px", minWidth: 0 }}>
              <div className="moves">
                {data.san.map((m, i) => (
                  <button
                    aria-pressed={i + 1 === ply}
                    key={i}
                    onClick={() => go(i + 1)}
                  >
                    {m}
                  </button>
                ))}
              </div>
              {data.positions.length > 0 ? (
                <>
                  <p>Your evaluation · select a turn</p>
                  <div className="evalPlot">
                    {data.positions.map((x, column) => (
                      <button
                        key={x.ply}
                        aria-label={"Go to ply " + (x.ply + 1)}
                        aria-pressed={x.ply === ply}
                        title={
                          data.san[x.ply] + " · " + evaluation(x.before_cp)
                        }
                        style={{
                          gridRow: "1/3",
                          gridColumn: column + 1,
                        }}
                        onClick={() => go(x.ply)}
                      >
                        <i
                          style={{
                            [x.before_cp < 0 ? "top" : "bottom"]: "51%",
                            height: Math.min(
                              40,
                              4 + Math.abs(x.before_cp) / 10,
                            ),
                            background: x.before_cp < 0 ? "#d88775" : "#78bfa6",
                          }}
                        />
                      </button>
                    ))}
                  </div>
                </>
              ) : (
                <p>
                  {row.status === "running"
                    ? "Analyzing your first position…"
                    : "Run analysis to compare your decisions with engine lines."}
                </p>
              )}
              {data.positions
                .filter((x) => x.severity !== "none" || x.saved)
                .map((x) => (
                  <button key={x.ply} onClick={() => go(x.ply)}>
                    {x.saved ? "★ " : ""}
                    {data.san[x.ply]} · {x.severity}
                  </button>
                ))}
              {p && (
                <>
                  <h3>
                    {data.san[p.ply]} → {notation(p.fen, [p.best])} ·{" "}
                    {p.kind === "unknown" ? "Unclassified" : p.kind}
                  </h3>
                  <p>
                    {evaluation(p.before_cp)} → {evaluation(p.after_cp)} ·{" "}
                    {p.engine} depth {p.depth} · clock{" "}
                    {p.remaining ?? "unknown"}
                  </p>
                  {Object.entries(p.evidence.motifs).map(([k, v]) => (
                    <p key={k}>
                      {k} · {v} ({p.confidence})
                    </p>
                  ))}
                  {p.evidence.lines.map((x) => (
                    <p key={x.line[0]}>
                      <b className="score">{evaluation(x.cp)}</b>{" "}
                      <span className="notation">
                        {notation(p.fen, x.line)}
                      </span>
                    </p>
                  ))}
                  <button
                    onClick={() => act("/save/" + ply + "?saved=" + !p.saved)}
                  >
                    {p.saved ? "Unsave" : "Save position"}
                  </button>
                  {!["unknown", "executed"].includes(p.kind) && (
                    <button onClick={() => practice(p.id)}>
                      Practice similar positions
                    </button>
                  )}
                </>
              )}
            </div>
          </div>
        </article>
      )}
    </>
  );
}
