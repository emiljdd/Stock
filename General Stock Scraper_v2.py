# -*- coding: utf-8 -*-
"""
Created on Thu Jan 29 09:57:06 2026

@author: ejdiguilio
"""

#!/usr/bin/env python3
"""
General Stock Press Release Reporter (Terminal Input -> Exportable Report)

What it does:
- Prompts in the terminal for inputs (company name, selection options, metrics, buzzwords)
- Resolves company name -> ticker via Yahoo Finance search API
- Pulls press releases via Yahoo Finance quoteSummary JSON endpoint
- Selects a press release (latest or keyword/year best-match)
- Downloads the press release page and extracts text
- Extracts metrics (regex) + counts buzzwords
- Exports Excel (.xlsx) + CSVs + HTML to a fixed directory with timestamped filenames

Install:
  pip install requests pandas beautifulsoup4 openpyxl
"""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Pattern, Tuple

import pandas as pd
import requests
from bs4 import BeautifulSoup


# ---------------------------------------------------------------------
# FIXED EXPORT PATH (per your environment)
# ---------------------------------------------------------------------
EXPORT_BASE_PATH = Path(
    r"C:\Users\ejdiguilio\OneDrive - Vector Security\Desktop\Python\Stock"
)

# Yahoo endpoints
SEARCH_API = "https://query2.finance.yahoo.com/v1/finance/search"
QUOTE_SUMMARY = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/{ticker}"
YAHOO_BASE = "https://finance.yahoo.com"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


# ---------------------------------------------------------------------
# DATA MODELS
# ---------------------------------------------------------------------
@dataclass(frozen=True)
class MetricSpec:
    """
    Regex MUST include exactly one capturing group for the numeric value.
    Example:
      delivered\\s+(?:approximately|over)?\\s*([\\d,]+)\\s+vehicles
    """
    name: str
    pattern: str
    baseline: Optional[float] = None
    unit: str = ""
    flags: int = re.IGNORECASE

    def compiled(self) -> Pattern[str]:
        return re.compile(self.pattern, self.flags)


@dataclass(frozen=True)
class PressRelease:
    title: str
    url: str
    publisher: str = ""
    provider_publish_time: str = ""  # epoch seconds as string (from Yahoo)


