"""Verify the manual's links against the actual localized MkDocs output."""

import argparse
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

import yaml


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.duplicates = set()
        self.links = []
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for key in {attrs.get("id"), attrs.get("name") if tag == "a" else None}:
            if key:
                if key in self.ids:
                    self.duplicates.add(key)
                self.ids.add(key)
        if tag in ("a", "area") and attrs.get("href"):
            self.links.append((self.getpos()[0], attrs["href"]))


def check_site(root, site_url):
    files = {
        path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()
    }
    if "index.html" not in files:
        yield "Missing site index.html"
        return
    base = site_url.rstrip("/") + "/"
    host = urlsplit(base).netloc
    anchors = {}
    references = []
    for name in sorted(files):
        if (
            not name.endswith(".html")
            or "superpowers" in name.split("/")
            or name == "404.html"
        ):
            continue
        page = Page(root / name)
        anchors[name] = page.ids
        for key in sorted(page.duplicates):
            yield f"{name}: duplicate anchor #{key}"
        origin = urljoin(base, name.removesuffix("index.html"))
        for line, href in page.links:
            target = urlsplit(urljoin(origin, href))
            if target.scheme not in ("http", "https") or target.netloc != host:
                continue
            path = unquote(target.path).lstrip("/")
            if not path or path.endswith("/"):
                path += "index.html"
            elif path not in files and path + "/index.html" in files:
                path += "/index.html"
            fragment = unquote(target.fragment).split(":~:text=", 1)[0]
            if path not in files:
                yield f"{name}:{line}: missing destination {href}"
            elif fragment and path.endswith(".html") and fragment.lower() != "top":
                references.append((name, line, href, path, fragment))

    for name, line, href, path, fragment in references:
        if path not in anchors:
            # A manual page can link to a design spec outside the manual navigation.
            anchors[path] = Page(root / path).ids
        if fragment not in anchors[path]:
            yield f"{name}:{line}: missing anchor {href}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    args = parser.parse_args()
    config = Path(__file__).resolve().parents[2] / "mkdocs.yml"
    # The fork publishes no manual site: any base resolves the relative links the same way.
    url = (
        yaml.safe_load(config.read_text(encoding="utf-8")).get("site_url")
        or "https://docs.invalid/"
    )
    errors = list(check_site(args.site, url))
    for error in errors:
        print(error)
    print(f"Manual link and anchor errors: {len(errors)}")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
