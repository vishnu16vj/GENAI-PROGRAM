import sys
import requests
from bs4 import BeautifulSoup

URL = "https://www.bbc.com/news"

# Send a standard browser User-Agent to avoid being blocked
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    )
}


def fetch_headlines(url: str, limit: int = 5) -> list[str]:
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
    except requests.RequestException as e:
        print(f"Network error while fetching {url}: {e}", file=sys.stderr)
        return []

    if response.status_code != 200:
        print(
            f"Failed to fetch page. HTTP status code: {response.status_code}",
            file=sys.stderr,
        )
        return []

    soup = BeautifulSoup(response.text, "html.parser")

    # On bbc.com/news, story cards use h2 tags with data-testid="card-headline"
    headline_tags = soup.select('h2[data-testid="card-headline"]')

    headlines = []
    seen = set()

    for tag in headline_tags:
        text = tag.get_text(strip=True)
        # Skip empty strings and duplicates
        if text and text not in seen:
            seen.add(text)
            headlines.append(text)
            if len(headlines) == limit:
                break

    return headlines


def main():
    headlines = fetch_headlines(URL, limit=5)

    if not headlines:
        print("No headlines found. The site's HTML structure may have changed.")
        return

    for index, headline in enumerate(headlines, start=1):
        print(f"{index}. {headline}")

    if len(headlines) < 5:
        print(f"\nNote: Only {len(headlines)} headline(s) were found.")


if __name__ == "__main__":
    main()