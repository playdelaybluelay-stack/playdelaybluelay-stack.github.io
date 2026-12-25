"""Obsidian 노트 중 `publish: true`인 것만 블로그 글(src/content)로 옮긴다.

볼트를 봐야 아는 것(링크, 임베드, 첨부 이미지, 주석, 개인정보)을 여기서 처리한다.
모양에 관한 문법은 src/lib/remark-obsidian.ts가 맡는다.

python3 scripts/publish.py           미리보기
python3 scripts/publish.py --write   파일 쓰기
"""
import argparse
import html
import json
import re
import shutil
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, namedtuple
from pathlib import Path
from urllib.parse import unquote


class PublishError(Exception):
    pass


ALLOWED_KINDS = ("설계", "트러블슈팅", "회고", "개념")
OBSIDIAN_ONLY = {"categories", "author", "topics", "status", "created", "url", "language"}
OUTPUT_KEYS = ("title", "date", "description", "category", "tags", "project", "milestone", "book", "book_author")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"}

FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)((?:(?!\n[ \t]*\n).)*?[^`])\1(?!`)", re.S)
COMMENT = re.compile(r"%%.*?%%", re.S)
EMBED = re.compile(r"!\[\[([^\]]+)\]\]")
WIKILINK = re.compile(r"(?<!!)\[\[([^\]]+)\]\]")
MD_IMAGE = re.compile(r'!\[([^\]]*)\]\(<?([^)\s>]+)>?(?:\s+"[^"]*")?\)')
MD_NOTE_LINK = re.compile(r"(?<!!)\[([^\]]*)\]\(<?([^)\s>#]+\.md)(#[^)\s>]*)?>?\)")
FOOTNOTE = re.compile(r"\[\^([^\]\s]+)\]")
TAG = re.compile(r"(?:^|(?<=\s))#([\w/-]+)", re.M)
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
BLOCK_EMBED = re.compile(r"([ \t>]*)((?:[-*+]|\d+[.)])[ \t]+)?!\[\[([^\]]+)\]\][ \t]*")


# ---- front matter ----

def _scalar(raw):
    raw = raw.strip()
    if raw == "":
        return None
    if raw in ("true", "false"):
        return raw == "true"
    if raw.startswith('"'):
        return json.loads(raw)
    if raw.startswith("'") and raw.endswith("'"):
        return raw[1:-1]
    if raw.startswith("[") and raw.endswith("]"):
        return [_scalar(x) for x in raw[1:-1].split(",") if x.strip()]
    return raw


def parse_note(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end == -1:
        raise PublishError("front matter가 닫히지 않았다")
    lines = text[4:end].split("\n")
    body = text[end + 4:].removeprefix("\n")
    meta, i = {}, 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line.strip():
            continue
        key, sep, rest = line.partition(":")
        if not sep or line[0].isspace():
            raise PublishError(f"front matter를 읽을 수 없다: {line!r}")
        key = key.strip()
        nested = []
        while i < len(lines) and lines[i][:1].isspace():
            nested.append(lines[i].strip())
            i += 1
        if key in OBSIDIAN_ONLY:
            continue
        if nested:
            if rest.strip() or not all(n.startswith("- ") for n in nested if n):
                raise PublishError(f"지원하지 않는 front matter 형태: {key}")
            meta[key] = [_scalar(n[2:]) for n in nested if n]
        else:
            meta[key] = _scalar(rest)
    return meta, body


def to_front_matter(meta: dict, fallback_title: str) -> str:
    values = dict(meta)
    values["title"] = meta.get("title") or fallback_title
    values["date"] = meta.get("published")
    values["category"] = meta.get("kind")
    out = ["---"]
    for key in OUTPUT_KEYS:
        v = values.get(key)
        if v in (None, "", []):
            continue
        if key == "date":
            out.append(f"date: {v}")
        else:
            out.append(f"{key}: {json.dumps(v, ensure_ascii=False)}")
    out.append("generated: obsidian")
    out.append("---")
    return "\n".join(out) + "\n"


# ---- safety ----

SAFETY_PATTERNS = (
    ("이메일", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("전화번호", re.compile(r"\b01[016789][-. ]?\d{3,4}[-. ]?\d{4}\b")),
    ("로컬 경로", re.compile(r"/Users/[^/\s]+|(?<![\w.])~/")),
    ("사설 IP", re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")),
    ("토큰", re.compile(
        r"sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{20,}"
        r"|AKIA[0-9A-Z]{16}|xox[abprs]-[A-Za-z0-9-]+|-----BEGIN"
    )),
)


def load_denylist(vault: Path) -> list[str]:
    path = vault / ".publish-denylist"
    if not path.exists():
        return []
    words = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [w for w in words if w and not w.startswith("#")]


def _visible(s):
    """전각 문자를 반각으로 바꾸고 보이지 않는 문자(제로폭 공백 등)를 뺀다."""
    s = unicodedata.normalize("NFKC", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Cf")


def _squash(s):
    """차단어 비교용: 대소문자와 공백(줄바꿈 포함)을 무시한다."""
    return "".join(ch for ch in _visible(s).casefold() if not ch.isspace())


def check_safety(text: str, denylist: list[str], allowed_emails: set[str]) -> list[str]:
    problems = []
    lines = text.split("\n")
    # 렌더링하면 같은 글자가 되는 표기(전각, %40, &#64;)도 본다
    variants = [[_visible(line) for line in lines]]
    variants.append([_visible(html.unescape(unquote(line))) for line in variants[0]])
    for n in range(len(lines)):
        found = []
        for kind, pattern in SAFETY_PATTERNS:
            for line in dict.fromkeys(v[n] for v in variants):
                for m in pattern.finditer(line):
                    if (kind == "이메일" and m.group(0) in allowed_emails) or (kind, m.group(0)) in found:
                        continue
                    found.append((kind, m.group(0)))
                    problems.append(f"줄 {n + 1}: {kind} ({m.group(0)[:6]}…)")
    # 차단어는 줄을 이어 붙여 본다. Markdown은 줄바꿈 하나를 공백으로 렌더링한다
    for variant in variants:
        joined, line_of = [], []
        for n, line in enumerate(variant, 1):
            squashed = _squash(line)
            joined.append(squashed)
            line_of += [n] * len(squashed)
        joined = "".join(joined)
        for word in denylist:
            key, start = _squash(word), 0
            while key and (i := joined.find(key, start)) != -1:
                problem = f"줄 {line_of[i]}: 차단어 ({word})"
                if problem not in problems:
                    problems.append(problem)
                start = i + 1
    return problems


def svg_text(data: bytes) -> str:
    """SVG에서 화면에 글자로 보이는 부분만 꺼낸다. 폰트 데이터나 Excalidraw 원본은 뺀다."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise PublishError(f"SVG를 읽을 수 없다: {e}")
    texts = ("text", "title", "desc")
    return "\n".join("".join(el.itertext()) for el in root.iter() if el.tag.rpartition("}")[2] in texts)


# ---- body ----

def _nfc(s: str) -> str:
    # 파일 이름의 한글은 자모가 풀려 저장돼 있을 수 있다
    return unicodedata.normalize("NFC", s)


def heading_anchor(heading: str) -> str:
    """사이트가 제목에 붙이는 id(github-slugger)와 같은 값"""
    out = []
    for c in heading.strip().lower():
        category = unicodedata.category(c)
        if c == " ":
            out.append("-")
        elif c == "-" or category[0] in "LM" or category in ("Nd", "Nl", "Pc"):
            out.append(c)
    return "".join(out)


def _segments(body):
    """코드 펜스 안팎으로 나눈다: (코드인가, 글)"""
    buf, fence = [], None
    for line in body.split("\n"):
        m = FENCE.match(line)
        if fence is None and m:
            if buf:
                yield False, "\n".join(buf)
            buf, fence = [line], m.group(1)
        elif fence is not None and m and m.group(1) == fence:
            yield True, "\n".join([*buf, line])
            buf, fence = [], None
        else:
            buf.append(line)
    if buf:
        yield fence is not None, "\n".join(buf)


def _outside_code(body, fn):
    """코드 밖의 글에만 fn을 적용한다"""
    out = []
    for is_code, text in _segments(body):
        if not is_code:
            held = []

            def hold(m):
                held.append(m.group(0))
                return f"\0{len(held) - 1}\0"

            text = fn(INLINE_CODE.sub(hold, text))
            text = re.sub(r"\0(\d+)\0", lambda m: held[int(m.group(1))], text)
        out.append(text)
    return "\n".join(out)


def _strip_comments(body):
    def strip(text):
        text = COMMENT.sub("", text)
        if "%%" in text:
            raise PublishError("닫히지 않은 %% 주석이 있다")
        return text
    return _outside_code(body, strip)


def inline_tags(body: str) -> list[str]:
    found = []

    def collect(text):
        for tag in TAG.findall(text):
            if re.search(r"[^\d/_-]", tag) and tag not in found:
                found.append(tag)
        return text
    _outside_code(body, collect)
    return found


def _headings(body):
    """(줄 번호, 수준, id). 같은 제목이 또 나오면 사이트처럼 번호를 붙인다"""
    out, seen, n = [], Counter(), 0
    for is_code, text in _segments(body):
        for line in text.split("\n"):
            m = None if is_code else HEADING.match(line)
            if m:
                title = re.sub(r"\s\^[A-Za-z0-9-]+$", "", m.group(2))
                title = WIKILINK.sub(lambda w: w.group(1).split("|")[-1], title)
                title = re.sub(r"\[([^\]]*)\]\([^)]*\)|<[^>]+>", lambda w: w.group(1) or "", title)
                slug = heading_anchor(title)
                out.append((n, len(m.group(1)), f"{slug}-{seen[slug]}" if seen[slug] else slug))
                seen[slug] += 1
            n += 1
    return out


def _find_heading(body, heading):
    # Obsidian은 링크를 만들 때 제목의 일부 기호를 빼므로 글자만 비교한다
    def key(slug):
        return slug.replace("-", "")
    return next((h for h in _headings(body) if key(h[2]) == key(heading_anchor(heading))), None)


def _anchor(body, heading):
    if heading.startswith("^"):
        return heading
    found = _find_heading(body, heading) if body else None
    return found[2] if found else heading_anchor(heading)


def _excerpt(body, heading, label):
    """임베드한 제목이나 블록만 잘라 낸다"""
    lines = body.split("\n")
    if not heading.startswith("^"):
        found = _find_heading(body, heading)
        if found:
            start, level, _ = found
            end = next((n for n, lv, _ in _headings(body) if n > start and lv <= level), len(lines))
            return "\n".join(lines[start:end])
    else:
        mark = re.compile(rf"(?:^|[ \t]+)\{heading}[ \t]*$", re.M)
        paragraphs = [p for p in re.split(r"\n[ \t]*\n", body) if p.strip()]
        for i, paragraph in enumerate(paragraphs):
            if mark.search(paragraph):
                line = next(x for x in paragraph.split("\n") if mark.search(x))
                if re.match(r"\s*(?:[-*+]|\d+[.)])\s", line):
                    return mark.sub("", line).strip()
                return mark.sub("", paragraph).strip() or (paragraphs[i - 1] if i else "")
    raise PublishError(f"임베드한 위치를 찾을 수 없다: ![[{label}]]")


def _split_target(raw):
    """'폴더/노트#제목|별칭' → (노트, 제목, 별칭). 표 안에서는 |를 \\|로 쓴다"""
    target, _, alias = raw.replace("\\|", "|").partition("|")
    note, _, heading = target.partition("#")
    return _nfc(note.strip()).rsplit("/", 1)[-1], heading.rsplit("#", 1)[-1].strip(), alias.strip()


class _Converter:
    def __init__(self, link_map, find_attachment, notes):
        self.link_map, self.find_attachment, self.notes = link_map, find_attachment, notes
        self.assets = []

    def attach(self, name, label):
        name = _nfc(name).rsplit("/", 1)[-1]
        if name.lower().endswith(".excalidraw"):
            name += ".svg"
            missing = f"{label}: Excalidraw 그림을 같은 이름의 SVG로 내보내야 한다"
        else:
            missing = f"이미지를 찾을 수 없다: {name}"
        src = self.find_attachment(name)
        if src is None:
            raise PublishError(missing)
        asset = (src, re.sub(r"[ ()]", "-", name))
        if asset not in self.assets:
            self.assets.append(asset)
        return f"./{asset[1]}"

    def convert(self, body, stack, url):
        """url은 이 본문이 원래 있는 주소다. 발행하는 글 자신이면 빈 문자열"""
        body = _strip_comments(body)
        return _outside_code(body, lambda text: self.chunk(text, body, stack, url))

    def chunk(self, text, body, stack, url):
        def is_image(name):
            return Path(name).suffix.lower() in IMAGE_EXTS | {".excalidraw"}

        def md_image(m):
            name = unquote(m.group(2))
            if re.match(r"[a-zA-Z][\w+.-]*:|/", name) or not is_image(name):
                return m.group(0)
            return f"![{m.group(1)}]({self.attach(name, name)})"

        def image(m):
            name, _, alias = m.group(1).replace("\\|", "|").partition("|")
            if not is_image(name.strip()):
                return m.group(0)
            alt, _, size = alias.rpartition("|")
            if not re.fullmatch(r"\d+(?:x\d+)?", size.strip()):
                alt, size = alias, ""
            bar = "\\|" if "\\|" in m.group(1) else "|"
            return f"![{alt}{bar + size.strip() if size else ''}]({self.attach(name.strip(), m.group(1))})"

        def link(note, heading, alias):
            label = alias or note or heading.lstrip("^")
            target = url if not note else self.link_map.get(note)
            if target is None:
                return label
            if heading:
                target += "#" + _anchor(self.notes.get(note, ("", None))[0] if note else body, heading)
            return f"[{label}]({target})"

        def md_link(m):
            if re.match(r"[a-zA-Z][\w+.-]*:|/", m.group(2)):
                return m.group(0)
            note = _nfc(unquote(m.group(2))).removesuffix(".md").rsplit("/", 1)[-1]
            return link(note, unquote(m.group(3) or "").rsplit("#", 1)[-1], m.group(1))

        text = MD_IMAGE.sub(md_image, text)
        text = EMBED.sub(image, text)
        text = WIKILINK.sub(lambda m: link(*_split_target(m.group(1))), text)
        text = MD_NOTE_LINK.sub(md_link, text)
        return self.embeds(text, stack)

    def embeds(self, text, stack):
        """펼친 노트가 인용이나 목록 안에 있으면 줄마다 같은 앞머리를 붙인다"""
        out, lines = [], text.split("\n")
        for i, line in enumerate(lines):
            m = BLOCK_EMBED.fullmatch(line)
            if not m:
                out.append(EMBED.sub(lambda e: f"\n\n{self.note(e.group(1), stack)}\n\n", line))
                continue
            prefix, bullet, target = m.group(1), m.group(2) or "", m.group(3)
            inner = self.note(target, stack).split("\n")
            if not bullet and out and out[-1].strip(" \t>"):
                out.append(prefix.rstrip())
            rest = prefix + " " * len(bullet)
            out.append(prefix + bullet + inner[0])
            out += [(rest + x) if x else rest.rstrip() for x in inner[1:]]
            if i + 1 < len(lines) and lines[i + 1].strip(" \t>"):
                out.append(prefix.rstrip())
        return "\n".join(out)

    def note(self, raw, stack):
        name, heading, _ = _split_target(raw)
        if name not in self.notes:
            raise PublishError(f"공개하지 않은 노트나 지원하지 않는 파일은 펼칠 수 없다: ![[{raw}]]")
        body, problem = self.notes[name]
        if problem:
            raise PublishError(f"펼칠 노트 {name}에 문제가 있다: {problem}")
        if name in stack:
            raise PublishError("노트가 서로를 펼치고 있다: " + " → ".join([*stack, name]))
        body = _strip_comments(body)
        url = self.link_map.get(name, "")
        part = _excerpt(body, heading, raw) if heading else body
        if heading:
            # 잘라 낸 부분이 쓰는 각주의 설명도 함께 옮긴다
            for key in dict.fromkeys(FOOTNOTE.findall(part)):
                definition = re.search(rf"^\[\^{re.escape(key)}\]:.*$", body, re.M)
                if definition and definition.group(0) not in part:
                    part += f"\n\n{definition.group(0)}"
        # 두 글의 각주 번호가 섞이지 않게 노트 이름을 붙인다
        mark = url.strip("/").rsplit("/", 1)[-1] or heading_anchor(name)
        part = _outside_code(part, lambda t: FOOTNOTE.sub(lambda m: f"[^{mark}-{m.group(1)}]", t))
        # 제목 링크는 잘라 내기 전의 노트를 기준으로 찾는다
        converted = _outside_code(part, lambda t: self.chunk(t, body, (*stack, name), url))
        return converted.strip("\n").rstrip()


def convert_body(body: str, link_map: dict, find_attachment, notes: dict | None = None, name: str = "") -> tuple[str, list]:
    """notes는 펼칠 수 있는 노트다: {이름: (본문, 문제나 None)}"""
    converter = _Converter(link_map, find_attachment, notes or {})
    return converter.convert(body, (name,) if name else (), ""), converter.assets


# ---- sync ----

Action = namedtuple("Action", "kind slug detail bundle files")
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
SKIP_DIRS = {"Templates"}
LABELS = {"create": "생성", "update": "변경", "same": "그대로", "delete": "삭제", "abort": "중단"}
DEFAULT_VAULT = Path.home() / "Library/Mobile Documents/iCloud~md~obsidian/Documents/real-world"
SITE = Path(__file__).resolve().parent.parent


def allowed_emails(site_ts: Path) -> set[str]:
    m = re.search(r'^\s*email:\s*"([^"]+)"', site_ts.read_text(encoding="utf-8"), re.M)
    return {m.group(1)} if m else set()


def _vault_files(vault):
    for path in sorted(vault.rglob("*")):
        rel = path.relative_to(vault).parts
        if path.is_file() and not any(p.startswith(".") or p in SKIP_DIRS for p in rel):
            yield path


def _validate(meta):
    section = meta.get("section") or "posts"
    errors = []
    if section not in ("posts", "notes"):
        errors.append(f"section은 posts나 notes여야 한다: {section}")
    if not SLUG.match(str(meta.get("slug") or "")):
        errors.append("slug는 영문 소문자, 숫자, 하이픈만 쓴다")
    if not meta.get("published"):
        errors.append("published(발행일)가 없다")
    if section == "posts" and meta.get("kind") not in ALLOWED_KINDS:
        errors.append(f"kind는 {', '.join(ALLOWED_KINDS)} 중 하나여야 한다")
    if section == "notes" and not (meta.get("book") and meta.get("book_author")):
        errors.append("notes에는 book과 book_author가 필요하다")
    return section, errors


def _merge_tags(tags, inline):
    """본문에 쓴 #태그도 태그 페이지가 생기도록 front matter에 합친다"""
    merged = []
    for tag in [*([tags] if isinstance(tags, str) else tags or []), *inline]:
        if str(tag).casefold() not in (str(t).casefold() for t in merged):
            merged.append(tag)
    return merged


def _is_generated(bundle):
    index = bundle / "index.md"
    return index.exists() and "\ngenerated: obsidian\n" in index.read_text(encoding="utf-8")


def _bare_fences(body):
    count, inside = 0, False
    for line in body.split("\n"):
        if FENCE.match(line):
            if not inside and line.strip() in ("```", "~~~"):
                count += 1
            inside = not inside
    return count


def plan_actions(vault: Path, content_dir: Path, allowed: set[str]) -> list:
    denylist = load_denylist(vault)
    files = list(_vault_files(vault))
    by_name = {}
    for f in files:
        by_name.setdefault(_nfc(f.name), f)

    notes, actions = [], []
    for path in files:
        if path.suffix != ".md":
            continue
        text = path.read_text(encoding="utf-8")
        if not re.search(r"^publish:\s*true\s*$", text, re.M):
            continue
        try:
            meta, body = parse_note(text)
        except PublishError as e:
            actions.append(Action("abort", path.stem, f"{path.name}: {e}", None, None))
            continue
        if meta.get("publish") is not True:
            continue
        section, errors = _validate(meta)
        notes.append(dict(path=path, text=text, meta=meta, body=body, section=section,
                          slug=str(meta.get("slug") or path.stem), errors=errors))

    # 발행 대상이었던 노트의 slug는 섹션과 상관없이 지우지 않는다. front matter가 깨진 노트가 있으면 아무것도 지우지 않는다.
    seen = {n["slug"] for n in notes}
    unparsed = any(a.kind == "abort" for a in actions)
    counts = Counter(n["slug"] for n in notes)
    for n in notes:
        if counts[n["slug"]] > 1:
            others = ", ".join(m["path"].name for m in notes if m["slug"] == n["slug"])
            n["errors"].append(f"slug가 겹친다: {others}")
        n["unsafe"] = check_safety(n["text"], denylist, allowed)
    valid = [n for n in notes if not n["errors"]]
    link_map = {_nfc(n["path"].stem): f"/{n['section']}/{n['slug']}/" for n in valid if not n["unsafe"]}
    bodies = {_nfc(n["path"].stem): (n["body"], "; ".join(n["unsafe"]) or None) for n in valid}

    for n in notes:
        bundle = content_dir / n["section"] / n["slug"]
        errors = n["errors"] + n["unsafe"]
        if bundle.exists() and not _is_generated(bundle):
            errors.append("같은 이름의 번들을 사람이 직접 썼다. 덮어쓰지 않는다")
        out_files = {}
        if not errors:
            try:
                body, assets = convert_body(n["body"], link_map, by_name.get, bodies, _nfc(n["path"].stem))
            except PublishError as e:
                errors.append(str(e))
            else:
                meta = {**n["meta"], "tags": _merge_tags(n["meta"].get("tags"), inline_tags(body))}
                index = to_front_matter(meta, n["path"].stem) + "\n" + body
                out_files["index.md"] = index.encode("utf-8")
                # 파일 이름에서 온 제목, JSON 이스케이프를 푼 front matter 값처럼 원문에 없던 글자를 본다
                errors += [f"발행본 {p}" for p in check_safety(index, denylist, allowed)]
                for src, name in assets:
                    out_files[name] = src.read_bytes()
                    if name.lower().endswith(".svg"):
                        try:
                            errors += [f"{name} {p}" for p in check_safety(svg_text(out_files[name]), denylist, allowed)]
                        except PublishError as e:
                            errors.append(str(e))
        if errors:
            actions.append(Action("abort", n["slug"], f"{n['path'].name}: " + "; ".join(errors), None, None))
            continue
        warn = _bare_fences(n["body"])
        detail = f"{n['path'].name}" + (f" (경고: 언어 이름이 없는 코드 펜스 {warn}개)" if warn else "")
        if not bundle.exists():
            kind = "create"
        else:
            current = {p.name: p.read_bytes() for p in bundle.iterdir() if p.is_file()}
            kind = "same" if current == out_files else "update"
        actions.append(Action(kind, n["slug"], detail, bundle, out_files))

    for section in ("posts", "notes"):
        base = content_dir / section
        if not base.is_dir():
            continue
        for bundle in sorted(base.iterdir()):
            if bundle.is_dir() and not unparsed and bundle.name not in seen and _is_generated(bundle):
                actions.append(Action("delete", bundle.name, f"{section}/{bundle.name}", bundle, None))
    return actions


def apply_actions(actions: list) -> None:
    for a in actions:
        if a.kind in ("create", "update"):
            if a.bundle.exists():
                shutil.rmtree(a.bundle)
            a.bundle.mkdir(parents=True)
            for name, data in a.files.items():
                (a.bundle / name).write_bytes(data)
        elif a.kind == "delete":
            shutil.rmtree(a.bundle)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Obsidian 노트를 블로그 글로 옮긴다. 기본은 미리보기.")
    ap.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    ap.add_argument("--content", type=Path, default=SITE / "src/content")
    ap.add_argument("--write", action="store_true", help="파일을 실제로 쓴다")
    args = ap.parse_args(argv)

    if not load_denylist(args.vault):
        print(f"경고: {args.vault / '.publish-denylist'} 이 없거나 비어 있다", file=sys.stderr)
    actions = plan_actions(args.vault, args.content, allowed_emails(SITE / "src/lib/site.ts"))
    if not actions:
        print("발행할 노트 없음")
    for a in actions:
        print(f"{LABELS[a.kind]}\t{a.slug}\t{a.detail}")
    if args.write:
        apply_actions(a for a in actions if a.kind != "abort")
    elif any(a.kind in ("create", "update", "delete") for a in actions):
        print("미리보기다. 반영하려면 --write를 붙인다.")
    return 1 if any(a.kind == "abort" for a in actions) else 0


if __name__ == "__main__":
    sys.exit(main())
