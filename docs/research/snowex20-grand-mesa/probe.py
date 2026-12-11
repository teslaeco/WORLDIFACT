"""Inspect the public SnowEx20 catalog and anonymously probe data links."""
import json
from collections import Counter
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

CATALOG = "https://cmr.earthdata.nasa.gov/search/granules.json?short_name=SNEX20_GM_SP&page_size=2000"

def main():
    with urlopen(CATALOG, timeout=45) as response:
        entries = json.load(response)["feed"]["entry"]
    counts = Counter()
    samples = {}
    for entry in entries:
        title = entry["title"]
        kind = "summary_" + title.split("Summary_")[1].split("_")[0] if "Summary_" in title else "pit"
        counts[kind] += 1
        for link in entry.get("links", []):
            url = link["href"]
            if "/data#" in link.get("rel", "") and url.startswith("https:"):
                samples.setdefault(kind, (title, url))
                break
    print(json.dumps(dict(counts), sort_keys=True))
    for kind, (title, url) in sorted(samples.items()):
        try:
            with urlopen(Request(url, headers={"Range": "bytes=0-255"}), timeout=45) as response:
                status, host = response.status, urlsplit(response.url).hostname
        except HTTPError as error:
            status, host = error.code, urlsplit(error.url).hostname
        print(json.dumps([kind, title, url, status, host]))

if __name__ == "__main__":
    main()