# ---------------------------------------------------------------------
# REPORTER CORE
# ---------------------------------------------------------------------
class YahooPressReleaseReporter:
    def __init__(self, timeout: int = 20):
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    # ---------------- HTTP helpers ----------------
    def _get_json(self, url: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        r = self.session.get(url, params=params, timeout=self.timeout)
        r.raise_for_status()
        return r.json()

    def _get_html(self, url: str) -> str:
        r = self.session.get(url, timeout=self.timeout)
        r.raise_for_status()
        return r.text

    @staticmethod
    def _stamp() -> str:
        return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    @staticmethod
    def _normalize(text: str) -> str:
        return " ".join(text.split())

    @staticmethod
    def _parse_number(raw: str) -> float:
        s = raw.strip().replace(",", "")
        if s.startswith("(") and s.endswith(")"):
            s = "-" + s[1:-1]
        return float(s)

    # ---------------- Company -> ticker ----------------
    def resolve_company_to_ticker(self, company_name: str) -> Tuple[str, Dict[str, Any]]:
        q = company_name.strip()
        if not q:
            raise ValueError("Company name cannot be empty.")

        data = self._get_json(
            SEARCH_API,
            params={"q": q, "quotesCount": 10, "newsCount": 0, "enableFuzzyQuery": "true"},
        )
        quotes = data.get("quotes", [])
        if not quotes:
            raise RuntimeError(f"No ticker candidates found for company name: {company_name!r}")

        # Prefer equities + major exchanges; fall back to best score.
        def score(item: Dict[str, Any]) -> int:
            s = 0
            qt = (item.get("quoteType") or "").upper()
            exch = (item.get("exchange") or "").upper()
            sym = (item.get("symbol") or "")
            nm = ((item.get("shortname") or "") + " " + (item.get("longname") or "")).lower()
            query = q.lower()

            if qt == "EQUITY":
                s += 10
            elif qt == "ETF":
                s += 6
            if exch in {"NMS", "NYQ", "NAS", "ASE", "TOR", "LSE", "FRA", "JPX"}:
                s += 3
            if query in nm:
                s += 3
            if sym.isupper():
                s += 1
            return s

        best = sorted(quotes, key=score, reverse=True)[0]
        ticker = best.get("symbol")
        if not ticker:
            raise RuntimeError("Ticker resolution failed (missing symbol).")

        return ticker.upper(), best

    # ---------------- Press releases (JSON) ----------------
    def get_press_releases(self, ticker: str) -> List[PressRelease]:
        data = self._get_json(
            QUOTE_SUMMARY.format(ticker=ticker.upper()),
            params={"modules": "pressReleases"},
        )

        items = (
            data.get("quoteSummary", {})
            .get("result", [{}])[0]
            .get("pressReleases", {})
            .get("pressReleases", [])
        )

        releases: List[PressRelease] = []
        for it in items:
            title = it.get("title") or ""
            link = it.get("link") or ""
            if not title or not link:
                continue

            url = link if link.startswith("http") else (YAHOO_BASE + link if link.startswith("/") else YAHOO_BASE + "/" + link)
            releases.append(
                PressRelease(
                    title=self._normalize(title),
                    url=url,
                    publisher=it.get("publisher") or "",
                    provider_publish_time=str(it.get("providerPublishTime") or ""),
                )
            )
        return releases

    # ---------------- Select release ----------------
    def select_press_release(
        self,
        releases: List[PressRelease],
        mode: str,
        keywords: Optional[List[str]] = None,
        year_filter: Optional[int] = None,
    ) -> PressRelease:
        if not releases:
            raise RuntimeError("No press releases found.")

        if mode == "latest":
            return releases[0]

        kw = [k.strip().lower() for k in (keywords or []) if k.strip()]
        year_str = str(year_filter) if year_filter else None

        scored: List[Tuple[int, PressRelease]] = []
        for r in releases:
            t = r.title.lower()
            s = 0
            for k in kw:
                if k in t:
                    s += 3
            if year_str and year_str in t:
                s += 2
            scored.append((s, r))

        scored.sort(key=lambda x: x[0], reverse=True)
        best_score, best = scored[0]
        return best if best_score > 0 else releases[0]

    # ---------------- Article text ----------------
    def fetch_article_text(self, url: str) -> str:
        soup = BeautifulSoup(self._get_html(url), "html.parser")

        # Prefer <article> content
        article = soup.find("article")
        if article:
            return self._normalize(article.get_text(separator=" ", strip=True))

        # Fallback: whole page text
        return self._normalize(soup.get_text(separator=" ", strip=True))

    # ---------------- Analysis ----------------
    def extract_metrics(self, text: str, metrics: List[MetricSpec]) -> pd.DataFrame:
        rows: List[Dict[str, Any]] = []
        for spec in metrics:
            m = spec.compiled().search(text)
            if not m:
                rows.append(
                    {
                        "metric": spec.name,
                        "found": False,
                        "value": None,
                        "unit": spec.unit,
                        "baseline": spec.baseline,
                        "variance": None,
                        "pct_change": None,
                        "pattern": spec.pattern,
                    }
                )
                continue

            val = self._parse_number(m.group(1))
            variance = None
            pct = None
            if spec.baseline is not None:
                variance = val - spec.baseline
                pct = (variance / spec.baseline * 100) if spec.baseline != 0 else None

            rows.append(
                {
                    "metric": spec.name,
                    "found": True,
                    "value": val,
                    "unit": spec.unit,
                    "baseline": spec.baseline,
                    "variance": variance,
                    "pct_change": pct,
                    "pattern": spec.pattern,
                }
            )

        return pd.DataFrame(rows)

    def count_buzzwords(self, text: str, buzzwords: List[str]) -> pd.DataFrame:
        t = text.lower()
        rows = [{"buzzword": w, "count": t.count(w.lower())} for w in buzzwords if w.strip()]
        df = pd.DataFrame(rows)
        if not df.empty:
            df = df.sort_values("count", ascending=False).reset_index(drop=True)
        return df

    # ---------------- Export ----------------
    def export_report(
        self,
        company: str,
        ticker: str,
        selection_mode: str,
        keywords: List[str],
        year_filter: Optional[int],
        pr: PressRelease,
        metrics_df: pd.DataFrame,
        buzz_df: pd.DataFrame,
        prefix: Optional[str] = None,
    ) -> Dict[str, Path]:
        EXPORT_BASE_PATH.mkdir(parents=True, exist_ok=True)

        ts = self._stamp()
        base = (prefix.strip() if prefix else ticker)
        safe_prefix = f"{base}_{ts}"

        xlsx_path = EXPORT_BASE_PATH / f"{safe_prefix}_report.xlsx"
        metrics_csv = EXPORT_BASE_PATH / f"{safe_prefix}_metrics.csv"
        buzz_csv = EXPORT_BASE_PATH / f"{safe_prefix}_buzzwords.csv"
        html_path = EXPORT_BASE_PATH / f"{safe_prefix}_report.html"

        summary = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "company": company,
            "ticker": ticker,
            "selection_mode": selection_mode,
            "keywords": ", ".join(keywords) if keywords else "",
            "year_filter": year_filter or "",
            "press_release_title": pr.title,
            "press_release_url": pr.url,
            "publisher": pr.publisher,
            "provider_publish_time": pr.provider_publish_time,
        }
        summary_df = pd.DataFrame(list(summary.items()), columns=["field", "value"])

        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
            summary_df.to_excel(writer, sheet_name="Summary", index=False)
            (metrics_df if not metrics_df.empty else pd.DataFrame({"metric": []})).to_excel(
                writer, sheet_name="Metrics", index=False
            )
            (buzz_df if not buzz_df.empty else pd.DataFrame({"buzzword": []})).to_excel(
                writer, sheet_name="Buzzwords", index=False
            )

        (metrics_df if not metrics_df.empty else pd.DataFrame({"metric": [], "found": [], "value": []})).to_csv(
            metrics_csv, index=False
        )
        (buzz_df if not buzz_df.empty else pd.DataFrame({"buzzword": [], "count": []})).to_csv(
            buzz_csv, index=False
        )

        html = f"""<!doctype html>
<html><head><meta charset="utf-8"/>
<title>{company} ({ticker}) - Press Release Report</title>
<style>
body {{ font-family: Arial, sans-serif; margin: 24px; }}
h1,h2 {{ margin: 0 0 10px 0; }}
.meta {{ margin: 12px 0 18px; }}
table {{ border-collapse: collapse; width: 100%; margin: 10px 0 24px; }}
th, td {{ border: 1px solid #ddd; padding: 8px; }}
th {{ background: #f4f4f4; text-align: left; }}
.small {{ color: #555; font-size: 0.95em; }}
</style></head>
<body>
<h1>Press Release Report</h1>
<div class="meta">
  <div><b>Company:</b> {company}</div>
  <div><b>Ticker:</b> {ticker}</div>
  <div><b>Generated:</b> {summary["generated_at"]}</div>
  <div><b>Press Release:</b> <a href="{pr.url}">{pr.title}</a></div>
  <div class="small"><b>Selection:</b> {selection_mode} | <b>Keywords:</b> {summary["keywords"] or "(none)"} | <b>Year:</b> {summary["year_filter"] or "(none)"}</div>
</div>

<h2>Metrics</h2>
{metrics_df.to_html(index=False, escape=False) if not metrics_df.empty else "<p>(No metrics configured/found)</p>"}

<h2>Buzzwords</h2>
{buzz_df.to_html(index=False, escape=False) if not buzz_df.empty else "<p>(No buzzwords configured/found)</p>"}
</body></html>"""
        html_path.write_text(html, encoding="utf-8")

        return {"xlsx": xlsx_path, "metrics_csv": metrics_csv, "buzz_csv": buzz_csv, "html": html_path}

    # ---------------- Orchestration ----------------
    def run(
        self,
        company: str,
        selection_mode: str,
        keywords: List[str],
        year_filter: Optional[int],
        buzzwords: List[str],
        metrics: List[MetricSpec],
        prefix: Optional[str],
    ) -> Dict[str, Path]:
        ticker, _match = self.resolve_company_to_ticker(company)
        releases = self.get_press_releases(ticker)
        pr = self.select_press_release(releases, mode=selection_mode, keywords=keywords, year_filter=year_filter)
        text = self.fetch_article_text(pr.url)

        metrics_df = self.extract_metrics(text, metrics) if metrics else pd.DataFrame()
        buzz_df = self.count_buzzwords(text, buzzwords) if buzzwords else pd.DataFrame()

        return self.export_report(
            company=company,
            ticker=ticker,
            selection_mode=selection_mode,
            keywords=keywords,
            year_filter=year_filter,
            pr=pr,
            metrics_df=metrics_df,
            buzz_df=buzz_df,
            prefix=prefix,
        )


