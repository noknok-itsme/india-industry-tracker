#!/usr/bin/env python3
"""Generate evidence-linked industrial opportunity research suggestions.

This script never edits curated.json or news.json. It reads them and writes
only data/ai_suggestions.json. Suggestions are proposed for human review.
"""
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
API_ROOT = "https://generativelanguage.googleapis.com/v1beta"
MAX_NEWS_ITEMS = 100
MAX_NEW_SUGGESTIONS = 6
RECENT_DAYS = 14
VALID_CATEGORIES = {
    "Government", "Technology", "Investments", "Startups",
    "Infrastructure", "Opportunities", "Global",
}


def read_json(path, default):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def parse_date(value):
    if not value:
        return None
    value = str(value)
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return None


def compact_item(item, kind):
    return {
        "id": str(item.get("id", "")),
        "kind": kind,
        "title": str(item.get("t", ""))[:240],
        "category": str(item.get("c", "")),
        "sector": str(item.get("s", "")),
        "date": str(item.get("d", "")),
        "source": str(item.get("src", ""))[:100],
        "summary": str(item.get("m", ""))[:700],
        "url": str(item.get("u", "")),
    }


def make_prompt(evidence, curated_context, existing_titles, today):
    payload = {
        "research_date_utc": today,
        "evidence_items": evidence,
        "existing_curated_context": curated_context,
        "already_published_ai_suggestion_titles": existing_titles[:100],
    }
    return (
        "You are an India industrial strategy and startup opportunity research analyst. "
        "Produce a small number of specific, decision-useful research leads from the "
        "provided evidence. Scope: Indian industrial gaps, manufacturing and supply-chain "
        "dependencies, technology capability gaps, startup opportunities and business "
        "models, government schemes and implementation, investment/project progress, "
        "and relevant global comparisons.\n\n"
        "STRICT EVIDENCE RULES:\n"
        "1. Use only facts supported by the supplied evidence_items. Do not invent facts, "
        "numbers, company names, policy status, dates, import shares, market sizes or URLs.\n"
        "2. Every suggestion must cite at least two distinct evidence item IDs, including "
        "at least one recent_news item. Cite only IDs present in the input.\n"
        "3. Separate evidence from inference. Label opportunity claims as hypotheses, not "
        "established market facts. Explain what needs validation.\n"
        "4. If the evidence is weak, contradictory or repetitive, return fewer suggestions "
        "or an empty list. Quality is more important than quantity.\n"
        "5. Do not repeat existing curated entries or already-published AI suggestions. "
        "Look for a new angle, an implementation bottleneck, a missing supplier/service, "
        "or a measurable policy/project execution gap.\n"
        "6. Prefer concrete, narrow opportunities over generic claims such as 'India needs "
        "more EV infrastructure'. Identify customer, problem, possible solution and why "
        "the timing may matter, while clearly marking assumptions.\n"
        "7. Do not treat a news headline alone as proof of a market gap. State when the "
        "source set is insufficient to establish demand or commercial viability.\n\n"
        "Return valid JSON only, in this exact shape:\n"
        "{"
        '"suggestions": ['
        "{"
        '"title": string, '
        '"category": string, '
        '"sector": string, '
        '"evidence_summary": string, '
        '"why_it_matters": string, '
        '"india_gap_hypothesis": string, '
        '"startup_models": string, '
        '"global_comparison": string, '
        '"validation_checklist": [string], '
        '"confidence": "low" | "medium" | "high", '
        '"source_ids": [string]'
        "}"
        "]}\n"
        "Use one of these categories: Government, Technology, Investments, Startups, "
        "Infrastructure, Opportunities, Global. Return at most "
        + str(MAX_NEW_SUGGESTIONS)
        + " suggestions. Each text field should be concise but substantive. "
        "The global_comparison field may say 'Insufficient evidence in supplied sources' "
        "rather than guessing.\n\n"
        "INPUT DATA:\n"
        + json.dumps(payload, ensure_ascii=False)
    )


def call_gemini(prompt, api_key):
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.25,
            "maxOutputTokens": 8192,
            "responseMimeType": "application/json",
        },
    }
    url = f"{API_ROOT}/models/{MODEL}:generateContent"
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
            "User-Agent": "IndiaIndustryTracker-AIResearch/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:2000]
        raise RuntimeError(f"Gemini API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach Gemini API: {exc}") from exc

    candidates = result.get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini returned no candidates.")
    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(part.get("text", "") for part in parts)
    if not text.strip():
        raise RuntimeError("Gemini returned an empty response.")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Gemini response was not valid JSON: {text[:1000]}") from exc


def clean_text(value, limit=1800):
    if not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()[:limit]


