import os
import re
import requests
from bs4 import BeautifulSoup

URL = "https://agritech.tnau.ac.in/expert_system/paddy/Schemes.html"
OUTPUT_PATH = os.path.join("data", "tn_paddy_schemes.md")


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def html_table_to_markdown(table) -> str:
    rows = []
    for tr in table.find_all("tr"):
        cells = [clean_text(td.get_text(" ")) for td in tr.find_all(["th", "td"])]
        if any(cells):
            rows.append(cells)

    if not rows:
        return ""

    max_cols = max(len(r) for r in rows)
    normalized = [r + [""] * (max_cols - len(r)) for r in rows]

    header = "| " + " | ".join(normalized[0]) + " |"
    separator = "| " + " | ".join(["---"] * max_cols) + " |"
    body = ["| " + " | ".join(r) + " |" for r in normalized[1:]]
    return "\n".join([header, separator] + body)


def scrape_tnau_schemes():
    os.makedirs("data", exist_ok=True)
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
    }

    print(f"Fetching {URL} ...")
    response = requests.get(URL, headers=headers, timeout=30)
    response.raise_for_status()
    response.encoding = response.apparent_encoding or "utf-8"

    soup = BeautifulSoup(response.text, "html.parser")

    for tag in soup(["script", "style", "noscript", "iframe"]):
        tag.decompose()

    md_lines = [
        "# Tamil Nadu Paddy Agricultural Schemes (TNAU Agritech Portal)",
        "",
        f"**Source:** {URL}",
        "",
    ]

    body = soup.body if soup.body else soup
    seen_tables = set()

    for elem in body.find_all(["h1", "h2", "h3", "h4", "table", "p", "li"]):
        if elem.name != "table" and elem.find_parent("table") is not None:
            continue

        if elem.name in ["h1", "h2", "h3", "h4"]:
            text = clean_text(elem.get_text())
            if text:
                level = "#" * int(elem.name[1])
                md_lines.extend(["", f"{level} {text}", ""])

        elif elem.name == "table":
            if elem.find_parent("table") is not None:
                continue
            table_id = id(elem)
            if table_id not in seen_tables:
                seen_tables.add(table_id)
                md_table = html_table_to_markdown(elem)
                if md_table:
                    md_lines.extend(["", md_table, ""])

        elif elem.name == "p":
            text = clean_text(elem.get_text())
            if len(text) > 15:
                md_lines.append(text)
                md_lines.append("")

        elif elem.name == "li":
            text = clean_text(elem.get_text())
            if text and text.lower() not in {"home", "about us", "contact us", "top"}:
                md_lines.append(f"- {text}")

    cleaned_md = "\n".join(md_lines)
    cleaned_md = re.sub(r"\n{3,}", "\n\n", cleaned_md)

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        f.write(cleaned_md)

    print(f"Saved cleaned Markdown to {OUTPUT_PATH} ({len(cleaned_md):,} chars).")


if __name__ == "__main__":
    scrape_tnau_schemes()