# ---------------------------------------------------------------------
# TERMINAL PROMPTS (user-friendly)
# ---------------------------------------------------------------------
def ask(prompt_text: str, default: Optional[str] = None) -> str:
    if default is None:
        return input(prompt_text).strip()
    v = input(f"{prompt_text} [{default}]: ").strip()
    return v if v else default


def ask_yes_no(prompt_text: str, default_yes: bool = True) -> bool:
    default = "Y" if default_yes else "N"
    v = ask(f"{prompt_text} (Y/N)", default).lower()
    return v.startswith("y")


def ask_list(prompt_text: str, default_csv: str = "") -> List[str]:
    raw = ask(prompt_text, default_csv)
    return [x.strip() for x in raw.split(",") if x.strip()]


def ask_int_optional(prompt_text: str, default: str = "") -> Optional[int]:
    raw = ask(prompt_text, default)
    if not raw.strip():
        return None
    try:
        return int(raw)
    except ValueError:
        print("Invalid integer. Ignoring year filter.")
        return None


def prompt_metrics() -> List[MetricSpec]:
    print("\nMETRICS SETUP")
    print("You can add 0+ metrics to extract from the selected press release.")
    print("Each metric requires a regex with EXACTLY ONE capturing group for the number.")
    print("Example (Tesla deliveries):")
    print(r"  delivered\s+(?:approximately|over)?\s*([\d,]+)\s+vehicles")

    metrics: List[MetricSpec] = []
    while True:
        if not ask_yes_no("Add a metric?", default_yes=(len(metrics) == 0)):
            break

        name = ask("Metric name (label in report): ")
        pattern = ask("Regex pattern (one capturing group): ")
        unit = ask("Unit (optional)", "")
        baseline_raw = ask("Baseline (optional)", "")
        baseline = float(baseline_raw) if baseline_raw.strip() else None

        # Basic validation
        try:
            compiled = re.compile(pattern, re.IGNORECASE)
            if compiled.groups != 1:
                print(f"WARNING: regex has {compiled.groups} capturing groups; expected 1.")
        except re.error as e:
            print(f"Regex error: {e}. Metric not added.")
            continue

        metrics.append(MetricSpec(name=name, pattern=pattern, baseline=baseline, unit=unit))

    return metrics


