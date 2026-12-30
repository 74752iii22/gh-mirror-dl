"""GitHub Release 页面解析：输入 Release / 仓库地址，列出该版本的全部可下载文件。

解析顺序：
1. GitHub REST API（可配置 Token 提高配额；未认证限额 60 次/小时）；
2. 若 API 限流 / 不可用，自动回退到 GitHub 网页（releases/expanded_assets 片段），
   并同时并发尝试多个内置镜像节点（部分镜像可直接代理网页），保证国内网络也能解析；
3. 只依赖标准库，不引入额外依赖。
"""
from __future__ import annotations

import concurrent.futures
import html as html_lib
import json
import queue
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from . import __version__
from .mirrors import DEFAULT_MIRRORS, UA, build_mirror_url

API_BASE = "https://api.github.com"
_OWNER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,98}$")
_size_re = re.compile(r">\s*(\d+(?:\.\d+)?)\s*(Bytes?|B|KB|MB|GB|TB)\s*<", re.I)
_asset_href_re = re.compile(
    r'href="([^"]*?/releases/download/([^"/]+)/([^"/]+))"', re.I
)
_bold_re = re.compile(r'<span[^>]*class="[^"]*text-bold[^"]*"[^>]*>(.*?)</span>', re.S | re.I)
_tag_in_url_re = re.compile(r"/releases/tag/([^/?#\"'<>]+)")

# API 被限流后冷却，避免每次输入都先吃一次 403 再回退
_api_block_until = 0.0
_api_lock = threading.Lock()


class ReleaseError(Exception):
    """Release 解析失败（带用户可读中文原因）。"""


@dataclass
class Asset:
    name: str
    size: int = 0
    url: str = ""
    tag: str = ""

    @property
    def size_text(self) -> str:
        return format_size(self.size)


@dataclass
class ReleaseInfo:
    owner: str
    repo: str
    tag: str = ""
    title: str = ""
    assets: list[Asset] = field(default_factory=list)
    source: str = ""

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"

    @property
    def total_size(self) -> int:
        return sum(a.size for a in self.assets if a.size > 0)


def format_size(n: float) -> str:
    try:
        n = float(n or 0)
    except Exception:
        n = 0.0
    if n <= 0:
        return "大小未知"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n:.1f} TB"


def parse_size_text(text: str) -> int:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(Bytes?|B|KB|MB|GB|TB)", text or "", re.I)
    if not m:
        return 0
    val = float(m.group(1))
    unit = m.group(2).lower()
    mult = {
        "b": 1, "byte": 1, "bytes": 1,
        "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4,
    }.get(unit, 1)
    return int(val * mult)


# ---------------------------------------------------------------------- URL 识别