def main():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: GEMINI_API_KEY is not configured in repository Actions secrets.", file=sys.stderr)
        return 2

    news = read_json(ROOT / "data" / "news.json", [])
    curated = read_json(ROOT / "data" / "curated.json", [])
    output_path = ROOT / "data" / "ai_suggestions.json"
    existing = read_json(output_path, [])
    if not isinstance(news, list) or not isinstance(curated, list) or not isinstance(existing, list):
        raise RuntimeError("Expected news.json, curated.json and ai_suggestions.json to contain JSON arrays.")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=RECENT_DAYS)
    recent_news = []
    for item in news:
        date = parse_date(item.get("d"))
        if date and date >= cutoff and item.get("t") and item.get("u"):
            recent_news.append(compact_item(item, "recent_news"))
    recent_news.sort(key=lambda item: item["date"], reverse=True)
    recent_news = recent_news[:MAX_NEWS_ITEMS]

    curated_context = [
        compact_item(item, "curated_context")
        for item in curated
        if item.get("t")
    ]
    evidence = recent_news + curated_context
    if not recent_news:
        print("No recent news items found in the last 14 days; skipping AI research.")
        return 0

    evidence_by_id = {
        item["id"]: item
        for item in evidence
        if item["id"] and item["url"].startswith(("https://", "http://"))
    }
    existing_titles = [str(item.get("t", "")) for item in existing]
    prompt = make_prompt(
        evidence,
        curated_context,
        existing_titles,
        now.strftime("%Y-%m-%d"),
    )
    generated = call_gemini(prompt, api_key)
    suggestions = generated.get("suggestions", []) if isinstance(generated, dict) else []
    if not isinstance(suggestions, list):
        raise RuntimeError("Gemini JSON did not contain a suggestions array.")

    known_titles = {
        re.sub(r"[^a-z0-9]+", " ", str(item.get("t", "")).lower()).strip()
        for item in existing
    }
    curated_titles = {
        re.sub(r"[^a-z0-9]+", " ", str(item.get("t", "")).lower()).strip()
        for item in curated
    }
    new_items = []
    today = now.strftime("%Y-%m-%d")

    for candidate in suggestions[:MAX_NEW_SUGGESTIONS]:
        if not isinstance(candidate, dict):
            continue
        title = clean_text(candidate.get("title"), 180)
        normalized = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
        if not title or normalized in known_titles or normalized in curated_titles:
            continue

        source_ids = candidate.get("source_ids", [])
        if not isinstance(source_ids, list):
            continue
        source_items = []
        seen_urls = set()
        for source_id in source_ids:
            item = evidence_by_id.get(str(source_id))
            if not item or item["url"] in seen_urls:
                continue
            seen_urls.add(item["url"])
            source_items.append(item)
        if len(source_items) < 2 or not any(item["kind"] == "recent_news" for item in source_items):
            print(f"Skipping '{title}': fewer than two valid sources or no recent-news source.")
            continue

        category = clean_text(candidate.get("category"), 40)
        if category not in VALID_CATEGORIES:
            category = "Opportunities"
        sector = clean_text(candidate.get("sector"), 60) or "General"
        evidence_summary = clean_text(candidate.get("evidence_summary"))
        why = clean_text(candidate.get("why_it_matters"))
        gap = clean_text(candidate.get("india_gap_hypothesis"))
        models = clean_text(candidate.get("startup_models"))
        global_comparison = clean_text(candidate.get("global_comparison"))
        checklist = candidate.get("validation_checklist", [])
        if not isinstance(checklist, list):
            checklist = []
        checklist = [clean_text(value, 240) for value in checklist if clean_text(value, 240)][:8]
        confidence = clean_text(candidate.get("confidence"), 12).lower()
        if confidence not in {"low", "medium", "high"}:
            confidence = "low"

        detail = [
            f"Why it matters: {why or 'Not established by supplied evidence.'}",
            f"India gap hypothesis: {gap or 'Requires further validation.'}",
            f"Possible startup models: {models or 'Not established by supplied evidence.'}",
            f"Global comparison: {global_comparison or 'Insufficient evidence in supplied sources.'}",
            "What to validate next: " + ("; ".join(checklist) if checklist else "Conduct primary research."),
            "Confidence: " + confidence.title() + " (AI assessment, not a verified rating).",
        ]
        digest = hashlib.sha256((title + today).encode("utf-8")).hexdigest()[:10]
        new_items.append({
            "id": "ai" + digest,
            "c": category,
            "s": sector,
            "t": title,
            "m": evidence_summary or "AI-generated research lead; review the linked evidence.",
            "amt": None,
            "st": "Pending review",
            "d": today,
            "u": source_items[0]["url"],
            "g": "\n".join(detail),
            "src": "AI research agent",
            "ai": True,
            "review_status": "pending",
            "confidence": confidence,
            "sources": [
                {
                    "title": item["title"],
                    "source": item["source"],
                    "date": item["date"],
                    "url": item["url"],
                }
                for item in source_items[:5]
            ],
        })
        known_titles.add(normalized)

    if not new_items:
        print("No sufficiently supported new suggestions generated; existing files unchanged.")
        return 0

    merged = new_items + existing
    output_path.write_text(
        json.dumps(merged[:100], ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(f"Generated {len(new_items)} new evidence-linked suggestions; total stored: {min(len(merged), 100)}.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