def main() -> None:
    print("=" * 72)
    print("GENERAL STOCK PRESS RELEASE REPORTER")
    print(f"Exports to: {EXPORT_BASE_PATH}")
    print("=" * 72)

    company = ask("Enter company name (e.g., Tesla, Apple): ")

    prefix = ask("Optional filename prefix (leave blank to use ticker)", "").strip() or None

    if ask_yes_no("Pick press release by keywords/year (instead of latest)?", default_yes=False):
        selection_mode = "keyword"
        keywords = ask_list("Keywords (comma-separated)", "earnings,results")
        year_filter = ask_int_optional("Year filter (optional)", "")
    else:
        selection_mode = "latest"
        keywords = []
        year_filter = None

    # Buzzwords
    if ask_yes_no("Use default buzzwords?", default_yes=True):
        buzzwords = [
            "AI", "artificial intelligence", "machine learning",
            "cloud", "subscription", "guidance",
            "restructuring", "cost savings", "layoffs",
            "data center", "chip", "GPU",
        ]
    else:
        buzzwords = ask_list("Buzzwords to count (comma-separated)", "")

    # Metrics
    if ask_yes_no("Add metrics to extract?", default_yes=True):
        metrics = prompt_metrics()
    else:
        metrics = []

    reporter = YahooPressReleaseReporter(timeout=20)

    try:
        paths = reporter.run(
            company=company,
            selection_mode=selection_mode,
            keywords=keywords,
            year_filter=year_filter,
            buzzwords=buzzwords,
            metrics=metrics,
            prefix=prefix,
        )
    except Exception as e:
        print(f"\nFAILED: {e}")
        return

    print("\nEXPORT COMPLETE")
    for k, p in paths.items():
        print(f"- {k}: {p}")


if __name__ == "__main__":
    main()