#!/usr/bin/env python3
"""Update the public homepage from Cloudflare's authoritative DNS inventory."""
import hashlib
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

DOMAIN = "lfkdsk.org"
SCRIPT_DIR = Path(__file__).parent
REPO_DIR = SCRIPT_DIR.parent
META_FILE = SCRIPT_DIR / "subdomains-meta.json"
OUTPUT_FILE = REPO_DIR / "list.html"

# Subdomains to exclude from the listing
EXCLUDE = {"mail", "smtp", "imap", "pop", "pop3", "autoconfig", "ftp", "cpanel", "webmail", "autodiscover"}

PALETTE = [
    "#2563eb", "#e74c3c", "#3498db", "#1abc9c", "#f39c12",
    "#16a085", "#e67e22", "#c0392b", "#9b59b6", "#2980b9",
    "#27ae60", "#d35400", "#8e44ad", "#2ecc71", "#e91e63",
]

DEFAULT_ICON_SVG = (
    '<path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z'
    "m-1 17.93c-3.95-.49-7-3.85-7-7.93 0-.62.08-1.21.21-1.79L9 15v1c0 1.1.9 2 2 2v1.93z"
    "m6.9-2.54c-.26-.81-1-1.39-1.9-1.39h-1v-3c0-.55-.45-1-1-1H8v-2h2c.55 0 1-.45 1-1V7"
    "h2c1.1 0 2-.9 2-2v-.41c2.93 1.19 5 4.06 5 7.41 0 2.08-.8 3.97-2.1 5.39z\"/>"
)


def stable_color(subdomain: str) -> str:
    h = int(hashlib.md5(subdomain.encode()).hexdigest(), 16)
    return PALETTE[h % len(PALETTE)]


