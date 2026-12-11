"""Local Issue Desk HTTP service. Run python server.py --open."""
import argparse
import json
import os
import re
import sqlite3
import sys
import webbrowser
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import engine
import model_client
import support
import triage


ROOT = Path(__file__).resolve().parent
MAX_PAYLOAD = 2 * 1024 * 1024
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/support.js": ("support.js", "text/javascript; charset=utf-8"),
    "/support.css": ("support.css", "text/css; charset=utf-8"),
}


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def field(data, key, limit, required=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit or "\x00" in value:
        raise Problem(f"请检查 {key}，长度上限为 {limit} 个字符。")
    value = value.strip()
    if required and not value:
        raise Problem("请填写标题。" if key == "title" else "请填写所需内容。")
    return value


def github_issue(repo, number):
    request = Request(
        f"https://api.github.com/repos/{repo}/issues/{number}",
        headers={"User-Agent": "IssueDesk-demo", "Accept": "application/vnd.github+json"},
    )
    try:
        with urlopen(request, timeout=12) as response:
            item = json.load(response)
        if "pull_request" in item:
            raise Problem("链接指向 Pull Request，请使用 Issue 链接。")
        if item["number"] != number:
            raise Problem("该 Issue 已转移，请检查链接。")
        return dict(id=number, title=item["title"], body=item.get("body") or "",
                    created=item["created_at"], url=f"https://github.com/{repo}/issues/{number}",
                    queue=True)
    except HTTPError as exc:
        if exc.code == 404:
            raise Problem("未找到公开 Issue，请检查链接。", 404) from exc
        if exc.code in (403, 429):
            raise Problem("GitHub 暂时限制访问，请稍后重试或手动粘贴内容。", 429) from exc
        raise Problem(f"GitHub 返回 HTTP {exc.code}，请稍后重试。", 502) from exc
    except (URLError, OSError, KeyError, ValueError) as exc:
        raise Problem("暂时无法读取 GitHub，请检查网络或手动粘贴内容。", 502) from exc


class Desk:
    def __init__(self, seed, database):
        self.repo = seed["repo"]
        self.seed = {item["id"]: item for item in seed["issues"]}
        self.pairs = seed["pairs"]
        self.report = None
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS inbox (
                    id INTEGER PRIMARY KEY, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reviews (
                    seq INTEGER PRIMARY KEY, id INTEGER NOT NULL,
                    decision TEXT NOT NULL, target INTEGER,
                    note TEXT NOT NULL, draft TEXT NOT NULL, at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS agent_runs (
                    run_id INTEGER PRIMARY KEY, issue_id INTEGER NOT NULL,
                    at TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS runs_by_issue ON agent_runs(issue_id, run_id);
                CREATE TABLE IF NOT EXISTS review_runs (
                    seq INTEGER PRIMARY KEY REFERENCES reviews(seq),
                    run_id INTEGER NOT NULL REFERENCES agent_runs(run_id)
                );
            """)
        self.support = support.Support(self.connect)

    def connect(self):
        db = sqlite3.connect(self.database)
        db.row_factory = sqlite3.Row
        return db

    def issues(self, db):
        items = {row["id"]: json.loads(row["payload"]) for row in
                 db.execute("SELECT * FROM inbox ORDER BY rowid")}
        for key, issue in self.seed.items():
            items.setdefault(key, issue)
        return items

    def state(self):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            issues = list(self.issues(db).values())
            reviews = [dict(row) for row in db.execute(
                "SELECT id,decision,target,note,draft,at,run_id FROM reviews "
                "LEFT JOIN review_runs USING(seq) ORDER BY seq DESC")]
        return dict(repo=self.repo, issues=issues, reviews=reviews, pairsCount=len(self.pairs))

    def detail(self, number):
        with closing(self.connect()) as db:
            issues = self.issues(db)
            row = db.execute("SELECT * FROM agent_runs WHERE issue_id=? ORDER BY run_id DESC LIMIT 1",
                             (number,)).fetchone()
        if number not in issues:
            raise Problem("没有找到该 Issue。", 404)
        item = issues[number]
        agent = dict(model_client.config(), run=self.unpack(row) if row else None)
        return dict(matches=engine.rank(item, list(issues.values())), analysis=engine.analyze(item), agent=agent)

    @staticmethod
    def unpack(row):
        return dict(json.loads(row["payload"]), run_id=row["run_id"], issue_id=row["issue_id"], at=row["at"])

    def get_run(self, run_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM agent_runs WHERE run_id=?", (run_id,)).fetchone()
        if not row:
            raise Problem("未找到本次运行。", 404)
        return self.unpack(row)

    def run_agent(self, data):
        number, mode = data.get("id"), data.get("mode")
        if type(number) is not int or mode not in ("local", "model"):
            raise Problem("请选择问题和运行方式。")
        if mode == "model" and not model_client.config()["available"]:
            raise Problem("请先配置模型服务，或选择本地规则。")
        with closing(self.connect()) as db:
            issues = self.issues(db)
        if not issues.get(number, {}).get("queue"):
            raise Problem("请选择队列中的问题。")
        # Network inference never holds a database write transaction.
        result = triage.run(issues[number], issues, mode)
        with closing(self.connect()) as db, db:
            row = db.execute("INSERT INTO agent_runs(issue_id,at,payload) VALUES (?,?,?)",
                             (number, now(), json.dumps(result, ensure_ascii=False)))
            run_id = row.lastrowid
        return self.get_run(run_id)

    def evaluate(self):
        # Keep the replay corpus fixed when new tickets arrive or reviewers change decisions.
        if self.report is None:
            report = engine.evaluate(list(self.seed.values()), self.pairs)
            snapshot = ROOT / "data" / "github.json"
            if snapshot.exists() and self.repo == "scikit-learn/scikit-learn":
                external = json.loads(snapshot.read_text(encoding="utf8"))
                for row in report["rows"]:
                    row["github"] = external.get(str(row["query"]))
            self.report = report
        return self.report

    def add(self, data):
        title = field(data, "title", 512, required=True)
        body = field(data, "body", 65536)
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            smallest = db.execute("SELECT MIN(id) FROM inbox").fetchone()[0] or 0
            number = min(smallest, min(self.seed, default=0), 0) - 1
            item = dict(id=number, title=title, body=body, created=now(), url="", queue=True)
            db.execute("INSERT INTO inbox VALUES (?,?)", (number, json.dumps(item)))
        return {"id": number}

    def import_issue(self, data):
        url = field(data, "url", 500)
        match = re.fullmatch(
            r"https://github\.com/" + re.escape(self.repo) + r"/issues/([1-9][0-9]{0,11})/?(?:[#?].*)?",
            url, flags=re.I)
        if not match:
            raise Problem(f"请输入 https://github.com/{self.repo}/issues/编号 格式的链接。")
        number = int(match[1])
        with closing(self.connect()) as db:
            if db.execute("SELECT 1 FROM inbox WHERE id=?", (number,)).fetchone():
                return {"id": number}
        if number in self.seed:
            item = dict(self.seed[number], queue=True)
        else:
            item = github_issue(self.repo, number)
        with closing(self.connect()) as db, db:
            db.execute("INSERT OR IGNORE INTO inbox VALUES (?,?)", (number, json.dumps(item)))
        return {"id": number}

    def review(self, data):
        number = data.get("id")
        decision = data.get("decision")
        if decision not in ("duplicate", "needs_info", "escalate", "reopen"):
            raise Problem("请选择处理方式。")
        note = field(data, "note", 8192)
        draft = field(data, "draft", 65536)
        target = data.get("target") if decision == "duplicate" else None
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            issues = self.issues(db)
            if type(number) is not int or not issues.get(number, {}).get("queue"):
                raise Problem("请选择队列中的 Issue。")
            if decision == "duplicate" and (
                type(target) is not int or target not in issues or target == number
                or issues[target]["created"] >= issues[number]["created"]
            ):
                raise Problem("请为重复问题选择关联的另一条 Issue。")
            run_id = data.get("run_id")
            if run_id is not None and (type(run_id) is not int or not db.execute(
                    "SELECT 1 FROM agent_runs WHERE run_id=? AND issue_id=?", (run_id, number)).fetchone()):
                raise Problem("运行记录与当前问题不匹配。")
            review = db.execute(
                "INSERT INTO reviews(id,decision,target,note,draft,at) VALUES (?,?,?,?,?,?)",
                (number, decision, target, note, draft, now()))
            if run_id is not None:
                db.execute("INSERT INTO review_runs(seq,run_id) VALUES (?,?)", (review.lastrowid, run_id))
        return {"id": number}


class Handler(BaseHTTPRequestHandler):
    def send_bytes(self, data, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_json(self, data, status=200):
        self.send_bytes(json.dumps(data).encode(), "application/json; charset=utf-8", status)

    def payload(self):
        if self.headers.get_content_type() != "application/json":
            raise Problem("请提交 JSON 数据。", 415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_PAYLOAD:
                raise Problem("请求为空或超过 2 MB。", 413)
            data = json.loads(self.rfile.read(length).decode("utf-8-sig"))
        except (ValueError, RecursionError) as exc:
            raise Problem("无法读取 JSON 数据。") from exc
        if not isinstance(data, dict):
            raise Problem("请提交 JSON 对象。")
        return data

    def dispatch(self):
        host = self.headers.get("Host", "").lower()
        port = self.server.server_port
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            raise Problem("请用本机地址打开工作台。", 403)
        if self.headers.get("Origin", "http://" + host) != "http://" + host:
            raise Problem("请从当前工作台提交。", 403)
        if self.headers.get("Sec-Fetch-Site") == "cross-site" and self.command == "POST":
            raise Problem("请从当前工作台提交。", 403)
        url = urlsplit(self.path)
        path = url.path
        desk = self.server.desk
        if self.command == "POST":
            actions = {"/api/issue": desk.add, "/api/review": desk.review, "/api/import": desk.import_issue,
                       "/api/agent": desk.run_agent,
                       "/api/support/project": desk.support.project,
                       "/api/support/ticket": desk.support.ticket,
                       "/api/support/source": desk.support.source,
                       "/api/support/source/remove": desk.support.remove_source,
                       "/api/support/logs": desk.support.logs,
                       "/api/support/followup": desk.support.followup,
                       "/api/support/diagnose": desk.support.diagnose,
                       "/api/support/review": desk.support.review}
            if path not in actions:
                raise Problem("未知接口。", 404)
            return self.send_json(actions[path](self.payload()))
        if path in STATIC:
            name, mime = STATIC[path]
            file = ROOT / "web" / name
            if file.is_file():
                return self.send_bytes(file.read_bytes(), mime)
        if path == "/api/support":
            return self.send_json(desk.support.state())
        if path == "/api/support/config":
            return self.send_json(dict(model=model_client.config(), log=support.log_config_id(), followup=True))
        if path == "/api/support/tail":
            return self.send_json(support.log_snapshot())
        if path == "/api/support/detail":
            raw = parse_qs(url.query).get("id", [""])[0]
            if not re.fullmatch(r"[1-9][0-9]{0,17}", raw):
                raise Problem("请提供有效的工单编号。")
            return self.send_json(desk.support.detail(int(raw)))
        if path == "/api/state":
            return self.send_json(desk.state())
        if path in ("/api/issue", "/api/run"):
            raw = parse_qs(url.query).get("id", [""])[0]
            if not re.fullmatch(r"-?[0-9]{1,18}", raw):
                raise Problem("请提供有效的 Issue 编号。")
            return self.send_json(desk.get_run(int(raw)) if path == "/api/run" else desk.detail(int(raw)))
        if path == "/api/eval":
            return self.send_json(desk.evaluate())
        if path == "/api/replays":
            reports = {}
            for mode in ("local", "model", "baseline"):
                report = ROOT / "reports" / (mode + ".json")
                reports[mode] = json.loads(report.read_text(encoding="utf8")) if report.is_file() else None
            return self.send_json(reports)
        raise Problem("没有找到该页面。", 404)

    def handle_request(self):
        try:
            self.dispatch()
        except (Problem, support.InputError) as exc:
            self.send_json({"error": str(exc)}, exc.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            self.send_json({"error": "处理失败，请查看本地服务日志。"}, 500)

    do_GET = do_HEAD = do_POST = handle_request


class LocalServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR can let a second process bind an active listener.
    allow_reuse_address = os.name != "nt"


def serve(port, desk):
    server = LocalServer(("127.0.0.1", port), Handler)
    server.desk = desk
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8775)
    parser.add_argument("--open", action="store_true", help="Open the local page in your browser")
    args = parser.parse_args()
    seed = json.loads((ROOT / "data" / "seed.json").read_text(encoding="utf-8-sig"))
    database = os.getenv("ISSUE_DESK_DB") or ROOT / "runtime" / "desk.sqlite"
    desk = Desk(seed, database)
    try:
        server = serve(args.port, desk)
    except OSError as exc:
        # Double-clicking the launcher again should reopen the running demo.
        if args.open:
            url = f"http://127.0.0.1:{args.port}/"
            try:
                with urlopen(url + "api/support/config", timeout=1) as response:
                    config = json.load(response)
                    if config.get("followup") and config.get("log") == support.log_config_id() and "model" in config:
                        webbrowser.open(url)
                        return
            except (OSError, ValueError, AttributeError):
                pass
        sys.exit(f"无法启动本地服务。请尝试 python server.py --port 8776 --open\n{exc}")
    with server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Issue Desk  {url}  (Ctrl+C to stop)", flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