def parse_release_url(text: str) -> dict | None:
    """识别 GitHub Release / 仓库地址。

    返回 {"owner", "repo", "tag"}（tag 为空字符串代表 latest）或 None。
    直接指向文件的 /releases/download/... 链接返回 None（按普通文件下载处理）。
    """
    s = (text or "").strip().strip('"').strip("'").strip()
    if not s:
        return None
    low = s.lower()
    if low.startswith(("magnet:", "ed2k://", "thunder://", "ftp://", "ftps://", "sftp://")):
        return None
    if s.startswith("github.com/") or s.startswith("www.github.com/"):
        s = "https://" + s
    if "://" not in s:
        return None
    try:
        p = urllib.parse.urlparse(s)
    except Exception:
        return None
    host = (p.hostname or "").lower()
    if host not in ("github.com", "www.github.com"):
        return None
    segs = [urllib.parse.unquote(x) for x in p.path.split("/") if x]
    if len(segs) < 2:
        return None
    owner, repo = segs[0], segs[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not _OWNER_RE.match(owner) or not _OWNER_RE.match(repo):
        return None
    rest = segs[2:]
    if not rest:
        return {"owner": owner, "repo": repo, "tag": ""}
    if rest[0].lower() != "releases":
        return None
    if len(rest) == 1:
        return {"owner": owner, "repo": repo, "tag": ""}
    sub = rest[1].lower()
    if sub == "tag" and len(rest) >= 3:
        return {"owner": owner, "repo": repo, "tag": rest[2]}
    if sub == "latest":
        return {"owner": owner, "repo": repo, "tag": ""}
    if sub == "download":
        return None
    return None


def make_asset_url(owner: str, repo: str, tag: str, name: str) -> str:
    return (
        f"https://github.com/{owner}/{repo}/releases/download/"
        f"{urllib.parse.quote(tag, safe='')}/{urllib.parse.quote(name, safe='')}"
    )


def is_release_listing(text: str) -> bool:
    return parse_release_url(text) is not None


# ---------------------------------------------------------------------- HTTP 工具

def _request(url: str, headers: dict | None = None, timeout: float = 8.0):
    hdrs = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", None)
        if isinstance(reason, (ssl.SSLCertVerificationError, ssl.SSLError)):
            ctx = ssl._create_unverified_context()
            return urllib.request.urlopen(req, timeout=timeout, context=ctx)
        raise


def _html_candidates(url: str) -> list[str]:
    cands = [url]
    seen = {url}
    picked = 0
    for m in DEFAULT_MIRRORS:
        tpl = (m.get("template") or "").strip()
        if not tpl or "{url}" not in tpl or not m.get("enabled", True):
            continue
        c = build_mirror_url(tpl, url)
        if c not in seen:
            seen.add(c)
            cands.append(c)
            picked += 1
        if picked >= 6:
            break
    return cands


def _fetch_html(url: str, markers: tuple[str, ...] = (), timeout: float = 7.0,
                overall: float = 9.5) -> tuple[str, str]:
    """并发请求直连与多个镜像，返回最先成功且包含标记的 (html, final_url)。"""
    cands = _html_candidates(url)
    q: "queue.Queue[tuple]" = queue.Queue()

    def worker(u: str):
        try:
            r = _request(u, {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}, timeout=timeout)
            try:
                raw = r.read(6 * 1024 * 1024)
                final = r.geturl() or u
                code = getattr(r, "status", None) or 200
            finally:
                try:
                    r.close()
                except Exception:
                    pass
            text = raw.decode("utf-8", "replace")
            if code != 200 or len(text) < 32:
                q.put((False, f"HTTP {code}", u, ""))
                return
            if markers and not any((mk in text) or (mk in final) for mk in markers):
                q.put((False, "返回内容不是预期的 Release 页面", u, ""))
                return
            q.put((True, text, final, u))
        except Exception as e:  # noqa: BLE001
            q.put((False, _short_err(e), u, ""))

    for u in cands:
        threading.Thread(target=worker, args=(u,), daemon=True).start()
    deadline = time.time() + overall
    last_err = "网络请求失败"
    seen_404 = False
    while time.time() < deadline:
        try:
            ok, data, final, _u = q.get(timeout=max(0.05, deadline - time.time()))
        except queue.Empty:
            break
        if ok:
            return data, final
        last_err = data
        if data == "HTTP 404":
            seen_404 = True
    if seen_404:
        raise ReleaseError("未找到该 Release 或附件文件（HTTP 404）")
    raise ReleaseError(f"无法获取 Release 信息（{last_err}），请检查网络或稍后重试")


def _short_err(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError):
        return f"HTTP {e.code}"
    if isinstance(e, urllib.error.URLError):
        r = getattr(e, "reason", None)
        return str(r or e)
    if isinstance(e, TimeoutError) or "timed out" in str(e).lower():
        return "连接超时"
    return str(e) or e.__class__.__name__


# ---------------------------------------------------------------------- API 解析

def _api_fetch_release(owner: str, repo: str, tag: str, token: str, timeout: float = 5.0) -> ReleaseInfo | None:
    """返回 ReleaseInfo；API 不可用/限流返回 None 走网页回退；确定不存在抛出 ReleaseError。"""
    global _api_block_until
    tok = (token or "").strip()
    with _api_lock:
        if not tok and time.time() < _api_block_until:
            return None
    if tag:
        url = f"{API_BASE}/repos/{owner}/{repo}/releases/tags/{urllib.parse.quote(tag, safe='')}"
    else:
        url = f"{API_BASE}/repos/{owner}/{repo}/releases/latest"
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    def call(hdrs: dict):
        return _request(url, hdrs, timeout=timeout)

    try:
        try:
            r = call(headers)
        except urllib.error.HTTPError as e:
            if e.code == 401 and tok:
                # Token 无效时退回匿名请求
                h2 = dict(headers)
                h2.pop("Authorization", None)
                r = call(h2)
            else:
                raise
        with r:
            raw = r.read(4 * 1024 * 1024)
        data = json.loads(raw.decode("utf-8", "replace"))
        if not isinstance(data, dict):
            return None
        real_tag = str(data.get("tag_name") or tag or "")
        title = str(data.get("name") or real_tag)
        assets: list[Asset] = []
        for a in data.get("assets") or []:
            if not isinstance(a, dict):
                continue
            name = str(a.get("name") or "").strip()
            if not name:
                continue
            dl = str(a.get("browser_download_url") or "") or make_asset_url(owner, repo, real_tag, name)
            assets.append(Asset(name=name, size=int(a.get("size") or 0), url=dl, tag=real_tag))
        return ReleaseInfo(owner=owner, repo=repo, tag=real_tag, title=title, assets=assets, source="api")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            if tag:
                raise ReleaseError(f"未找到 Release：{owner}/{repo} @ {tag}") from e
            raise ReleaseError(f"{owner}/{repo} 还没有发布 Release") from e
        if e.code in (403, 429):
            with _api_lock:
                if not tok:
                    _api_block_until = time.time() + 600
            return None
        if e.code == 401:
            with _api_lock:
                if not tok:
                    _api_block_until = time.time() + 600
            return None
        return None
    except Exception:
        return None


# ---------------------------------------------------------------------- 网页解析

def parse_expanded_assets(text: str, owner: str, repo: str, tag: str) -> list[Asset]:
    """解析 GitHub releases/expanded_assets 片段 HTML。"""
    s = text or ""
    matches = list(_asset_href_re.finditer(s))
    out: list[Asset] = []
    seen: set[str] = set()
    for i, m in enumerate(matches):
        href = html_lib.unescape(m.group(1))
        href_tag = html_lib.unescape(m.group(2))
        name = html_lib.unescape(m.group(3)).strip()
        block_start = m.end()
        block_end = matches[i + 1].start() if i + 1 < len(matches) else min(len(s), block_start + 3500)
        block = s[block_start:block_end]
        bm = _bold_re.search(block)
        if bm:
            nm = re.sub(r"<[^>]+>", "", bm.group(1))
            nm = html_lib.unescape(nm).strip()
            if nm:
                name = nm
        if not name:
            name = urllib.parse.unquote(href.rsplit("/", 1)[-1])
        if name in seen:
            continue
        seen.add(name)
        sm = _size_re.search(block)
        size = parse_size_text(sm.group(0)) if sm else 0
        canonical_tag = tag or href_tag
        url = make_asset_url(owner, repo, canonical_tag, name)
        out.append(Asset(name=name, size=size, url=url, tag=canonical_tag))
    return out


def _html_fetch_release(owner: str, repo: str, tag: str, timeout: float = 7.0) -> ReleaseInfo:
    real_tag = (tag or "").strip()
    if not real_tag:
        latest_url = f"https://github.com/{owner}/{repo}/releases/latest"
        body, final = _fetch_html(latest_url, markers=("releases/tag/",), timeout=timeout)
        m = _tag_in_url_re.search(final or "") or _tag_in_url_re.search(body or "")
        if not m:
            raise ReleaseError(f"{owner}/{repo} 还没有发布 Release")
        real_tag = urllib.parse.unquote(m.group(1))
    exp_url = (
        f"https://github.com/{owner}/{repo}/releases/expanded_assets/"
        f"{urllib.parse.quote(real_tag, safe='')}"
    )
    body, _final = _fetch_html(exp_url, markers=("releases/download/", "/releases/download/"), timeout=timeout)
    assets = parse_expanded_assets(body, owner, repo, real_tag)
    return ReleaseInfo(owner=owner, repo=repo, tag=real_tag, title=real_tag, assets=assets, source="html")


# ---------------------------------------------------------------------- 对外入口

def fetch_release(info: dict, token: str = "", timeout: float = 7.0) -> ReleaseInfo:
    """根据 parse_release_url 的结果获取 Release 信息与文件列表。"""
    owner = str(info.get("owner") or "")
    repo = str(info.get("repo") or "")
    tag = str(info.get("tag") or "")
    if not owner or not repo:
        raise ReleaseError("无效的 GitHub 仓库地址")
    api_res: ReleaseInfo | None = None
    try:
        api_res = _api_fetch_release(owner, repo, tag, token, timeout=min(5.0, timeout))
    except ReleaseError:
        raise
    if api_res is not None and (api_res.assets or api_res.tag):
        if not api_res.tag:
            api_res.tag = tag
        return api_res
    try:
        html_res = _html_fetch_release(owner, repo, tag, timeout=timeout)
    except ReleaseError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ReleaseError(f"解析失败：{_short_err(e)}") from e
    if not html_res.assets:
        raise ReleaseError(f"{owner}/{repo} {html_res.tag} 没有可下载的附件文件")
    return html_res
