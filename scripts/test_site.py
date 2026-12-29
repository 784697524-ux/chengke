"""Check the Chengke static release offline without executing HTML or JavaScript.

Run from the checkout root with python3 -IB scripts/test_site.py, or pass
the extracted site's directory as the first argument. Only the four site
entry files and assets/ are release inputs, never the whole Git checkout.
"""
import json
import re
import struct
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

PAGE = "本地生活AI获客系统官网.html"
DATA = "city-growth-engine-data.json"
SCRIPT = "city-growth-engine-data.js"
ENTRY = ("index.html", PAGE, DATA, SCRIPT)
VIDEO = {".mp4", ".m4v"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".svg"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "repeated JSON key")
        result[key] = value
    return result


def invalid_constant(value):
    raise ValueError("non-finite numeric input")


def inspect_movie(path):
    # ISO Base Media structure, no external tools and no decoding.
    end = path.stat().st_size
    seen = set()
    with path.open("rb") as f:
        while f.tell() < end:
            pos = f.tell()
            require(end - pos >= 8, "truncated video box")
            size, kind = struct.unpack(">I4s", f.read(8))
            if pos == 0:
                require(kind == b"ftyp", "expected MP4/M4V header")
            if size == 1:
                require(end - pos >= 16, "missing 64-bit video length")
                size = struct.unpack(">Q", f.read(8))[0]
            elif not size:
                size = end - pos
            require(f.tell() <= pos + size <= end, "invalid or truncated video")
            if kind in {b"ftyp", b"moov", b"mdat"}:
                require(pos + size > f.tell(), "empty video box")
                seen.add(kind)
            f.seek(pos + size)
    require({b"ftyp", b"moov", b"mdat"} <= seen, "missing MP4/M4V metadata or media")


def inspect_picture(path):
    ext = path.suffix.lower()
    with path.open("rb") as f:
        header = f.read(24)
        if ext == ".png":
            require(len(header) == 24 and header[:8] == b"\x89PNG\r\n\x1a\n"
                    and header[12:16] == b"IHDR"
                    and min(struct.unpack(">II", header[16:24])) > 0, "invalid PNG")
            f.seek(-8, 2)
            require(f.read(4) == b"IEND", "truncated PNG")
        elif ext in {".jpg", ".jpeg"}:
            f.seek(-2, 2)
            require(header.startswith(b"\xff\xd8\xff") and f.read(2) == b"\xff\xd9", "invalid JPEG")
        elif ext == ".webp":
            require(header[:4] == b"RIFF" and header[8:12] == b"WEBP", "invalid WebP")
        elif ext == ".svg":
            require(path.stat().st_size < 2 * 1024 * 1024, "SVG too large")
            text = path.read_text(encoding="utf-8")
            require("<!doctype" not in text.lower(), "unexpected SVG declaration")
            root = ElementTree.fromstring(text)
            require(root.tag.split("}")[-1] == "svg", "invalid SVG")
            for node in root.iter():
                require(node.tag.split("}")[-1].lower() not in {"script", "foreignobject"},
                        "active SVG content")
                for attr, value in node.attrib.items():
                    key = attr.lower().split("}")[-1]
                    require(not key.startswith("on"), "active SVG attribute")
                    if key == "href":
                        require(value.startswith("#"), "nonlocal SVG resource")


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.ids, self.fragments, self.paths = set(), set(), set()
        self.mobile = False
        self.refresh = []
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        att = dict(attrs)
        if "id" in att:
            require(att["id"] not in self.ids, "duplicate element ID")
            self.ids.add(att["id"])
        if tag == "meta":
            if att.get("name") == "viewport":
                self.mobile = "width=device-width" in att.get("content", "").replace(" ", "")
            if att.get("http-equiv", "").lower() == "refresh":
                self.refresh.append(att.get("content", ""))
        require(tag != "base", "unexpected base URL")
        for attr in ("src", "poster", "href"):
            url = att.get(attr)
            if not url:
                continue
            if tag == "a" and attr == "href":
                if url.startswith("#"):
                    self.fragments.add(url[1:])
                    continue
                if urlsplit(url).scheme in {"https", "http", "tel", "mailto"}:
                    continue
            if url.startswith("./"):
                url = url[2:]
            self.paths.add(url.split("?", 1)[0].split("#", 1)[0])