class DiscoveryError(Exception):
    """The inventory was unavailable or incomplete."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_dns_records(token: str, zone_id: str) -> list[dict]:
    if not token or not re.fullmatch(r"[0-9a-fA-F]{32}", zone_id):
        raise DiscoveryError("Set CLOUDFLARE_DNS_TOKEN and CLOUDFLARE_ZONE_ID.")
    endpoint = f"https://api.cloudflare.com/client/v4/zones/{zone_id}/dns_records"
    records = []
    opener = build_opener(NoRedirect())
    cursor = ""
    seen_cursors = {cursor}
    while True:
        query = urlencode({"cursor": cursor, "per_page": 100, "order": "name"})
        request = Request(f"{endpoint}?{query}", headers={
            "Authorization": f"Bearer {token}", "Accept": "application/json",
        })
        try:
            with opener.open(request, timeout=20) as response:
                data = json.load(response)
            info = data["result_info"]
            batch = data["result"]
            if data["success"] is not True or not isinstance(batch, list) or not isinstance(info, dict):
                raise ValueError
            if "page" in info or "total_pages" in info:
                raise ValueError  # An unexpected offset response may be incomplete.
            next_cursor = info.get("cursor")
            if next_cursor is not None and (
                not isinstance(next_cursor, str) or not next_cursor or
                next_cursor in seen_cursors or not batch or len(seen_cursors) >= 1000
            ):
                raise ValueError
            if any(not isinstance(record, dict) or not isinstance(record.get("name"), str)
                   or not isinstance(record.get("type"), str)
                   or not isinstance(record.get("tags", []), list) for record in batch):
                raise ValueError
        except (URLError, OSError, ValueError, KeyError, TypeError):
            # Never print headers, raw responses, record names, or provider credentials.
            raise DiscoveryError("Cloudflare DNS lookup failed or returned an incomplete inventory.") from None
        records.extend(batch)
        if next_cursor is None:
            break
        cursor = next_cursor
        seen_cursors.add(cursor)
    if not any(r["name"].rstrip(".").lower() == DOMAIN or
               r["name"].rstrip(".").lower().endswith(f".{DOMAIN}") for r in records):
        raise DiscoveryError("No records found for the expected zone.")
    return records


LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def excluded_labels(value: str) -> set[str]:
    if not value.strip():
        raise DiscoveryError("Set HOMEPAGE_EXCLUDE to a JSON array of private labels.")
    try:
        labels = json.loads(value.lower())
    except ValueError:
        labels = None
    if not isinstance(labels, list) or not all(
        isinstance(label, str) and LABEL.fullmatch(label) for label in labels
    ):
        raise DiscoveryError("Invalid HOMEPAGE_EXCLUDE. Use a JSON array of labels.")
    return set(labels)


def public_hosts(records: list[dict], excluded: set[str]) -> list[str]:
    names = set()
    blocked = EXCLUDE | excluded
    for record in records:
        name = record["name"].rstrip(".").lower()
        if not name.endswith(f".{DOMAIN}"):
            continue
        label = name.removesuffix(f".{DOMAIN}")
        if not LABEL.fullmatch(label):
            continue
        if record.get("comment") == "homepage:private" or "homepage:private" in record.get("tags", []):
            blocked.add(label)
        if record["type"] in {"A", "AAAA", "CNAME"}:
            names.add(label)
    return sorted(f"{label}.{DOMAIN}" for label in names - blocked)


def summary(message: str) -> None:
    print(message, flush=True)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as output:
            output.write(message + "\n")


def without_timestamp(html: str) -> str:
    return re.sub(r"(?<=自动生成于 )\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC(?=</p>)", "", html)


def build_card(subdomain: str, meta: dict) -> str:
    info = meta.get(subdomain, {})
    name = info.get("name", subdomain.split(".")[0])
    color = info.get("color", stable_color(subdomain))
    icon_svg = info.get("icon_svg", DEFAULT_ICON_SVG)
    return f"""\
            <a href="https://{subdomain}" class="card">
                <div class="icon" style="background-color: {color};">
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="white">
                        {icon_svg}
                    </svg>
                </div>
                <div class="domain-name">{name}</div>
                <div class="full-domain">{subdomain}</div>
            </a>"""


def render(subdomains: list[str], meta: dict) -> str:
    cards = "\n\n".join(build_card(s, meta) for s in subdomains)
    now = datetime.now(UTC)
    year = now.year
    updated = now.strftime("%Y-%m-%d %H:%M UTC")
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>lfkdsk.org 功能合集 </title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Oxygen, Ubuntu, Cantarell, 'Open Sans', 'Helvetica Neue', sans-serif;
            background-color: #f5f5f7;
            color: #1d1d1f;
            margin: 0;
            padding: 0;
            line-height: 1.5;
        }}
        .container {{
            max-width: 800px;
            margin: 0 auto;
            padding: 40px 20px;
        }}
        header {{
            text-align: center;
            margin-bottom: 50px;
        }}
        h1 {{
            font-size: 48px;
            font-weight: 600;
            margin-bottom: 10px;
        }}
        .subtitle {{
            font-size: 20px;
            font-weight: 400;
            color: #86868b;
            margin-bottom: 30px;
        }}
        .grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
            gap: 20px;
        }}
        .card {{
            background-color: white;
            border-radius: 18px;
            overflow: hidden;
            box-shadow: 0 4px 20px rgba(0, 0, 0, 0.05);
            transition: all 0.3s ease;
            display: flex;
            flex-direction: column;
            align-items: center;
            padding: 25px 15px;
            text-decoration: none;
            color: inherit;
        }}
        .card:hover {{
            transform: translateY(-5px);
            box-shadow: 0 8px 25px rgba(0, 0, 0, 0.1);
        }}
        .icon {{
            width: 60px;
            height: 60px;
            border-radius: 13px;
            margin-bottom: 15px;
            display: flex;
            align-items: center;
            justify-content: center;
        }}
        .icon svg {{
            width: 60%;
            height: 60%;
        }}
        .domain-name {{
            font-size: 17px;
            font-weight: 600;
            margin-bottom: 5px;
        }}
        .full-domain {{
            font-size: 14px;
            color: #86868b;
        }}
        footer {{
            text-align: center;
            margin-top: 50px;
            color: #86868b;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>lfkdsk.org</h1>
            <div class="subtitle">公开子域名</div>
        </header>

        <div class="grid">
{cards}
        </div>

        <footer>
            <p>&copy; {year} lfkdsk.org. 保留所有权利。</p>
            <p style="font-size:12px;">自动生成于 {updated}</p>
        </footer>
    </div>
</body>
</html>
"""


def main() -> int:
    meta = json.loads(META_FILE.read_text(encoding="utf-8"))
    try:
        excluded = excluded_labels(os.environ.get("HOMEPAGE_EXCLUDE", ""))
        records = fetch_dns_records(
            os.environ.get("CLOUDFLARE_DNS_TOKEN", ""),
            os.environ.get("CLOUDFLARE_ZONE_ID", ""),
        )
    except DiscoveryError as exc:
        summary(f"{exc} Previous homepage retained.")
        return 1

    hosts = set(public_hosts(records, excluded))
    previous = OUTPUT_FILE.read_text(encoding="utf-8") if OUTPUT_FILE.exists() else ""
    old_hosts = set(re.findall(r'<div class="full-domain">([^<]+)</div>', previous))
    summary(f"Public cards: {len(old_hosts)} → {len(hosts)} "
            f"(+{len(hosts - old_hosts)}, -{len(old_hosts - hosts)}).")
    html = render(sorted(hosts), meta)
    if previous and without_timestamp(previous) == without_timestamp(html):
        summary("Public DNS list unchanged; no page update.")
        return 0
    OUTPUT_FILE.write_text(html, encoding="utf-8")
    summary("Public DNS list changed; generated a page for review.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
