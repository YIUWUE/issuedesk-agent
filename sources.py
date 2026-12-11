"""Read-only support evidence from pinned public GitHub files and a configured log."""
import base64
import binascii
import json
import os
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import quote, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


MAX_CHARS = 200_000
TAIL_CHARS = 65_536
MASK = "[已脱敏]"
_COOKIE = re.compile(
    r"""(?ix)
    (?P<prefix>\b(?:set-cookie|cookie)["']?[ \t]*[:=][ \t]*)
    (?:(?P<quoted>"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*')(?=[ \t]*[,}])|[^\r\n]*)
    """
)
_CREDENTIAL = re.compile(
    r"""(?ix)
    (?P<prefix>
        (?<![\w-])(?:[\w-]+[_-])?
        (?:api[_-]?key|access[_-]?key(?:[_-]?id)?|secret(?:[_-]?key)?|clientsecret|
           password|passwd|pwd|(?:access|refresh|id)?token|authorization|signature|credential)
        ["']?[ \t]*[:=][ \t]*(?:(?:bearer|basic|token)[ \t]+)?
    )
    (?P<value>\[已脱敏\]|"(?:\\.|[^"\\\r\n])*"|'(?:\\.|[^'\\\r\n])*'|[^\s,;&}\]]+)
    """
)
_AUTH = re.compile(r"(?i)\b(bearer|basic|token)[ \t]+[a-z0-9._~+/=-]{8,}")
_RAW_KEY = re.compile(
    r"\b(?:sk-[\w-]{10,}|gh[pousr]_\w{10,}|github_pat_\w{10,}|AKIA[A-Z0-9]{16}"
    r"|glpat-[\w-]{10,}|xox[baprs]-[\w-]{10,}|eyJ[\w-]+\.[\w-]+\.[\w-]+)"
)
_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)", re.S
)
_URL_AUTH = re.compile(r"(?i)([a-z][a-z0-9+.-]*://)[^/\s@]+:[^/\s@]*@")
_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")


def redact(text):
    """Mask common log credentials while preserving field names and error codes."""
    # Preserve line numbers when slicing GitHub files or citing log lines.
    text = _PRIVATE_KEY.sub(lambda m: re.sub(r"[^\r\n]+", MASK, m[0]), text)
    text = _COOKIE.sub(lambda m: m["prefix"] + ('"' + MASK + '"' if m["quoted"] else MASK), text)
    text = _URL_AUTH.sub(r"\1" + MASK + "@", text)
    text = _CREDENTIAL.sub(lambda m: m["prefix"] + MASK, text)
    text = _AUTH.sub(lambda m: m[1] + " " + MASK, text)
    return _EMAIL.sub(MASK, _RAW_KEY.sub(MASK, text))


def chunks(text):
    """Return contiguous, non-overlapping excerpts, preferring whole lines."""
    result = []
    start = 0
    while start < len(text):
        end = min(start + 900, len(text))
        if end < len(text):
            newline = text.rfind("\n", start, end)
            if newline >= start:
                end = newline + 1
        excerpt = text[start:end].strip()
        if excerpt:
            result.append(excerpt)
        start = end
    return result


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _fetch(path, accept, limit):
    request = Request("https://api.github.com/repos/" + path,
                      headers={"Accept": accept, "User-Agent": "IssueDesk-support"})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=15) as response:
            payload = response.read(limit + 1)
    except HTTPError as exc:
        exc.close()
        if exc.code in (403, 429):
            raise ValueError("GitHub 限制访问，请稍后再试或粘贴文件内容。") from None
        raise ValueError("GitHub 文件或版本不可访问，请核对公开仓库链接。") from None
    except OSError:
        raise ValueError("无法连接 GitHub，请稍后再试或粘贴文件内容。") from None
    if len(payload) > limit:
        raise ValueError("文件过大，请改为粘贴相关片段。")
    return payload


