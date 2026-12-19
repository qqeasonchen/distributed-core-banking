#!/usr/bin/env python3
"""外链可用性检查（非阻断，定期手工或定时运行）。

提取全部 Markdown 中的 http(s) 链接，去重后并发发起 HEAD 请求；
HEAD 返回 403/405/501 时退回 GET（只读响应头，不下载正文）。
默认只报告不阻断（退出码 0）；加 --strict 时存在失败链接返回 1。

用法：
    python3 scripts/check_external.py            # 报告
    python3 scripts/check_external.py --strict   # 有失败即非零退出
    python3 scripts/check_external.py --timeout 8 --workers 12
"""
from __future__ import annotations

import argparse
import concurrent.futures
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_PARTS = {".git", ".github", ".workbuddy", "scripts"}
URL_RE = re.compile(r"https?://[^\s<>()\"'\]，。；、）]+")
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def collect_urls() -> dict[str, list[str]]:
    """返回 {url: [出现位置, ...]}，位置格式为 相对路径:行号。"""
    found: dict[str, list[str]] = {}
    for p in sorted(ROOT.rglob("*.md")):
        rel = p.relative_to(ROOT)
        if any(part in SKIP_PARTS for part in rel.parts):
            continue
        for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            for m in URL_RE.finditer(line):
                url = m.group(0).rstrip(".,;:")
                found.setdefault(url, []).append(f"{rel}:{lineno}")
    return found


def encode_url(url: str) -> str:
    """将含中文 / 空格的 IRI 转为可发送的 ASCII URL（保留已有 % 转义）。"""
    return urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%")


def make_contexts() -> list[ssl.SSLContext]:
    """返回依次尝试的 SSL 上下文：严格 → 兼容老站（旧重协商/过期证书）。"""
    strict = ssl.create_default_context()
    if hasattr(ssl, "OP_LEGACY_SERVER_CONNECT"):
        strict.options |= ssl.OP_LEGACY_SERVER_CONNECT
    relaxed = ssl._create_unverified_context()  # noqa: SLF001 - 仅用于可达性探测
    if hasattr(ssl, "OP_LEGACY_SERVER_CONNECT"):
        relaxed.options |= ssl.OP_LEGACY_SERVER_CONNECT
    return [strict, relaxed]


def probe(url: str, timeout: float) -> tuple[str, str]:
    """返回 (状态, 说明)。状态：ok / blocked / fail。

    先 HEAD 再 GET；任何 HEAD 失败都会退回 GET（不少站点不支持 HEAD 或返回 404）。
    证书 / 重协商失败时用宽松上下文重试，能打开即视为可达（仅提示 TLS 需关注）。
    """
    last_error = ""
    safe_url = encode_url(url)
    tls_note = ""
    for ctx in make_contexts():
        for method in ("HEAD", "GET"):
            req = urllib.request.Request(
                safe_url,
                method=method,
                headers={
                    "User-Agent": UA,
                    "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    code = resp.getcode()
                    if 200 <= code < 400:
                        return "ok", f"HTTP {code}{tls_note}"
                    if code in (403, 412, 429, 503):
                        if method == "HEAD":
                            continue
                        return "blocked", f"HTTP {code}（站点限制自动访问）"
                    last_error = f"HTTP {code}"
                    if method == "HEAD":
                        continue
            except urllib.error.HTTPError as e:
                last_error = f"HTTP {e.code}"
                if method == "HEAD":
                    continue
                if e.code in (403, 412, 429):
                    return "blocked", f"HTTP {e.code}（站点限制自动访问）"
                if e.code in (520, 521, 522, 524):
                    return "blocked", f"HTTP {e.code}（站点防护 / 反爬，需人工复核）"
                if e.code >= 500:
                    continue  # 尝试宽松 TLS 再判一次
            except ssl.SSLCertVerificationError as e:
                last_error = f"{type(e).__name__}: {e}"
                if not tls_note:
                    tls_note = "（TLS 证书告警，已豁免）"
                break  # 当前上下文失败，换下一个上下文从 HEAD 重试
            except Exception as e:  # noqa: BLE001 - 网络错误类型较多，统一报告
                last_error = type(e).__name__ + (f": {e}" if str(e) else "")
    if last_error.startswith("RemoteDisconnected"):
        return "blocked", "连接被重置（可能为反爬）"
    return "fail", last_error or "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description="检查 Markdown 外链可用性")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    urls = collect_urls()
    print(f"external links: {len(urls)} (unique)")

    results: dict[str, tuple[str, str]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(probe, u, args.timeout): u for u in urls}
        for fut in concurrent.futures.as_completed(futures):
            u = futures[fut]
            try:
                results[u] = fut.result()
            except Exception as e:  # noqa: BLE001
                results[u] = ("fail", f"{type(e).__name__}: {e}")

    ok = [u for u, (s, _) in results.items() if s == "ok"]
    blocked = [u for u, (s, _) in results.items() if s == "blocked"]
    failed = [u for u, (s, _) in results.items() if s == "fail"]

    print(f"ok: {len(ok)}, blocked: {len(blocked)}, fail: {len(failed)}")
    if blocked:
        print("\n[blocked / 需人工抽查]")
        for u in sorted(blocked):
            print(f"  {u} — {results[u][1]}（见 {len(urls[u])} 处）")
    if failed:
        print("\n[fail / 疑似失效]")
        for u in sorted(failed):
            print(f"  {u} — {results[u][1]}")
            for pos in urls[u][:3]:
                print(f"    {pos}")

    return 1 if (failed and args.strict) else 0


if __name__ == "__main__":
    sys.exit(main())
