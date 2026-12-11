"""Project-scoped incident records, evidence snapshots and verified resolutions."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import hashlib
import os
from pathlib import Path
import re

import diagnosis
import model_client
import sources


SEED = Path(__file__).with_name("data") / "support.json"
STATUSES = ("open", "needs_info", "escalated", "resolved")
FIELDS = ("cause", "fix", "verification", "note")


class InputError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def timestamp():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def encode(value):
    return json.dumps(value, ensure_ascii=False)


def clean(data, key, limit, required=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise InputError(f"请检查 {key}，仅支持最多 {limit} 个字符的文本。")
    try:
        value.encode("utf8")
    except UnicodeError:
        raise InputError("文本含有无效字符，请使用 UTF-8。") from None
    value = sources.redact(value.strip())
    if required and not value:
        raise InputError("请填写必填内容。")
    return value


def identifier(data, key="id"):
    number = data.get(key)
    if type(number) is not int or not 0 < number < 2**63:
        raise InputError("记录编号无效。")
    return number


def ticket_record(row):
    item = dict(row)
    item["simulated"] = bool(item["simulated"])
    item["resolution"] = json.loads(item["resolution"]) if item["resolution"] else None
    return item


def source_record(row):
    item = dict(row)
    for flag in ("simulated", "builtin"):
        item[flag] = bool(item[flag])
    return item


def get_ticket(db, number, revision=None):
    row = db.execute("SELECT * FROM tickets WHERE id=?", (number,)).fetchone()
    if not row:
        raise InputError("找不到该故障工单。", 404)
    if revision is not None and (type(revision) is not int or row["revision"] != revision):
        raise InputError("工单已更新，请刷新后再提交。", 409)
    return ticket_record(row)


def get_turns(db, number):
    return [dict(row) for row in db.execute(
        "SELECT id,question,answer,at,revision,run_id FROM followups WHERE ticket=? ORDER BY revision",
        (number,))]


def resolved_cases(db, project, number):
    cases = {row["id"]: ticket_record(row) for row in db.execute(
        "SELECT * FROM tickets WHERE project=? AND status='resolved' AND id<>? ORDER BY id DESC",
        (project, number))}
    # Match a symptom first mentioned in a later reply, without indexing the assistant's questions.
    for row in db.execute("""
        SELECT ticket,answer FROM (
            SELECT f.ticket,substr(f.answer,1,500) AS answer,
                   row_number() OVER (PARTITION BY f.ticket ORDER BY f.revision DESC) AS recent
            FROM followups f JOIN tickets t ON t.id=f.ticket
            WHERE t.project=? AND t.status='resolved' AND t.id<>?
        ) WHERE recent<=3 ORDER BY ticket,recent DESC
    """, (project, number)):
        case = cases[row["ticket"]]
        case["answer_context"] = (case.get("answer_context", "") + "\n" + row["answer"]).strip()
    return list(cases.values())


def get_project(db, number):
    row = db.execute("SELECT * FROM projects WHERE id=?", (number,)).fetchone()
    if not row:
        raise InputError("找不到该项目。", 404)
    return row


def log_snapshot():
    try:
        logs = sources.redact(sources.tail_log()[-65536:].strip())
    except ValueError as exc:
        raise InputError(str(exc)) from None
    except OSError:
        raise InputError("无法读取已配置的日志文件。") from None
    return dict(logs=logs, at=timestamp())


def log_config_id():
    """Allow launchers to detect a different log source without returning its path."""
    name = os.getenv("ISSUEDESK_LOG_FILE", "").strip()
    return hashlib.sha256(os.path.abspath(name).encode("utf8")).hexdigest() if name else ""


class Support:
    def __init__(self, connect):
        self.connect = connect
        with closing(connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, repo TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tickets (
                    id INTEGER PRIMARY KEY, project INTEGER NOT NULL REFERENCES projects(id),
                    title TEXT NOT NULL, body TEXT NOT NULL, logs TEXT NOT NULL,
                    simulated INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'open',
                    at TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1, resolution TEXT
                );
                CREATE TABLE IF NOT EXISTS resources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, project INTEGER NOT NULL REFERENCES projects(id),
                    kind TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL, url TEXT NOT NULL,
                    simulated INTEGER NOT NULL, builtin INTEGER NOT NULL, at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS diagnoses (
                    id INTEGER PRIMARY KEY, ticket INTEGER NOT NULL REFERENCES tickets(id),
                    revision INTEGER NOT NULL, at TEXT NOT NULL, report TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS followups (
                    id INTEGER PRIMARY KEY, ticket INTEGER NOT NULL REFERENCES tickets(id),
                    revision INTEGER NOT NULL, run_id INTEGER NOT NULL REFERENCES diagnoses(id),
                    question TEXT NOT NULL, answer TEXT NOT NULL, at TEXT NOT NULL,
                    UNIQUE(ticket,revision)
                );
                CREATE TABLE IF NOT EXISTS checks (
                    id INTEGER PRIMARY KEY, ticket INTEGER NOT NULL REFERENCES tickets(id),
                    status TEXT NOT NULL, cause TEXT NOT NULL, fix TEXT NOT NULL,
                    verification TEXT NOT NULL, note TEXT NOT NULL, at TEXT NOT NULL,
                    run_id INTEGER REFERENCES diagnoses(id)
                );
                CREATE INDEX IF NOT EXISTS project_cases ON tickets(project,status);
                CREATE INDEX IF NOT EXISTS project_resources ON resources(project);
                CREATE INDEX IF NOT EXISTS ticket_diagnoses ON diagnoses(ticket,id);
                CREATE INDEX IF NOT EXISTS ticket_checks ON checks(ticket,id);
            """)
        with self.transaction(write=True) as db:
            if not db.execute("SELECT 1 FROM projects LIMIT 1").fetchone():
                self.seed(db)

    @contextmanager
    def transaction(self, write=False):
        with closing(self.connect()) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    @staticmethod
    def seed(db):
        demo = json.loads(SEED.read_text(encoding="utf-8-sig"))
        project = db.execute("INSERT INTO projects(name,repo) VALUES (?,?)",
                             (demo["name"], demo["repo"])).lastrowid
        at = timestamp()
        for source in demo["sources"]:
            db.execute("INSERT INTO resources(project,kind,title,text,url,simulated,builtin,at) "
                       "VALUES (?,?,?,?,?,?,1,?)",
                       (project, source["kind"], source["title"], sources.redact(source["text"]),
                        source.get("url", ""), bool(source.get("simulated")), at))
        for item in demo["tickets"]:
            solution = item.get("resolution")
            status = "resolved" if solution else "open"
            number = db.execute("INSERT INTO tickets(project,title,body,logs,simulated,status,at,resolution) "
                                "VALUES (?,?,?,?,1,?,?,?)",
                                (project, item["title"], item["body"], sources.redact(item.get("logs", "")),
                                 status, at, encode(solution) if solution else None)).lastrowid
            if solution:
                db.execute("INSERT INTO checks(ticket,status,cause,fix,verification,note,at) VALUES (?,?,?,?,?,?,?)",
                           (number, status, *(solution.get(k, "") for k in FIELDS), at))

    def state(self):
        with self.transaction() as db:
            return dict(
                projects=[dict(r) for r in db.execute("SELECT * FROM projects ORDER BY id")],
                tickets=[ticket_record(r) for r in db.execute("SELECT * FROM tickets ORDER BY id")],
                sources=[source_record(r) for r in db.execute("SELECT * FROM resources ORDER BY id DESC")],
                model=model_client.config(), local_model=model_client.is_local(),
                tail=bool(os.getenv("ISSUEDESK_LOG_FILE", "").strip()),
            )

    def detail(self, number):
        with self.transaction() as db:
            get_ticket(db, number)
            runs = [dict(json.loads(r["report"]), id=r["id"], ticket=number, revision=r["revision"], at=r["at"])
                    for r in db.execute("SELECT * FROM diagnoses WHERE ticket=? ORDER BY id DESC", (number,))]
            reviews = [dict(r) for r in db.execute("SELECT * FROM checks WHERE ticket=? ORDER BY id DESC", (number,))]
            return dict(runs=runs, reviews=reviews, turns=get_turns(db, number))

    def project(self, data):
        name = clean(data, "name", 80, True)
        repo = clean(data, "repo", 180)
        if repo and not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", repo):
            raise InputError("仓库请填写 owner/repo。")
        with self.transaction(write=True) as db:
            if db.execute("SELECT 1 FROM projects WHERE name=?", (name,)).fetchone():
                raise InputError("项目名称已存在，请换一个名称。", 409)
            return dict(id=db.execute("INSERT INTO projects(name,repo) VALUES (?,?)", (name, repo)).lastrowid)

    def ticket(self, data):
        project = identifier(data, "project")
        title = clean(data, "title", 180, True)
        body = clean(data, "body", 20000)
        logs = clean(data, "logs", 65536)
        with self.transaction(write=True) as db:
            get_project(db, project)
            row = db.execute("INSERT INTO tickets(project,title,body,logs,simulated,at) VALUES (?,?,?,?,0,?)",
                             (project, title, body, logs, timestamp()))
            return dict(id=row.lastrowid)

    def source(self, data):
        project = identifier(data, "project")
        kind = data.get("kind")
        if kind not in ("doc", "code"):
            raise InputError("请选择文档或代码。")
        with self.transaction() as db:
            repo = get_project(db, project)["repo"]
        url = clean(data, "url", 2048)
        if url:
            try:
                item = sources.github_file(url)
            except ValueError as exc:
                raise InputError(str(exc)) from None
            if repo and item["repo"].casefold() != repo.casefold():
                raise InputError("文件所属仓库与当前项目不符。")
            url = item["url"]
            title = clean(item, "title", 512, True)
            text = clean(item, "text", 200000, True)
        else:
            title = clean(data, "title", 180, True)
            text = clean(data, "text", 200000, True)
        with self.transaction(write=True) as db:
            existing = db.execute("SELECT id FROM resources WHERE project=? AND kind=? AND title=? AND url=? AND text=?",
                                  (project, kind, title, url, text)).fetchone()
            if existing:
                return dict(id=existing["id"])
            row = db.execute("INSERT INTO resources(project,kind,title,text,url,simulated,builtin,at) "
                             "VALUES (?,?,?,?,?,0,0,?)", (project, kind, title, text, url, timestamp()))
            return dict(id=row.lastrowid)

    def remove_source(self, data):
        number = identifier(data)
        with self.transaction(write=True) as db:
            changed = db.execute("DELETE FROM resources WHERE id=? AND builtin=0", (number,)).rowcount
            if not changed:
                raise InputError("仅可移除自行导入的资料。")
            return dict(id=number)

    def logs(self, data):
        number = identifier(data)
        revision = identifier(data, "revision")
        if data.get("tail") is True:
            value = log_snapshot()["logs"]
        elif "logs" in data:
            value = clean(data, "logs", 65536)
        else:
            raise InputError("请提供日志内容。")
        with self.transaction(write=True) as db:
            ticket = get_ticket(db, number, revision)
            if ticket["logs"] != value:
                db.execute("UPDATE tickets SET logs=?,revision=revision+1,status='open',resolution=NULL WHERE id=?",
                           (value, number))
                if ticket["status"] != "open":
                    db.execute("INSERT INTO checks(ticket,status,cause,fix,verification,note,at) "
                               "VALUES (?,'open','','','','日志已更新，重新排查。',?)", (number, timestamp()))
            return dict(id=number)

    def followup(self, data):
        number = identifier(data)
        revision = identifier(data, "revision")
        run_id = identifier(data, "run_id")
        answer = clean(data, "answer", 4000, True)
        with self.transaction(write=True) as db:
            ticket = get_ticket(db, number, revision)
            row = db.execute("SELECT report FROM diagnoses WHERE id=? AND ticket=? AND revision=?",
                             (run_id, number, revision)).fetchone()
            if not row:
                raise InputError("追问与当前工单版本不匹配，请重新诊断。", 409)
            questions = json.loads(row["report"]).get("questions")
            if not (isinstance(questions, list) and questions and
                    isinstance(questions[0], str) and questions[0].strip()):
                raise InputError("这次诊断没有可回答的追问，请重新诊断。", 409)
            # Store the actual question shown by this run, never client-supplied text.
            question = sources.redact(questions[0].strip())
            at = timestamp()
            db.execute("INSERT INTO followups(ticket,revision,run_id,question,answer,at) VALUES (?,?,?,?,?,?)",
                       (number, revision + 1, run_id, question, answer, at))
            db.execute("UPDATE tickets SET revision=revision+1,status='open',resolution=NULL WHERE id=?", (number,))
            if ticket["status"] != "open":
                db.execute("INSERT INTO checks(ticket,status,cause,fix,verification,note,at,run_id) "
                           "VALUES (?,'open','','','','收到新的现场补充，重新排查。',?,?)", (number, at, run_id))
            return dict(id=number, revision=revision + 1)

    def diagnose(self, data):
        number = identifier(data)
        mode = data.get("mode")
        if mode not in ("local", "model"):
            raise InputError("请选择诊断模式。")
        if mode == "model" and not model_client.config()["available"]:
            raise InputError("模型尚未配置，请启动模型服务或使用本地规则。")
        with self.transaction() as db:
            ticket = get_ticket(db, number, data.get("revision"))
            ticket["turns"] = get_turns(db, number)
            project = ticket["project"]
            resources = [source_record(r) for r in db.execute("SELECT * FROM resources WHERE project=? ORDER BY id DESC",
                                                               (project,))]
            cases = resolved_cases(db, project, number)
        report = diagnosis.run(ticket, resources, cases, mode)
        at = timestamp()
        with self.transaction(write=True) as db:
            # Reject stale results if logs, follow-ups or reviews changed during inference.
            get_ticket(db, number, ticket["revision"])
            row = db.execute("INSERT INTO diagnoses(ticket,revision,at,report) VALUES (?,?,?,?)",
                             (number, ticket["revision"], at, encode(report)))
            return dict(report, id=row.lastrowid, ticket=number, revision=ticket["revision"], at=at)

    def review(self, data):
        number = identifier(data)
        revision = identifier(data, "revision")
        status = data.get("status")
        if status not in STATUSES:
            raise InputError("请选择有效的处理状态。")
        fields = {key: clean(data, key, 4000, status == "resolved" and key != "note") for key in FIELDS}
        run_id = data.get("run_id")
        with self.transaction(write=True) as db:
            get_ticket(db, number, revision)
            if run_id is not None:
                identifier(data, "run_id")
                if not db.execute("SELECT 1 FROM diagnoses WHERE id=? AND ticket=? AND revision=?",
                                  (run_id, number, revision)).fetchone():
                    raise InputError("诊断记录与当前工单版本不匹配，请重新诊断或手动填写。", 409)
            db.execute("INSERT INTO checks(ticket,status,cause,fix,verification,note,at,run_id) "
                       "VALUES (?,?,?,?,?,?,?,?)", (number, status, *fields.values(), timestamp(), run_id))
            db.execute("UPDATE tickets SET status=?,resolution=?,revision=revision+1 WHERE id=?",
                       (status, encode(fields) if status == "resolved" else None, number))
            return dict(id=number)