def _parse_blob(link):
    error = "请输入公开 GitHub 文件链接，格式为 https://github.com/组织/仓库/blob/版本/路径。"
    if not isinstance(link, str) or len(link) > 2048 or any(c.isspace() for c in link):
        raise ValueError(error)
    try:
        url = urlsplit(link)
        parts = [unquote(p, errors="strict") for p in url.path.split("/")[1:]]
    except ValueError:
        raise ValueError(error) from None
    if (url.scheme != "https" or url.netloc.lower() != "github.com" or url.query not in ("", "plain=1")
            or len(parts) < 5 or parts[2] != "blob"
            or not all(re.fullmatch(r"[\w.-]+", p, re.ASCII) for p in parts[:2])
            or any(not p or p in (".", "..") or "/" in p or "\\" in p or not p.isprintable() for p in parts)):
        raise ValueError(error)
    span = None
    if url.fragment:
        match = re.fullmatch(r"L([1-9]\d{0,8})(?:-L([1-9]\d{0,8}))?", url.fragment)
        if not match:
            raise ValueError("行号格式应为 #L12 或 #L12-L34。")
        span = int(match[1]), int(match[2] or match[1])
    return "/".join(parts[:2]), parts[3], "/".join(parts[4:]), span


def github_file(url):
    """Resolve the public ref once, then read and cite the same immutable revision."""
    repo, ref, path, span = _parse_blob(url)
    if not re.fullmatch("[0-9a-fA-F]{40}", ref):
        raw = _fetch(f"{repo}/commits/{quote(ref)}", "application/vnd.github.sha", 1024)
        ref = raw.decode("ascii", errors="replace").strip()
        if not re.fullmatch("[0-9a-fA-F]{40}", ref):
            raise ValueError("无法确认 GitHub 提交版本，请使用带完整提交哈希的文件链接。")
    encoded = quote(path)
    raw = _fetch(f"{repo}/contents/{encoded}?ref={ref}", "application/vnd.github+json", 1_300_000)
    try:
        item = json.loads(raw)
        if (item.get("type") != "file" or item.get("encoding") != "base64"
                or item.get("path") != path or item.get("submodule_git_url")):
            raise ValueError
        content = base64.b64decode("".join(item["content"].split()), validate=True).decode("utf-8-sig")
    except (AttributeError, TypeError, KeyError, ValueError, binascii.Error):
        raise ValueError("请选择单个 UTF-8 文本文件，较大的文件可粘贴片段。") from None
    if "\x00" in content:
        raise ValueError("请选择文本文件。")
    source = f"https://github.com/{repo}/blob/{ref}/{encoded}"
    # Mask before extracting a range, including private key blocks spanning lines.
    content = redact(content)
    if span:
        first, last = span
        lines = content.splitlines()
        if first > last or last > len(lines):
            raise ValueError("行号范围超出文件内容，请核对链接。")
        content = "\n".join(lines[first - 1:last])
        source += f"#L{first}" + (f"-L{last}" if first != last else "")
    if not content.strip() or len(content) > MAX_CHARS:
        raise ValueError("请选择非空文件或不超过 20 万字符的行号范围。")
    return dict(title=path, text=content, url=source, repo=repo)


def tail_log():
    """Read the current tail on each request, including after file rotation."""
    configured = os.getenv("ISSUEDESK_LOG_FILE", "").strip()
    if not configured:
        raise ValueError("请在启动服务前设置 ISSUEDESK_LOG_FILE，指向需要读取的 UTF-8 日志。")
    path = Path(configured)
    try:
        if not path.is_file():
            raise OSError
        with path.open("rb") as stream:
            length = stream.seek(0, os.SEEK_END)
            start = max(0, length - 4 * TAIL_CHARS)
            stream.seek(start)
            raw = stream.read(4 * TAIL_CHARS)
    except (OSError, ValueError):
        raise ValueError("无法读取已配置的日志，请检查文件及读取权限。") from None
    if start:
        # A partial first line may lack the credential field that precedes its value.
        raw = raw.partition(b"\n")[2]
        if not raw:
            raise ValueError("日志尾部没有完整行，请粘贴脱敏后的相关片段。")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("请使用 UTF-8 编码的日志。") from None
    if not text.strip() or "\x00" in text:
        raise ValueError("日志为空或不是文本，请检查配置。")
    if start:
        # If the bounded read began inside a PEM block, discard its remaining payload.
        end = re.search(r"-----END [A-Z0-9 ]*PRIVATE KEY-----", text)
        if end and "-----BEGIN " not in text[:end.start()]:
            text = MASK + text[end.end():]
    return redact(text)[-TAIL_CHARS:]
