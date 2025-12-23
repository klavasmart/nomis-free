"""Export scrolls from DB to Markdown files."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import selectinload

from apps.api.app.db.models.continuum import Facet, Scroll
from apps.api.app.db.session import SessionLocal


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", help="ISO timestamp to filter scrolls")
    parser.add_argument("--facet", help="Facet name filter")
    parser.add_argument("--out-dir", default="storage/scrolls", help="Output directory")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing files")
    return parser.parse_args()


def _slugify(value: str) -> str:
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "scroll"


def _facet_label(scroll: Scroll) -> str:
    name = scroll.facet.name if scroll.facet else "Unknown"
    return name.strip() or "Unknown"


def _compose_frontmatter(scroll: Scroll, facet_name: str) -> str:
    tags = sorted(tag.tag for tag in scroll.tags)
    lines = ["---"]
    lines.append(f"scroll_id: {scroll.scroll_id}")
    lines.append(f"facet: {facet_name}")
    lines.append(f"author: {scroll.author}")
    lines.append(f"created_at: {scroll.created_at.isoformat()}")
    lines.append("tags:")
    for tag in tags:
        lines.append(f"  - {tag}")
    lines.append("schema_version: 1")
    lines.append("---\n")
    return "\n".join(lines)


def _target_path(base: Path, scroll: Scroll, facet_name: str) -> Path:
    created = scroll.created_at or datetime.utcnow()
    slug = _slugify(scroll.title)
    facet_slug = _slugify(facet_name)
    folder = base / facet_slug / f"{created:%Y}" / f"{created:%m}"
    return folder / f"{created:%Y%m%d_%H%M%S}_{slug}.md"


def _mkdirs(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def _write_file(target: Path, frontmatter: str, body: str, overwrite: bool) -> bool:
    if target.exists() and not overwrite:
        return False
    _mkdirs(target.parent)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(frontmatter + body + "\n", encoding="utf-8")
    tmp.replace(target)
    return True


def export_scrolls(out_dir: Path, since: str | None, facet: str | None, overwrite: bool) -> None:
    base = out_dir
    exported = 0
    with SessionLocal() as session:
        query = session.query(Scroll).options(selectinload(Scroll.tags), selectinload(Scroll.facet)).order_by(Scroll.created_at.asc())
        if since:
            query = query.filter(Scroll.created_at >= datetime.fromisoformat(since.replace("Z", "+00:00")))
        if facet:
            facet_obj = session.query(Facet).filter(Facet.name == facet).one_or_none()
            if not facet_obj:
                print(f"Facet '{facet}' not found")
                return
            query = query.filter(Scroll.facet_id == facet_obj.facet_id)
        for scroll in query.all():
            facet_name = _facet_label(scroll)
            target = _target_path(base, scroll, facet_name)
            if _write_file(target, _compose_frontmatter(scroll, facet_name), scroll.body, overwrite):
                exported += 1
    print(f"Exported {exported} scrolls to {base}")


if __name__ == "__main__":
    args = _parse_args()
    export_scrolls(Path(args.out_dir), args.since, args.facet, args.overwrite)
