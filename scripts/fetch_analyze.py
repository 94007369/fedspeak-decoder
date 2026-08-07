from __future__ import annotations

import csv
import json
import math
import re
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import lxml.html
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "public" / "data"
RAW.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (compatible; CS109-FedSpeak-Decoder/1.0; educational project)"
FED = "https://www.federalreserve.gov"
SEEDS = [
    f"{FED}/monetarypolicy/fomccalendars.htm",
    f"{FED}/monetarypolicy/fomc_historical.htm",
    f"{FED}/monetarypolicy/fomc_historical_year.htm",
]
STOP = {
    "the", "and", "of", "to", "in", "a", "that", "for", "is", "has", "on",
    "as", "at", "its", "by", "with", "be", "will", "this", "are", "from",
    "it", "have", "an", "was", "were", "but", "or", "which", "their",
}


def get(url: str, cache_name: str | None = None) -> bytes:
    path = RAW / cache_name if cache_name else None
    if path and path.exists():
        return path.read_bytes()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as response:
        body = response.read()
    if path:
        path.write_bytes(body)
    return body


def links(url: str, body: bytes) -> list[str]:
    doc = lxml.html.fromstring(body, base_url=url)
    return [urllib.parse.urljoin(url, href) for href in doc.xpath("//a/@href")]


def discover_statement_urls() -> list[str]:
    pages = {}
    for seed in SEEDS:
        body = get(seed, re.sub(r"\W+", "_", seed) + ".html")
        pages[seed] = body
        for link in links(seed, body):
            if re.search(r"fomchistorical(19|20)\d{2}\.htm", link, re.I):
                pages.setdefault(link, get(link, re.sub(r"\W+", "_", link) + ".html"))

    candidates = set()
    for page_url, body in pages.items():
        doc = lxml.html.fromstring(body, base_url=page_url)
        for anchor in doc.xpath("//a[@href]"):
            label = " ".join(anchor.text_content().split()).lower()
            clean = urllib.parse.urljoin(page_url, anchor.get("href")).split("#")[0]
            is_statement = label == "statement" or "fomc statement" in label
            is_modern_statement_url = bool(
                re.search(r"/monetary(19|20)\d{6}a\.htm$", clean, re.I)
            )
            if (is_statement or is_modern_statement_url) and re.search(r"(19|20)\d{6}", clean):
                candidates.add(clean)
    return sorted(candidates)


def extract_statement(url: str, body: bytes) -> dict | None:
    doc = lxml.html.fromstring(body)
    text_nodes = doc.xpath(
        "//div[contains(@class,'col-xs-12') or @id='article']//p//text()"
        " | //div[contains(@class,'article')]//p//text()"
        " | //main//p//text()"
    )
    text = " ".join(" ".join(text_nodes).split())
    if len(text) < 250:
        text = " ".join(" ".join(doc.xpath("//p//text()")).split())

    date_match = re.search(r"((?:19|20)\d{2})(\d{2})(\d{2})", url)
    if not date_match:
        return None
    dt = "-".join(date_match.groups())

    # Keep the policy statement and remove page furniture when recognizable.
    starts = [
        "The Federal Open Market Committee",
        "The Committee",
        "Information received since",
        "The Federal Reserve",
    ]
    positions = [text.find(x) for x in starts if text.find(x) >= 0]
    if positions:
        text = text[min(positions):]
    endings = ["For media inquiries", "Voting for the FOMC", "Last Update:"]
    end_positions = [text.find(x) for x in endings if text.find(x) > 200]
    if end_positions:
        text = text[: min(end_positions)]
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) < 220 or "Committee" not in text:
        return None
    return {"date": dt, "url": url, "text": text}


def fetch_statements() -> list[dict]:
    output = []
    for url in discover_statement_urls():
        cache = "statement_" + re.sub(r"\W+", "_", url)[-150:] + ".html"
        try:
            item = extract_statement(url, get(url, cache))
            if item and 2000 <= int(item["date"][:4]) <= 2025:
                output.append(item)
        except Exception as exc:
            print("statement warning", url, exc)
    unique = {x["date"]: x for x in output}
    return sorted(unique.values(), key=lambda x: x["date"])


def fetch_fred(series: str) -> dict[date, float]:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
    body = get(url, f"{series}.csv").decode("utf-8-sig")
    result = {}
    for row in csv.DictReader(body.splitlines()):
        try:
            result[date.fromisoformat(row["observation_date"])] = float(row[series])
        except (ValueError, KeyError):
            continue
    return result


def tokens(text: str) -> list[str]:
    return [
        w for w in re.findall(r"[a-z]+(?:'[a-z]+)?", text.lower())
        if len(w) > 1 and w not in STOP
    ]


