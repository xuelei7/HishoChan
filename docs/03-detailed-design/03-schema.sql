-- Phase 3.3 の設計検証用。空の SQLite に読み込む。運用 DB には適用しない。実装は backend/planner/migrations/ を参照。
PRAGMA foreign_keys = ON;

CREATE TABLE user_profile (
    id INTEGER PRIMARY KEY,
    focus_mode INTEGER NOT NULL DEFAULT 0 CHECK (focus_mode IN (0, 1)),
    muted INTEGER NOT NULL DEFAULT 0 CHECK (muted IN (0, 1))
);

-- タスクは1件1行。予定日と開始時刻は日本時間。絶対日時は UTC。
CREATE TABLE task (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES user_profile(id),
    title TEXT NOT NULL CHECK (length(trim(title)) > 0),
    planned_on TEXT NOT NULL,
    start_time TEXT,
    is_fixed INTEGER NOT NULL DEFAULT 0 CHECK (is_fixed IN (0, 1)),
    preferred_from TEXT,
    preferred_until TEXT,
    deadline_at TEXT,
    duration_min INTEGER CHECK (duration_min > 0),
    remaining_min INTEGER CHECK (remaining_min >= 0),
    importance INTEGER CHECK (importance BETWEEN 1 AND 3),
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'done', 'deleted')),
    completed_at TEXT,
    deleted_at TEXT,
    version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    CHECK (preferred_from IS NULL OR preferred_until IS NULL OR preferred_from < preferred_until),
    CHECK ((status = 'open' AND completed_at IS NULL AND deleted_at IS NULL)
        OR (status = 'done' AND completed_at IS NOT NULL AND deleted_at IS NULL)
        OR (status = 'deleted' AND deleted_at IS NOT NULL))
);
CREATE INDEX task_by_day ON task(owner_id, planned_on, start_time, id)
    WHERE status <> 'deleted';

-- タスクごとに最大1行。無効化後も行を維持し、版を再利用しない。
CREATE TABLE reminder (
    task_id INTEGER PRIMARY KEY REFERENCES task(id),
    revision INTEGER NOT NULL DEFAULT 1 CHECK (revision >= 1),
    mode TEXT NOT NULL CHECK (mode IN ('start', 'before', 'absolute')),
    lead_min INTEGER CHECK (lead_min > 0),
    notify_at TEXT,
    grace_min INTEGER CHECK (grace_min > 0),
    snoozed_until TEXT,
    resume_on_reopen INTEGER NOT NULL DEFAULT 0 CHECK (resume_on_reopen IN (0,1)),
    state TEXT NOT NULL DEFAULT 'pending' CHECK (state IN ('pending', 'ready', 'error', 'off')),
    CHECK ((mode = 'start' AND lead_min IS NULL AND notify_at IS NULL)
        OR (mode = 'before' AND lead_min IS NOT NULL AND notify_at IS NULL AND grace_min IS NULL)
        OR (mode = 'absolute' AND lead_min IS NULL AND notify_at IS NOT NULL AND grace_min IS NULL))
);
CREATE INDEX reminder_to_build ON reminder(state, task_id) WHERE state = 'pending';

-- 同じ段階を前面と Push で共有する。旧版の予約や送信結果も識別できる。
CREATE TABLE delivery (
    id TEXT PRIMARY KEY NOT NULL,
    task_id INTEGER NOT NULL REFERENCES reminder(task_id),
    revision INTEGER NOT NULL CHECK (revision >= 1),
    stage TEXT NOT NULL CHECK (stage IN ('normal', 'important')),
    reason TEXT NOT NULL CHECK (reason IN ('start', 'grace', 'before', 'absolute', 'snooze')),
    due_at TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'waiting'
        CHECK (state IN ('waiting', 'sending', 'accepted', 'failed', 'unknown', 'cancelled')),
    channel TEXT CHECK (channel IN ('foreground', 'push')),
    claimed_at TEXT,
    accepted_at TEXT,
    received_at TEXT,
    UNIQUE (task_id, revision, stage),
    CHECK ((state IN ('waiting', 'cancelled') AND channel IS NULL AND claimed_at IS NULL)
        OR (state IN ('sending', 'accepted', 'failed', 'unknown')
            AND channel IS NOT NULL AND claimed_at IS NOT NULL)),
    CHECK ((state = 'accepted') = (accepted_at IS NOT NULL))
);
CREATE INDEX delivery_due ON delivery(due_at) WHERE state = 'waiting';

-- 購読を解除・失効したら削除。初版は本人につき1ブラウザ。
CREATE TABLE push_subscription (
    owner_id INTEGER PRIMARY KEY REFERENCES user_profile(id),
    endpoint TEXT NOT NULL UNIQUE,
    p256dh TEXT NOT NULL,
    auth TEXT NOT NULL
);

-- 確定した操作ごとに1行。結果には変更対象のID・版・結果コードだけを含める。
CREATE TABLE operation_receipt (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES user_profile(id),
    operation_id TEXT NOT NULL,
    request_digest TEXT NOT NULL,
    result_json TEXT NOT NULL CHECK (json_valid(result_json)),
    committed_at TEXT NOT NULL,
    UNIQUE (owner_id, operation_id)
);
