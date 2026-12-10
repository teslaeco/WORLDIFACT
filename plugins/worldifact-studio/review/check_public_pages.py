#!/usr/bin/env python3
"""Check published Studio listing pages anonymously. Exit 1 if any check fails."""

from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
import re
import sys

ORIGIN = "https://studio-pilot.worldifact.com"
SUPPORT = "https://github.com/teslaeco/WORLDIFACT/issues"
TARGETS = {"product": ORIGIN + "/", "privacy": ORIGIN + "/privacy",
           "terms": ORIGIN + "/terms", "support": SUPPORT}
MAX_BYTES = 2 * 1024 * 1024
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
SKIP = {"script", "style", "template", "noscript", "svg"}
DRAFT = re.compile(r"\b(?:draft|unpublished|placeholder|coming soon|internal review only|"
                   r"szkic\w*|do akceptacji|do zatwierdzenia|nieopublikowan\w*|"
                   r"wersj[ae] robocz\w*)\b", re.I)
CONTENT = {
    "product": (r"\bGLB\b", r"\b(?:A?PNG)\b"),
    "privacy": (r"privacy|prywatnoś", r"\b(?:data|account\w*|kont\w*|dan\w*)\b",
                r"support@worldifact\.com"),
    "terms": (r"\bterms\b|warunk", r"pilot|demonstrac|demo\b", r"support@worldifact\.com"),
}


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.mains = []
        self.text = {key: [] for key in ("main", "h1", "title", "body")}
        self.draft_attribute = False

    def handle_starttag(self, tag, attributes):
        if tag in VOID:
            return
        attrs = dict(attributes)
        hidden = (bool(self.stack and self.stack[-1][1]) or tag in SKIP or
                  "hidden" in attrs or attrs.get("aria-hidden") == "true")
        self.stack.append((tag, hidden))
        if not hidden and tag == "main":
            self.mains.append(attrs.get("data-studio-page"))
        if not hidden and attrs.get("data-review-status") == "draft":
            self.draft_attribute = True

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not self.stack or self.stack[-1][1]:
            return
        ancestors = {tag for tag, _ in self.stack}
        for name in ancestors.intersection(self.text):
            if name != "h1" or "main" in ancestors:
                self.text[name].append(data)

    def value(self, key):
        return " ".join(" ".join(self.text[key]).split())


def inspect_page(kind, status, media_type, html):
    if status != 200:
        raise ValueError(f"HTTP {status}")
    if media_type != "text/html":
        raise ValueError("expected HTML")
    page = PageText()
    page.feed(html)
    page.close()
    if kind == "support":
        if not re.fullmatch(r"Issues\s*·\s*teslaeco/WORLDIFACT\s*·\s*GitHub",
                            page.value("title"), re.I):
            raise ValueError("expected the WORLDIFACT repository Issues page")
        return
    if page.mains != [kind]:
        raise ValueError(f"expected one visible main with data-studio-page={kind!r}")
    if page.draft_attribute or DRAFT.search(page.value("title") + " " + page.value("body")):
        raise ValueError("page carries a draft marker")
    body = page.value("main")
    if not page.value("h1") or "worldifact studio" not in body.casefold():
        raise ValueError("Studio identity or main heading missing")
    if any(not re.search(pattern, body, re.I) for pattern in CONTENT[kind]):
        raise ValueError(f"missing recognizable {kind} content")


class RedirectPolicy(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A static host may canonicalize /privacy to /privacy/. All other
        # redirects, including sign-in, query strings and other hosts, stop here.
        if req.full_url in (TARGETS["privacy"], TARGETS["terms"]) and newurl == req.full_url + "/":
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        raise ValueError("unexpected redirect")


def run():
    opener = build_opener(RedirectPolicy())
    failed = False
    for kind, url in TARGETS.items():
        try:
            request = Request(url, headers={"Accept": "text/html",
                                            "User-Agent": "WORLDIFACT-readiness/1.0"})
            with opener.open(request, timeout=12) as res:
                raw = res.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise ValueError("page exceeds size limit")
                inspect_page(kind, res.status, res.headers.get_content_type(),
                             raw.decode("utf-8", errors="replace"))
        except (HTTPError, URLError, OSError, ValueError) as exc:
            if isinstance(exc, HTTPError):
                message = f"HTTP {exc.code}"
                exc.close()
            elif isinstance(exc, ValueError):
                message = str(exc)
            else:
                message = f"network error ({type(exc).__name__})"
            print(f"FAIL {kind} {url} — {message}")
            failed = True
        else:
            print(f"PASS {kind} {url}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(run())
