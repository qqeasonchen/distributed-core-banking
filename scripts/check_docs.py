#!/usr/bin/env python3
"""文档一致性校验：内部链接与锚点、Markdown 表格、README 索引、旧术语残留。

用法：python3 scripts/check_docs.py
无第三方依赖；有错误时退出码为 1。
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+)\)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
SKIP_PARTS = {".git", ".github", ".workbuddy", "scripts"}
LEGACY_TERM = "分布式核心银行"
LEGACY_ALLOW_TITLES = (
    "《分布式核心银行系统的测试研究与实践》",
    "分布式核心银行系统的测试研究与实践",  # 论文原题（链接文字未加书名号）
)


def iter_lines(text: str):
    """跳过 ``` 围栏代码块后逐行输出。"""
    in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield line


def text_without_code(text: str) -> str:
    """去掉围栏代码块，保留行号结构。"""
    return "\n".join(iter_lines(text))


def slugify(text: str) -> str:
    """近似 GitHub 标题锚点：小写、空格转连字符，去掉标点/符号。"""
    out = []
    for ch in text.strip().lower():
        if ch in (" ", "\t"):
            out.append("-")
        elif ch in ("-", "_") or ch.isalnum():
            out.append(ch)
    return "".join(out)


def anchors_for(text: str) -> set[str]:
    counts: dict[str, int] = {}
    anchors: set[str] = set()
    for line in iter_lines(text):
        m = HEADING_RE.match(line)
        if not m:
            continue
        base = slugify(m.group(2))
        n = counts.get(base, 0)
        counts[base] = n + 1
        anchors.add(base if n == 0 else f"{base}-{n}")
    return anchors


def count_pipes(line: str) -> int:
    """统计表格分隔线，忽略行内代码与转义竖线。"""
    line = re.sub(r"`[^`]*`", "", line)
    line = line.replace(r"\|", "")
    return line.count("|")


def iter_md(root: Path):
    files = []
    for p in root.rglob("*.md"):
        rel_parts = p.relative_to(root).parts
        if any(part in SKIP_PARTS for part in rel_parts):
            continue
        files.append(p)
    return sorted(files)


def main() -> int:
    files = iter_md(ROOT)
    errors: list[str] = []
    anchor_cache: dict[Path, set[str]] = {}
    texts: dict[Path, str] = {}

    for f in files:
        texts[f] = f.read_text(encoding="utf-8")
        anchor_cache[f] = anchors_for(texts[f])

    internal_links = 0
    anchor_links = 0

    for f in files:
        rel = f.relative_to(ROOT)
        text = texts[f]
        clean = text_without_code(text)

        for lineno, line in enumerate(clean.splitlines(), 1):
            line_wo_code = re.sub(r"`[^`]*`", "", line)
            for m in LINK_RE.finditer(line_wo_code):
                target = m.group(2).strip()
                if target.startswith("<") and target.endswith(">"):
                    target = target[1:-1]
                if not target or target.startswith(("http://", "https://", "mailto:", "tel:", "#")):
                    # 纯锚点也校验（见下方分支）
                    if not target.startswith("#"):
                        continue
                internal_links += 1
                path_part, _, frag = target.partition("#")
                path_part = path_part.split("?")[0]
                if path_part:
                    target_path = (f.parent / path_part).resolve()
                    try:
                        target_path.relative_to(ROOT)
                    except ValueError:
                        errors.append(f"{rel}:{lineno} 链接指向仓库外: {target}")
                        continue
                    if not target_path.exists():
                        errors.append(f"{rel}:{lineno} 断链: {target}")
                        continue
                else:
                    target_path = f
                if frag:
                    anchor_links += 1
                    if target_path.suffix != ".md" or not target_path.exists():
                        errors.append(f"{rel}:{lineno} 锚点目标不是 md 文件: {target}")
                        continue
                    if target_path not in anchor_cache:
                        anchor_cache[target_path] = anchors_for(
                            target_path.read_text(encoding="utf-8")
                        )
                    anchor = unquote(frag)
                    if anchor not in anchor_cache[target_path]:
                        errors.append(f"{rel}:{lineno} 锚点不存在: {target}")

        # 表格：连续表格块内管道数需一致
        block: list[tuple[int, int]] = []
        for lineno, line in enumerate(clean.splitlines() + [""], 1):
            if line.strip().startswith("|"):
                block.append((lineno, count_pipes(line)))
            elif block:
                counts = {c for _, c in block}
                if len(counts) > 1:
                    errors.append(
                        f"{rel}:{block[0][0]} 表格列数不一致（管道数 {sorted(counts)}）"
                    )
                block = []

        # 旧术语
        if f.name != "CONTRIBUTING.md":
            for lineno, line in enumerate(clean.splitlines(), 1):
                if LEGACY_TERM in line and not any(a in line for a in LEGACY_ALLOW_TITLES):
                    errors.append(f"{rel}:{lineno} 旧术语残留: {LEGACY_TERM}")

    # README 必须索引全部根目录 md
    readme_file = ROOT / "README.md"
    readme_text = texts.get(readme_file, "")
    root_md = sorted(p for p in ROOT.glob("*.md") if p.name != "README.md")
    for p in root_md:
        if f"]({p.name})" not in readme_text:
            errors.append(f"README.md 未索引根目录文档: {p.name}")

    print(f"markdown files: {len(files)} (root: {len(root_md) + 1})")
    print(f"internal links: {internal_links}, anchors checked: {anchor_links}")
    print(f"table anomalies: {sum(1 for e in errors if '表格' in e)}")
    print(f"errors: {len(errors)}")
    if errors:
        for e in errors:
            print(f"  - {e}")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
