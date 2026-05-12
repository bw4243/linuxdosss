CREATE TABLE web_admin_experiments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  rule_name TEXT NOT NULL,
  variant_a_payload TEXT NOT NULL,
  variant_b_payload TEXT NOT NULL,
  traffic_split REAL NOT NULL DEFAULT 0.5 CHECK (traffic_split > 0 AND traffic_split < 1),
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','running','stopped','adopted_a','adopted_b','discarded')),
  created_at TEXT NOT NULL,
  started_at TEXT,
  ended_at TEXT,
  winner TEXT CHECK (winner IN ('a','b') OR winner IS NULL),
  adopted_rule_name TEXT,
  notes TEXT
);
CREATE INDEX idx_experiments_status ON web_admin_experiments(status);
CREATE INDEX idx_experiments_rule_name ON web_admin_experiments(rule_name);

CREATE TABLE watch_hits_experiment (
  hit_id INTEGER NOT NULL,
  experiment_id INTEGER NOT NULL,
  variant TEXT NOT NULL CHECK (variant IN ('a','b')),
  PRIMARY KEY (hit_id, experiment_id),
  FOREIGN KEY (hit_id) REFERENCES watch_hits(id) ON DELETE CASCADE,
  FOREIGN KEY (experiment_id) REFERENCES web_admin_experiments(id) ON DELETE CASCADE
);
CREATE INDEX idx_watch_hits_experiment_exp ON watch_hits_experiment(experiment_id, variant);

CREATE TABLE web_admin_experiment_exposures (
  experiment_id INTEGER NOT NULL,
  variant TEXT NOT NULL CHECK (variant IN ('a','b')),
  topic_id INTEGER NOT NULL,
  source_key TEXT NOT NULL,
  exposed_at TEXT NOT NULL,
  PRIMARY KEY (experiment_id, topic_id, source_key),
  FOREIGN KEY (experiment_id) REFERENCES web_admin_experiments(id) ON DELETE CASCADE
);
CREATE INDEX idx_experiment_exposures_exp_variant ON web_admin_experiment_exposures(experiment_id, variant);
