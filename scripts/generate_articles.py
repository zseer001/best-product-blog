#!/usr/bin/env python3
"""Generate Hugo Markdown articles from keywords.csv.

The script works in two modes:
- Template mode when OPENAI_API_KEY is missing.
- OpenAI mode when OPENAI_API_KEY is present.

Set REQUIRE_OPENAI=1 in CI if missing API credentials should fail the run.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import textwrap
import urllib.error
from datetime import datetime
from pathlib import Path

from openai_compatible import APIConfig, describe_http_error, endpoint_url, parse_json_object, request_text


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KEYWORDS = PROJECT_ROOT / "keywords.csv"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "content" / "posts"


def load_env_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


load_env_file(PROJECT_ROOT / ".env")
DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.5")
DEFAULT_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
DEFAULT_API_MODE = os.getenv("OPENAI_API_MODE", "responses")
DEFAULT_AUTH_TYPE = os.getenv("OPENAI_AUTH_TYPE", "bearer")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Hugo articles from keywords.csv.")
    parser.add_argument("--keywords", default=str(DEFAULT_KEYWORDS), help="Path to keywords CSV.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Directory for generated Markdown.")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing generated articles.")
    parser.add_argument("--limit", type=int, default=0, help="Maximum number of new articles to create. 0 means no limit.")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit must be 0 or greater.")

    keywords_path = Path(args.keywords)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    keywords = read_keywords(keywords_path)
    if not keywords:
        print(f"No keywords found in {keywords_path}")
        return

    api_key = os.getenv("OPENAI_API_KEY")
    require_openai = os.getenv("REQUIRE_OPENAI") == "1"
    if require_openai and not api_key:
        raise SystemExit("OPENAI_API_KEY is required because REQUIRE_OPENAI=1.")

    created = 0
    skipped = 0

    for keyword in keywords:
        if args.limit and created >= args.limit:
            break

        slug = slugify(keyword)
        output_path = output_dir / f"{slug}.md"
        if output_path.exists() and not args.overwrite:
            skipped += 1
            print(f"Skipped existing article: {output_path.relative_to(PROJECT_ROOT)}")
            continue

        article = generate_with_openai(keyword, api_key) if api_key else generate_template_article(keyword)
        markdown = render_markdown(article)
        output_path.write_text(markdown, encoding="utf-8", newline="\n")
        created += 1
        print(f"Created article: {output_path.relative_to(PROJECT_ROOT)}")

    print(f"Done. Created: {created}. Skipped: {skipped}.")


def read_keywords(path: Path) -> list[str]:
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if "keyword" not in (reader.fieldnames or []):
            raise ValueError("keywords.csv must contain a 'keyword' column.")
        return [row["keyword"].strip() for row in reader if row.get("keyword", "").strip()]


def generate_with_openai(keyword: str, api_key: str | None) -> dict[str, object]:
    prompt = {
        "keyword": keyword,
        "requirements": [
            "Write an English SEO article for a product affiliate-style blog.",
            "Generate a title, slug, meta description, tags, category, and Markdown body.",
            "The article body should be 1500 to 2500 English words when possible.",
            "Be useful and specific. Do not invent hands-on testing, prices, user data, or unverifiable claims.",
            "Use clear H2/H3 headings, buying criteria, pros and cons, and a final buying checklist.",
            "Return only JSON matching the requested schema.",
        ],
    }

    config = APIConfig(
        api_key=api_key or "",
        model=DEFAULT_MODEL,
        base_url=DEFAULT_BASE_URL,
        mode=DEFAULT_API_MODE,
        auth_type=DEFAULT_AUTH_TYPE,
    )
    try:
        output_text = request_text(
            config,
            system_prompt="You are an expert SEO editor for an English product review and buying guide blog.",
            user_prompt=json.dumps(prompt, ensure_ascii=False),
            max_tokens=5000,
            timeout=180,
        )
    except urllib.error.HTTPError as error:
        raise RuntimeError(
            describe_http_error(error, model=DEFAULT_MODEL, endpoint=endpoint_url(config.validated()))
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"无法连接 API 服务：{error.reason}") from error

    article = normalize_generated_article(parse_json_object(output_text), keyword)
    return article


def normalize_generated_article(raw: dict[str, object], keyword: str) -> dict[str, object]:
    metadata = raw.get("metadata") if isinstance(raw.get("metadata"), dict) else {}
    seo = raw.get("seo") if isinstance(raw.get("seo"), dict) else {}
    sources = [raw, metadata, seo]

    def first_value(*names: str) -> object | None:
        for source in sources:
            for name in names:
                value = source.get(name)
                if value not in (None, "", []):
                    return value
        return None

    title = str(first_value("title", "headline", "seo_title", "seoTitle") or title_case(keyword)).strip()
    slug = slugify(str(first_value("slug", "url_slug", "urlSlug") or keyword))
    body = str(
        first_value("body", "content", "markdown", "article", "article_body", "articleBody") or ""
    ).strip()
    if not body:
        raise RuntimeError("API 返回内容缺少文章正文，请尝试切换接口格式或模型。")

    description_value = first_value(
        "description",
        "meta_description",
        "metaDescription",
        "seo_description",
        "seoDescription",
        "summary",
        "excerpt",
    )
    description = str(description_value or description_from_body(body, keyword)).strip()

    tags_value = first_value("tags", "keywords")
    if isinstance(tags_value, list):
        tags = [str(tag).strip() for tag in tags_value if str(tag).strip()]
    elif isinstance(tags_value, str):
        tags = [part.strip() for part in re.split(r"[,;\n]", tags_value) if part.strip()]
    else:
        tags = [keyword, "buying guide", "product research"]

    category_value = first_value("category", "categories")
    if isinstance(category_value, list):
        category = str(category_value[0]).strip() if category_value else infer_category(keyword)
    else:
        category = str(category_value or infer_category(keyword)).strip()

    return {
        "title": title,
        "slug": slug,
        "description": truncate_description(description),
        "tags": unique_strings(tags)[:8],
        "category": category,
        "body": body,
    }


def description_from_body(body: str, keyword: str) -> str:
    plain = re.sub(r"```.*?```", " ", body, flags=re.S)
    plain = re.sub(r"[#>*_`\[\]\(\)-]+", " ", plain)
    plain = re.sub(r"\s+", " ", plain).strip()
    if plain:
        return plain[:157].rstrip(" ,.;:") + "..."
    return f"A practical guide to choosing the {keyword}."


def truncate_description(value: str, limit: int = 160) -> str:
    normalized = re.sub(r"\s+", " ", value).strip()
    if len(normalized) <= limit:
        return normalized
    shortened = normalized[: limit + 1].rsplit(" ", 1)[0].rstrip(" ,.;:")
    return shortened + "."


def generate_template_article(keyword: str) -> dict[str, object]:
    title = title_case(keyword)
    category = infer_category(keyword)
    tags = sorted({keyword, category.lower(), "buying guide", "product research"})
    body = f"""
