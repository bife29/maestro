"""`DocumentSource` over folders of Markdown files with a minimal YAML-ish front-matter (RN-08).

Front-matter keys: `title` (optional — falls back to the first H1), `project`, `topic`, `updated`, `tags`.
Only flat `key: value` and `tags: [a, b]` are supported on purpose: no YAML dependency, no surprises.
"""

from __future__ import annotations

import re
from pathlib import Path

from maestro.domain.knowledge import Document

FM_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.S)
H1_RE = re.compile(r"^#\s+(.+?)\s*$", re.M)


def parse_front_matter(text: str) -> tuple[dict[str, str | list[str]], str]:
    m = FM_RE.match(text)
    if not m:
        return {}, text
    meta: dict[str, str | list[str]] = {}
    for line in m.group(1).splitlines():
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        key, _, val = line.partition(":")
        val = val.strip().strip("'\"")
        if val.startswith("[") and val.endswith("]"):
            meta[key.strip()] = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
        else:
            meta[key.strip()] = val
    return meta, text[m.end() :]


def load_markdown(path: Path, root: Path) -> Document | None:
    text = path.read_text(encoding="utf-8")
    meta, body = parse_front_matter(text)
    h1 = H1_RE.search(body)
    title = str(meta.get("title") or (h1.group(1) if h1 else path.stem))
    project = str(meta.get("project") or "")
    topic = str(meta.get("topic") or "")
    if not project or not topic:
        return None  # RN-08: without project/topic the document is not citable → ignored
    tags = meta.get("tags") or []
    return Document(
        path=path.relative_to(root).as_posix(),
        title=title,
        project=project,
        topic=topic,
        updated=str(meta.get("updated") or ""),
        body=body.strip(),
        tags=tuple(tags) if isinstance(tags, list) else (str(tags),),
    )


class MarkdownFolderSource:
    def __init__(self, roots: list[Path]) -> None:
        self.roots = roots

    def load(self) -> list[Document]:
        docs: list[Document] = []
        for root in self.roots:
            if not root.exists():
                continue
            for p in sorted(root.rglob("*.md")):
                d = load_markdown(p, root)
                if d:
                    docs.append(d)
        return docs


__all__ = ["MarkdownFolderSource", "load_markdown", "parse_front_matter"]
