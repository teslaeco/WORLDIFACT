from unittest import TestCase, main
from urllib.request import Request

from check_public_pages import ORIGIN, SUPPORT, RedirectPolicy, inspect_page


def page(kind, content):
    return (f"<html><title>WORLDIFACT Studio</title><body><main data-studio-page='{kind}'>"
            f"<h1>WORLDIFACT Studio</h1><p>{content}</p></main></body></html>")


class ListingTests(TestCase):
    def test_four_intended_documents(self):
        for kind, body in {"product": "GLB / animated PNG",
                           "privacy": "Privacy. Account data. support@worldifact.com",
                           "terms": "Warunki pilota. support@worldifact.com"}.items():
            with self.subTest(kind=kind):
                inspect_page(kind, 200, "text/html", page(kind, body))
        inspect_page("support", 200, "text/html",
                     "<title>Issues · teslaeco/WORLDIFACT · GitHub</title>")

    def test_generic_homepage_and_wrong_html_fail(self):
        home = page("product", "Build GLB and PNG in Studio")
        for kind, code, media, html in [
                ("product", 404, "text/html", home),
                ("product", 200, "application/json", home),
                ("privacy", 200, "text/html", home),
                ("terms", 200, "text/html", page("terms", "Terms")),
                ("privacy", 200, "text/html", page("privacy", "Account support@worldifact.com")),
                ("support", 200, "text/html", "<title>Sign in · GitHub</title>")]:
            with self.subTest(kind=kind, code=code, media=media):
                with self.assertRaises(ValueError):
                    inspect_page(kind, code, media, html)

    def test_visible_draft_heading_missing_contact_and_hidden_content(self):
        for text in ["Review draft", "Wersja robocza", "Unpublished", "Szkic do zatwierdzenia"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                inspect_page("privacy", 200, "text/html",
                             page("privacy", f"Privacy. Account. support@worldifact.com {text}"))
        for html in [page("product", "GLB <span hidden>PNG</span>"),
                     page("privacy", "Privacy. Account data."),
                     page("product", "GLB PNG").replace("<h1>", "<p>").replace("</h1>", "</p>")]:
            with self.assertRaises(ValueError):
                inspect_page("privacy" if "privacy" in html else "product", 200, "text/html", html)

    def test_redirect_scope(self):
        policy = RedirectPolicy()
        source = Request(ORIGIN + "/privacy")
        params = (source, None, 301, "Moved", {})
        self.assertEqual(policy.redirect_request(*params, ORIGIN + "/privacy/").full_url,
                         ORIGIN + "/privacy/")
        for target in [SUPPORT, ORIGIN + "/", ORIGIN + "/login", ORIGIN + "/privacy/?code=x"]:
            with self.subTest(target=target), self.assertRaises(ValueError):
                policy.redirect_request(*params, target)


if __name__ == "__main__":
    main()