## Overview

Choosing the {keyword} is easier when you know what problem the product needs to solve. This guide explains the key features to compare, the mistakes to avoid, and the buying criteria that matter most for everyday shoppers.

This is a research-based draft. Before publishing as a final review, add hands-on testing notes, product photos, current pricing, and any brand-specific details you can verify.

## What to Look For

Start with the basics: size, materials, capacity, durability, ease of cleaning, warranty, and return policy. A product that looks good in photos may still be the wrong choice if it does not fit your space or routine.

## Key Buying Criteria

- **Fit and dimensions:** Measure your available space before comparing products.
- **Materials:** Look for materials that match the product's expected use.
- **Ease of use:** The best product should make the daily task simpler, not more complicated.
- **Cleaning and maintenance:** Products that are hard to clean often become frustrating over time.
- **Return policy:** A fair return policy reduces risk when buying online.

## Common Mistakes

Many buyers focus only on ratings. Ratings can help, but they do not explain whether a product matches your situation. Read reviews that mention real use cases, long-term durability, and specific drawbacks.

## Final Checklist

Before you buy, ask:

1. Does this product solve my main problem?
2. Will it fit my space or routine?
3. Are the materials appropriate for frequent use?
4. Are the main complaints acceptable to me?
5. Is there a simpler alternative at a similar price?

## Recommendation

The best choice is the product that fits your real use case, not the one with the loudest marketing. Use this article as a starting point, then add product-specific evidence before publishing a final recommendation.
"""
    return {
        "title": title,
        "slug": slugify(keyword),
        "description": f"A practical SEO buying guide for choosing the {keyword}, including features, mistakes, and a final checklist.",
        "tags": tags[:8],
        "category": category,
        "body": textwrap.dedent(body).strip(),
    }


def render_markdown(article: dict[str, object]) -> str:
    title = str(article["title"]).strip()
    slug = slugify(str(article["slug"]))
    description = str(article["description"]).strip()
    tags = [str(tag).strip() for tag in article["tags"] if str(tag).strip()]
    category = str(article["category"]).strip() or "Buying Guides"
    body = str(article["body"]).strip()
    publish_date = datetime.now().astimezone().isoformat(timespec="seconds")

    front_matter = {
        "title": title,
        "slug": slug,
        "description": description,
        "date": publish_date,
        "draft": False,
        "categories": [category],
        "tags": tags,
        "keywords": unique_strings([slug.replace("-", " "), *tags[:4]]),
        "author": "Best Product Blog Editorial Team",
    }

    return f"---\n{to_yaml(front_matter)}---\n\n{body}\n"


def to_yaml(data: dict[str, object]) -> str:
    lines: list[str] = []
    for key, value in data.items():
        if isinstance(value, bool):
            lines.append(f"{key}: {str(value).lower()}")
        elif isinstance(value, list):
            lines.append(f"{key}:")
            for item in value:
                lines.append(f"  - {json.dumps(str(item), ensure_ascii=False)}")
        else:
            lines.append(f"{key}: {json.dumps(str(value), ensure_ascii=False)}")
    return "\n".join(lines) + "\n"


def unique_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        normalized = value.strip()
        key = normalized.lower()
        if normalized and key not in seen:
            seen.add(key)
            result.append(normalized)
    return result


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\s-]", "", value).strip().lower()
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug or "generated-article"


def title_case(value: str) -> str:
    small_words = {"a", "an", "and", "for", "in", "of", "on", "or", "the", "to", "with"}
    words = value.replace("-", " ").split()
    titled = []
    for index, word in enumerate(words):
        lower = word.lower()
        titled.append(lower if index and lower in small_words else lower.capitalize())
    return " ".join(titled)


def infer_category(keyword: str) -> str:
    lower = keyword.lower()
    if lower.startswith("best "):
        return "Best Picks"
    if "review" in lower:
        return "Product Reviews"
    return "Buying Guides"


if __name__ == "__main__":
    main()
