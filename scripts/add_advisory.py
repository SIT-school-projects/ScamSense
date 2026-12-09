"""Add real official scam advisories to the Scam Advisory Board.

Adaption's web search is disabled on our account. The board's background refresh therefore reads
the police sitemap by itself (app/ai/advisory_pages.py); this script does the same on demand, or
adds advisories you pick, always with their REAL published dates. Adaption SEA-LION (chat, no web
search) writes the plain summary, red flags and what to do, then Chinese, Malay and Tamil.

    python -m scripts.add_advisory --discover 5            # newest advisories we don't have yet
    python -m scripts.add_advisory --file data/advisories_curated.json
    python -m scripts.add_advisory --url <official URL> --published YYYY-MM-DD [--excerpt "..."]
    add --dry-run to print the summaries without saving

Only allowlisted official hosts are read. Writes to DATABASE_URL (Neon = the live site).
"""
import argparse
import json
import sys
from pathlib import Path

from app import config
from app.ai import advisories, advisory_pages, llm
from app.i18n import LANGS

BATCH = 4  # advisories per translation call

# Kept for the tests and older callers.
AddError = advisory_pages.PageError
page_text = advisory_pages.page_text
build_item = advisory_pages.build_item
no_bare_domains = advisory_pages.no_bare_domains


def translations_for(items: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for lang in LANGS:
        if lang == "en":
            continue
        rows: list[dict] = []
        for i in range(0, len(items), BATCH):
            part = advisories.translate_items(items[i:i + BATCH], lang)
            rows.extend(part if part is not None else [{}] * len(items[i:i + BATCH]))
        out[lang] = rows
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--discover", type=int, metavar="N", help="add up to N new advisories from the police sitemap")
    ap.add_argument("--file", help="JSON list of {url, published, category, title, excerpt}")
    ap.add_argument("--url")
    ap.add_argument("--published", help="YYYY-MM-DD, the advisory's real date")
    ap.add_argument("--category", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--excerpt", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    if not config.ADAPTION_API_KEYS:
        print("No Adaption key: set ADAPTION_API_KEYS in .env.")
        return 1
    from app.db import Advisory, get_session_factory, init_db
    from sqlalchemy import select

    if args.discover:
        init_db()
        with get_session_factory()() as db:
            have = {u.lower() for u in db.scalars(select(Advisory.source_url))}
        entries = [e for e in advisory_pages.discover() if e["url"].lower() not in have][: args.discover]
        print(f"{len(entries)} new advisories found in the police sitemap")
    elif args.file:
        entries = json.loads(Path(args.file).read_text(encoding="utf-8"))
    elif args.url and args.published:
        entries = [{"url": args.url, "published": args.published, "category": args.category,
                    "title": args.title, "excerpt": args.excerpt}]
    else:
        ap.error("give --discover N, --file, or --url with --published")

    items = []
    for entry in entries:
        try:
            item = build_item(entry)
        except (AddError, llm.LLMError, ValueError) as exc:
            print(f"SKIP {entry.get('url')}: {exc}")
            continue
        print(f"OK   {item['published_date']} [{item['category']}] ({item.pop('_from')}) {item['title']}")
        items.append(item)
    if not items:
        print("Nothing to save.")
        return 1
    translations = translations_for(items)
    print("Translations:", {lang: sum(1 for r in rows if r) for lang, rows in translations.items()}, "of", len(items))
    if args.dry_run:
        print(json.dumps(items[:2], ensure_ascii=False, indent=1, default=str))
        return 0
    init_db()
    with get_session_factory()() as db:
        saved = advisories.upsert(db, items, translations)
    print(f"Saved {saved} advisories.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