def check(root):
    root = Path(root).resolve()
    assets = root / "assets"
    require(assets.is_dir() and not assets.is_symlink(), "missing or linked assets directory")
    names = set(ENTRY)
    for path in assets.rglob("*"):
        require(not path.is_symlink() and not path.name.startswith("."), "linked or hidden asset")
        if not path.is_dir():
            require(path.is_file() and path.suffix.lower() in VIDEO | IMAGE, "unexpected asset")
            names.add(path.relative_to(root).as_posix())
    require(len({x.casefold() for x in names}) == len(names), "case-insensitive path collision")
    for name in sorted(names):
        path = root / name
        require(path.is_file() and not path.is_symlink() and path.resolve() == path,
                "missing or linked release file")
        require(path.stat().st_size > 0, "empty release input")
        if name in ENTRY:
            require(path.stat().st_size <= 4 * 1024 * 1024, "oversized page input")
        elif path.suffix.lower() in VIDEO:
            inspect_movie(path)
        else:
            inspect_picture(path)
    text = {n: (root / n).read_text(encoding="utf-8") for n in ENTRY}
    idx, page = Page(text["index.html"]), Page(text[PAGE])
    require(idx.mobile and page.mobile, "viewport metadata missing")
    require(idx.paths == {PAGE} and len(idx.refresh) == 1
            and re.fullmatch(r"0\s*;\s*url\s*=\s*(?:\./)?" + re.escape(PAGE),
                             idx.refresh[0], re.I), "homepage redirect mismatch")
    require(not page.refresh and page.fragments <= page.ids, "unexpected redirect or broken anchor")
    require(SCRIPT in page.paths and re.search(r"""fetch\(\s*["']city-growth-engine-data\.json["']""",
                                             text[PAGE]), "JSON or offline data loader missing")
    require("promo-video" in page.ids and "video-grid" in page.ids, "video containers missing")
    require(re.search(r"@media[^{}]*max-width\s*:\s*\d+px", text[PAGE]), "mobile CSS missing")
    data = json.loads(text[DATA], object_pairs_hook=load_pairs, parse_constant=invalid_constant)
    assignment = re.fullmatch(r"\s*window\.CITY_GROWTH_ENGINE_DATA\s*=\s*(\{.*\})\s*;?\s*",
                              text[SCRIPT], re.S)
    require(assignment is not None and
            json.loads(assignment[1], object_pairs_hook=load_pairs, parse_constant=invalid_constant) == data,
            "online JSON and offline JS must contain the same data")
    require(data["brand"]["headline"] and data["contact"]["phone"], "missing brand or contact")
    refs = set(page.paths)
    refs.add(data["contact"]["qr"])
    for case in data["cases"]:
        refs.add(case["image"])
        for item in case["links"]:
            link = item["url"]
            require(urlsplit(link).scheme in {"https", "http"} and urlsplit(link).hostname
                    and not re.search(r"""[\s"'<>`]""", link), "invalid case link")
    movies = [data["heroVideo"], *data["videos"]]
    for key, allowed in (("file", VIDEO), ("thumb", IMAGE)):
        paths = {row[key] for row in movies}
        require(len(paths) == len(movies) and len(movies) >= 8, "missing or repeated video/thumbnail")
        for name in paths:
            require(name.startswith("assets/") and Path(name).suffix.lower() in allowed,
                    "video or thumbnail must be a local asset")
        refs.update(paths)
    refs.update(re.findall(r"""assets/[^"'<>\s)]+""", text[PAGE] + text[DATA]))
    require(refs <= names, "missing page resource or unapproved external source")
    print("Static checks passed:", len(names), "files,", len(movies), "videos with thumbnails")
    return sorted(names)


def prepare(root):
    """Make the online release from the canonical JSON. Never write through links."""
    root = Path(root).resolve()
    source = root / DATA
    path = root / SCRIPT
    require(source.is_file() and not source.is_symlink() and source.stat().st_size <= 4*1024**2,
            "invalid input data")
    require(not path.is_symlink(), "unexpected linked destination")
    raw = source.read_text(encoding="utf-8").strip()
    json.loads(raw, object_pairs_hook=load_pairs, parse_constant=invalid_constant)
    generated = ("window.CITY_GROWTH_ENGINE_DATA = " + raw + ";\n").encode("utf-8")
    if not path.exists() or path.read_bytes() != generated:
        path.write_bytes(generated)
    return check(root)


if __name__ == "__main__":
    args = sys.argv[1:]
    build = "--prepare" in args
    args = [a for a in args if a != "--prepare"]
    (prepare if build else check)(args[0] if args else ".")
