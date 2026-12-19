"""Only append migrations. Existing practice games retain their original IDs."""

import json
from datetime import datetime, timezone

MIGRATIONS = [
    """CREATE TABLE practice_events(
 event_id INTEGER PRIMARY KEY, user_id TEXT, session_id TEXT, recommendation_id TEXT REFERENCES impressions(id),
 puzzle_id TEXT,timestamp TEXT,event_type TEXT,model_version TEXT,algorithm TEXT,rank_position INTEGER,
 retrieval_sources TEXT,predicted_probability REAL,recommendation_score REAL,data_source TEXT,
 platform TEXT,metadata TEXT,dedupe TEXT, UNIQUE(recommendation_id,event_type,dedupe));
 CREATE INDEX exposure_history ON practice_events(user_id,data_source,session_id,event_type);
 CREATE INDEX impression_session ON impressions(session,puzzle);
"""
]


def migrate(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS schema_versions(version INTEGER PRIMARY KEY,applied TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    for version, script in enumerate(MIGRATIONS, 1):
        with db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM schema_versions WHERE version=?", (version,)
            ).fetchone():
                continue
            for sql in script.split(";"):
                if sql.strip():
                    db.execute(sql)
            db.execute("INSERT INTO schema_versions(version) VALUES (?)", (version,))


def emit(db, key, kind, request="", **meta):
    db.execute(
        """INSERT OR IGNORE INTO practice_events
 SELECT NULL,player,session,id,puzzle,?,?,version,algorithm,position,sources,probability,score,source,
 'chesssense',?,? FROM impressions WHERE id=?""",
        (datetime.now(timezone.utc).isoformat(), kind, json.dumps(meta), request, key),
    )


MIGRATIONS.append("""
CREATE TABLE connected_accounts(id TEXT PRIMARY KEY,player TEXT NOT NULL,platform TEXT,username TEXT,external_id TEXT,
 kind TEXT,verified INTEGER,connected_at TEXT,last_sync TEXT,status TEXT,ratings TEXT,expires REAL,UNIQUE(player,platform,external_id,kind));
CREATE TABLE history_games(id INTEGER PRIMARY KEY,player TEXT NOT NULL,platform TEXT,external_id TEXT,account_id TEXT REFERENCES connected_accounts(id) ON DELETE CASCADE,played_at TEXT,category TEXT,time_control TEXT,color TEXT,result TEXT,original_pgn TEXT,record TEXT,game_hash TEXT,imported_at TEXT,UNIQUE(player,platform,game_hash),UNIQUE(player,platform,external_id));
CREATE INDEX history_time ON history_games(player,played_at);
CREATE TABLE external_puzzle_attempts(id INTEGER PRIMARY KEY,account_id TEXT REFERENCES connected_accounts(id) ON DELETE CASCADE,player TEXT,platform TEXT,puzzle TEXT,attempted_at TEXT,solved INTEGER,rating INTEGER,themes TEXT,metadata TEXT,imported_at TEXT,UNIQUE(player,platform,puzzle,attempted_at));
CREATE INDEX puzzle_history ON external_puzzle_attempts(player,attempted_at);
CREATE TABLE sync_jobs(id TEXT PRIMARY KEY,player TEXT,platform TEXT,account_id TEXT REFERENCES connected_accounts(id) ON DELETE CASCADE,started TEXT,completed TEXT,status TEXT,imported INTEGER DEFAULT 0,skipped INTEGER DEFAULT 0,errors TEXT DEFAULT '[]');
CREATE TABLE retention(player TEXT PRIMARY KEY,days INTEGER);
""")
MIGRATIONS.append("""
CREATE TABLE analysis_jobs(game_id INTEGER PRIMARY KEY REFERENCES history_games(id) ON DELETE CASCADE,status TEXT,progress INTEGER,total INTEGER,mode TEXT,error TEXT);
CREATE TABLE game_positions(id INTEGER PRIMARY KEY,game_id INTEGER REFERENCES history_games(id) ON DELETE CASCADE,ply INTEGER,fen TEXT,played TEXT,best TEXT,before_cp INTEGER,after_cp INTEGER,loss INTEGER,expected_loss REAL,phase TEXT,remaining REAL,duration REAL,depth INTEGER,engine TEXT,evidence TEXT,cache_key TEXT,analyzed_at TEXT,saved INTEGER DEFAULT 0,UNIQUE(game_id,ply));
CREATE TABLE mistakes(position_id INTEGER PRIMARY KEY REFERENCES game_positions(id) ON DELETE CASCADE,severity TEXT,kind TEXT,motifs TEXT,confidence REAL,detected_at TEXT);
CREATE INDEX critical_loss ON game_positions(game_id,expected_loss);
""")
MIGRATIONS.append("""
CREATE TABLE recommendation_links(impression TEXT PRIMARY KEY REFERENCES impressions(id),position_id INTEGER REFERENCES game_positions(id) ON DELETE CASCADE,similarity REAL);
""")
MIGRATIONS.append("""
CREATE TABLE calculations(id TEXT PRIMARY KEY,player TEXT,source TEXT,position_id INTEGER REFERENCES game_positions(id) ON DELETE CASCADE,puzzle TEXT,fen TEXT,reference TEXT,started TEXT,seconds INTEGER,submitted TEXT,grade TEXT,FOREIGN KEY(player,source) REFERENCES profiles);
CREATE INDEX calculation_history ON calculations(player,source,started);
""")
MIGRATIONS.append("""
CREATE TABLE preparation(player TEXT PRIMARY KEY,settings TEXT NOT NULL);
CREATE TABLE plan_days(player TEXT,day TEXT,task TEXT,reason TEXT,done INTEGER DEFAULT 0,PRIMARY KEY(player,day));
CREATE TABLE assessment_pool(player TEXT,puzzle TEXT,slot INTEGER,exercise TEXT UNIQUE REFERENCES calculations(id),PRIMARY KEY(player,puzzle));
""")
