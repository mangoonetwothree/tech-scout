import asyncio
import ipaddress
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

from .config import get_settings


class ToolError(RuntimeError):
    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code, self.retryable = code, retryable


class _TextParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.hidden = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs):
        if tag in {"script", "style", "svg", "noscript"}:
            self.hidden += 1
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag: str):
        if tag in {"script", "style", "svg", "noscript"} and self.hidden:
            self.hidden -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str):
        text = " ".join(data.split())
        if text and not self.hidden:
            self.parts.append(text)
            if self._in_title:
                self.title += text


async def validate_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ToolError("TOOL_BLOCKED_URL", "仅允许公开 HTTP/HTTPS 地址")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise ToolError("TOOL_DNS_FAILED", "域名解析失败", True) from error
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise ToolError("TOOL_BLOCKED_URL", "禁止访问本机或内网地址")


async def _request(url: str, headers: dict[str, str] | None = None) -> httpx.Response:
    async with httpx.AsyncClient(timeout=httpx.Timeout(15, connect=5), follow_redirects=False) as client:
        for _ in range(4):
            await validate_public_url(url)
            response = await client.get(url, headers=headers)
            if response.status_code not in {301, 302, 303, 307, 308}:
                return response
            location = response.headers.get("location")
            if not location:
                break
            url = urljoin(url, location)
    raise ToolError("TOOL_REDIRECT_FAILED", "重定向次数过多")


async def search_web(query: str, count: int = 5) -> list[dict]:
    key = get_settings().brave_search_api_key
    if not key:
        raise ToolError("TOOL_NOT_CONFIGURED", "BRAVE_SEARCH_API_KEY 未配置")
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": query, "count": min(count, 10)},
            headers={"X-Subscription-Token": key, "Accept": "application/json"},
        )
    if response.status_code == 429:
        raise ToolError("TOOL_RATE_LIMITED", "搜索服务触发限流", True)
    if response.is_error:
        raise ToolError("TOOL_HTTP_ERROR", f"搜索服务返回 {response.status_code}", response.status_code >= 500)
    return [{"title": item.get("title", ""), "url": item.get("url", ""), "description": item.get("description", "")} for item in response.json().get("web", {}).get("results", [])]


async def fetch_page(url: str) -> dict:
    response = await _request(url, {"User-Agent": "TechScout/1.0 (+public research bot)"})
    if response.status_code == 429:
        raise ToolError("TOOL_RATE_LIMITED", "页面触发限流", True)
    if response.is_error:
        raise ToolError("TOOL_HTTP_ERROR", f"页面返回 {response.status_code}", response.status_code >= 500)
    content_type = response.headers.get("content-type", "")
    if "html" not in content_type and "text" not in content_type and "json" not in content_type:
        raise ToolError("TOOL_PARSE_FAILED", "页面不是可读取文本")
    parser = _TextParser()
    parser.feed(response.text[:2_000_000])
    text = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()
    return {"url": str(response.url), "title": parser.title or urlparse(url).netloc, "text": text[:30_000], "retrieved_at": response.headers.get("date")}


async def get_github_repo(owner: str, repo: str) -> dict:
    settings = get_settings()
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "TechScout/1.0"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    base = f"https://api.github.com/repos/{owner}/{repo}"
    async with httpx.AsyncClient(timeout=15, headers=headers) as client:
        repo_response, readme_response, releases_response, commits_response, issues_response = await asyncio.gather(
            client.get(base),
            client.get(f"{base}/readme", headers={**headers, "Accept": "application/vnd.github.raw+json"}),
            client.get(f"{base}/releases", params={"per_page": 3}),
            client.get(f"{base}/commits", params={"per_page": 3}),
            client.get(f"{base}/issues", params={"state": "open", "per_page": 3}),
        )
    if repo_response.status_code == 404:
        raise ToolError("TOOL_NO_RESULTS", "GitHub 仓库不存在")
    if repo_response.status_code == 403:
        raise ToolError("TOOL_RATE_LIMITED", "GitHub API 限流", True)
    repo_response.raise_for_status()
    data = repo_response.json()
    return {
        "url": data["html_url"], "title": data["full_name"], "description": data.get("description"),
        "stars": data.get("stargazers_count"), "forks": data.get("forks_count"),
        "license": (data.get("license") or {}).get("spdx_id"), "updated_at": data.get("updated_at"),
        "open_issues": data.get("open_issues_count"), "readme": readme_response.text[:20_000] if readme_response.is_success else "",
        "releases": [{"name": item.get("name") or item.get("tag_name"), "published_at": item.get("published_at")} for item in (releases_response.json() if releases_response.is_success else [])],
        "recent_commits": [{"sha": item.get("sha", "")[:7], "date": item.get("commit", {}).get("author", {}).get("date"), "message": item.get("commit", {}).get("message", "")[:200]} for item in (commits_response.json() if commits_response.is_success else [])],
        "issues": [{"title": item.get("title"), "state": item.get("state"), "updated_at": item.get("updated_at")} for item in (issues_response.json() if issues_response.is_success else []) if "pull_request" not in item],
    }


def github_repo_from_url(url: str) -> tuple[str, str] | None:
    match = re.match(r"https?://github\.com/([^/]+)/([^/#?]+)", url)
    return (match.group(1), match.group(2).removesuffix(".git")) if match else None