def market_change(series: dict[date, float], dt: date) -> float | None:
    event_day = next((dt + timedelta(days=i) for i in range(0, 4) if dt + timedelta(days=i) in series), None)
    prior_day = next((dt - timedelta(days=i) for i in range(1, 6) if dt - timedelta(days=i) in series), None)
    if event_day and prior_day:
        return series[event_day] - series[prior_day]
    return None


def mutual_information(x: np.ndarray, y: np.ndarray) -> float:
    total = len(x)
    score = 0.0
    for xv in (0, 1):
        for yv in (0, 1):
            joint = np.mean((x == xv) & (y == yv))
            if joint:
                score += joint * math.log2(joint / (np.mean(x == xv) * np.mean(y == yv)))
    return score


def analyze(statements: list[dict], dgs2: dict[date, float]) -> dict:
    all_tokens = [tokens(x["text"]) for x in statements]
    vocab = sorted(set(w for row in all_tokens for w in row))
    alpha = 0.5
    history = Counter()
    history_n = 0
    previous = set()

    for index, item in enumerate(statements):
        row = all_tokens[index]
        denom = history_n + alpha * len(vocab)
        if history_n:
            surprises = [-math.log2((history[w] + alpha) / denom) for w in row]
            changed = [w for w in row if w not in previous]
            change_surprises = [-math.log2((history[w] + alpha) / denom) for w in changed]
            item["surprise"] = round(float(np.mean(surprises)), 4)
            item["change_surprise"] = round(float(np.mean(change_surprises)), 4) if change_surprises else 0
        else:
            item["surprise"] = None
            item["change_surprise"] = None

        counts = Counter(row)
        probs = np.array(list(counts.values()), dtype=float) / max(len(row), 1)
        lexical = -float(np.sum(probs * np.log2(probs))) if len(probs) else 0
        item["lexical_entropy"] = round(lexical / math.log2(max(len(counts), 2)), 4)
        item["word_count"] = len(row)
        delta = market_change(dgs2, date.fromisoformat(item["date"]))
        item["dgs2_change_bp"] = round(delta * 100, 2) if delta is not None else None
        history.update(row)
        history_n += len(row)
        previous = set(row)

    usable = [x for x in statements if x["surprise"] is not None and x["dgs2_change_bp"] is not None]
    s = np.array([x["surprise"] for x in usable])
    moves = np.abs(np.array([x["dgs2_change_bp"] for x in usable]))
    s_cut = float(np.median(s))
    move_cut = float(np.quantile(moves, 0.75))
    x = (s >= s_cut).astype(int)
    y = (moves >= move_cut).astype(int)
    observed = mutual_information(x, y)

    rng = np.random.default_rng(109)
    permuted = np.array([mutual_information(x, rng.permutation(y)) for _ in range(5000)])
    p_value = float((np.sum(permuted >= observed) + 1) / (len(permuted) + 1))
    high = moves[x == 1]
    low = moves[x == 0]

    # Aggregate corpus used by the in-browser analyzer.
    corpus_counts = Counter(w for row in all_tokens for w in row)
    stats = {
        "n_statements": len(statements),
        "n_analysis": len(usable),
        "surprise_median": round(s_cut, 4),
        "large_move_threshold_bp": round(move_cut, 2),
        "mutual_information_bits": round(observed, 4),
        "permutation_p_value": round(p_value, 4),
        "p_large_all": round(float(np.mean(y)), 4),
        "p_large_high_surprise": round(float(np.mean(y[x == 1])), 4),
        "p_large_low_surprise": round(float(np.mean(y[x == 0])), 4),
        "mean_abs_move_high_bp": round(float(np.mean(high)), 2),
        "mean_abs_move_low_bp": round(float(np.mean(low)), 2),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
    return {
        "meta": stats,
        "corpus": {
            "total_tokens": sum(corpus_counts.values()),
            "vocabulary_size": len(corpus_counts),
            "alpha": alpha,
            "counts": dict(corpus_counts.most_common()),
        },
        "statements": statements,
    }


def main() -> None:
    statements = fetch_statements()
    dgs2 = fetch_fred("DGS2")
    result = analyze(statements, dgs2)
    (OUT / "analysis.json").write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    (OUT / "analysis-data.js").write_text(
        "window.FED_DATA="
        + json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        + ";\n",
        encoding="utf-8",
    )
    (ROOT / "data" / "analysis_summary.json").write_text(
        json.dumps(result["meta"], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result["meta"], indent=2))


if __name__ == "__main__":
    main()
