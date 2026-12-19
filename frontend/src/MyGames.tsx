import { useEffect, useState } from "react";
import { Chessboard } from "react-chessboard";
import { api } from "./client";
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
  ply: number;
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
export function MyGames({ root }: { root: string }) {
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
  return (
    <>
      <article>
        <h2>Completed games</h2>
        <input
          value={q}
          placeholder="Player, event, date or platform"
          onChange={(e) => search(e.target.value)}
        />
        <div style={{ maxHeight: 210, overflow: "auto" }}>
          {games
            .filter((x) =>
              Object.values(x)
                .join(" ")
                .toLowerCase()
                .includes(q.toLowerCase()),
            )
            .map((x) => (
              <p key={x.id}>
                <button
                  onClick={() => {
                    show(undefined);
                    open(x.id);
                    go(0);
                    refresh((x) => x + 1);
                  }}
                >
                  {x.white} – {x.black} · {x.result}
                </button>{" "}
                {x.platform} · {x.category} · {x.played_at?.slice(0, 10)}{" "}
                {x.event} {x.status} {x.status && x.critical + " critical"}
              </p>
            ))}
        </div>
        {!games.length && <p>Import a completed game in Connected Accounts.</p>}
        {error && <p role="alert">{error}</p>}
      </article>
      {data && row && (
        <article>
          <h2>
            {row.white} – {row.black}
          </h2>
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
          <div
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: 20,
              marginTop: 12,
            }}
          >
            <div style={{ width: "min(440px,100%)" }}>
              <Chessboard
                options={{
                  position: data.frames[ply],
                  allowDragging: false,
                  boardOrientation: data.side === "White" ? "white" : "black",
                }}
              />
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
            <div style={{ flex: "1 1 240px", minWidth: 0 }}>
              <div style={{ maxHeight: 145, overflow: "auto" }}>
                {data.san.map((m, i) => (
                  <button key={i} onClick={() => go(i + 1)}>
                    {m}
                  </button>
                ))}
              </div>
              <p>Your evaluation before each turn · select a bar</p>
              <div
                style={{ display: "flex", alignItems: "center", height: 84 }}
              >
                {data.positions.map((x) => (
                  <button
                    key={x.ply}
                    title={x.before_cp + " cp"}
                    style={{
                      minWidth: 1,
                      flex: 1,
                      padding: 0,
                      height: Math.min(80, 10 + Math.abs(x.before_cp) / 6),
                      background: x.before_cp < 0 ? "#d88775" : "#78bfa6",
                    }}
                    onClick={() => go(x.ply)}
                  />
                ))}
              </div>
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
                    {p.played} → {p.best} · {p.kind}
                  </h3>
                  <p>
                    {p.before_cp} → {p.after_cp} cp · {p.engine} depth {p.depth}{" "}
                    · clock {p.remaining ?? "unknown"}
                  </p>
                  {Object.entries(p.evidence.motifs).map(([k, v]) => (
                    <p key={k}>
                      {k} · {v} ({p.confidence})
                    </p>
                  ))}
                  {p.evidence.lines.map((x) => (
                    <p key={x.line[0]}>
                      {x.cp} cp · {x.line.join(" ")}
                    </p>
                  ))}
                  <button
                    onClick={() => act("/save/" + ply + "?saved=" + !p.saved)}
                  >
                    {p.saved ? "Unsave" : "Save position"}
                  </button>
                </>
              )}
            </div>
          </div>
        </article>
      )}
    </>
  );
}
