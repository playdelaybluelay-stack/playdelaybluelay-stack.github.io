import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import publish  # noqa: E402
from publish import PublishError, check_safety, convert_body, load_denylist, parse_note, to_front_matter  # noqa: E402


def no_attachment(name):
    return None


class ParseNoteTest(unittest.TestCase):
    def test_parse_inline_and_block_lists(self):
        meta, _ = parse_note("---\ntags: [a, b]\n---\n본문")
        self.assertEqual(meta["tags"], ["a", "b"])
        meta, _ = parse_note("---\ntags:\n  - a\n  - b\n---\n본문")
        self.assertEqual(meta["tags"], ["a", "b"])

    def test_parse_scalars(self):
        meta, body = parse_note('---\npublish: true\nslug: my-post\ntitle: "따옴표: 제목"\nurl:\n---\n\n본문\n')
        self.assertIs(meta["publish"], True)
        self.assertEqual(meta["slug"], "my-post")
        self.assertEqual(meta["title"], "따옴표: 제목")
        self.assertEqual(body, "\n본문\n")

    def test_parse_skips_obsidian_only_keys(self):
        meta, _ = parse_note('---\ncategories:\n  - "[[Posts]]"\nauthor:\n  - "[[Me]]"\ntopics: []\nslug: a\n---\n')
        self.assertNotIn("categories", meta)
        self.assertNotIn("author", meta)
        self.assertEqual(meta["slug"], "a")

    def test_parse_rejects_nested_mapping(self):
        with self.assertRaises(PublishError):
            parse_note("---\nfoo:\n  bar: 1\n---\n")

    def test_note_without_front_matter(self):
        meta, body = parse_note("그냥 노트")
        self.assertEqual(meta, {})
        self.assertEqual(body, "그냥 노트")


class ConvertBodyTest(unittest.TestCase):
    def test_wikilink_to_published_note(self):
        out, _ = convert_body("앞 [[Other]] 뒤", {"Other": "/posts/other/"}, no_attachment)
        self.assertEqual(out, "앞 [Other](/posts/other/) 뒤")

    def test_wikilink_alias_to_unpublished_note(self):
        out, _ = convert_body("[[Private Note|여기]] 그리고 [[Private Note]]", {}, no_attachment)
        self.assertEqual(out, "여기 그리고 Private Note")

    def test_wikilink_heading_suffix(self):
        out, _ = convert_body("[[Other#섹션 이름|x]]", {"Other": "/posts/other/"}, no_attachment)
        self.assertEqual(out, "[x](/posts/other/#섹션-이름)")

    def test_image_embed_with_spaces_and_korean(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "Pasted image 2026 한글.png"
            src.write_bytes(b"png")
            out, assets = convert_body(
                "![[Pasted image 2026 한글.png]]", {}, lambda n: src if n == src.name else None
            )
        self.assertEqual(out, "![](./Pasted-image-2026-한글.png)")
        self.assertEqual(assets, [(src, "Pasted-image-2026-한글.png")])

    def test_missing_image_aborts(self):
        with self.assertRaises(PublishError):
            convert_body("![[없는 그림.png]]", {}, no_attachment)

    def test_excalidraw_uses_exported_svg(self):
        with tempfile.TemporaryDirectory() as d:
            svg = Path(d) / "Drawing 1.excalidraw.svg"
            svg.write_text("<svg/>")
            find = lambda n: svg if n == svg.name else None  # noqa: E731
            out, assets = convert_body("![[Drawing 1.excalidraw]]", {}, find)
        self.assertEqual(out, "![](./Drawing-1.excalidraw.svg)")
        self.assertEqual(assets, [(svg, "Drawing-1.excalidraw.svg")])

    def test_excalidraw_without_svg_aborts(self):
        with self.assertRaisesRegex(PublishError, "SVG로 내보내"):
            convert_body("![[Drawing 1.excalidraw]]", {}, no_attachment)

    def test_note_and_base_embeds_abort(self):
        with self.assertRaises(PublishError):
            convert_body("![[Some Note]]", {}, no_attachment)
        with self.assertRaises(PublishError):
            convert_body("![[Tasks.base#x]]", {}, no_attachment)

    def test_strips_obsidian_comments(self):
        out, _ = convert_body("앞 %% 비밀 %% 뒤", {}, no_attachment)
        self.assertEqual(out, "앞  뒤")
        out, _ = convert_body("가\n%%\n여러 줄\n비밀\n%%\n나", {}, no_attachment)
        self.assertEqual(out, "가\n\n나")

    def test_same_note_heading_link(self):
        out, _ = convert_body("[[#섹션 이름]] [[#섹션 이름|여기]]\n\n## 섹션 이름", {}, no_attachment)
        self.assertTrue(out.startswith("[섹션 이름](#섹션-이름) [여기](#섹션-이름)"))

    def test_block_link(self):
        out, _ = convert_body("[[Other#^abc|x]] [[#^def|y]]", {"Other": "/posts/other/"}, no_attachment)
        self.assertEqual(out, "[x](/posts/other/#^abc) [y](#^def)")

    def test_nested_heading_link_uses_last(self):
        out, _ = convert_body("[[Other#가#나|x]]", {"Other": "/posts/other/"}, no_attachment)
        self.assertEqual(out, "[x](/posts/other/#나)")

    def test_duplicate_heading_link(self):
        body = "[[#메모|x]]\n\n## 메모\n\n## 메모"
        out, _ = convert_body(body, {}, no_attachment)
        self.assertIn("[x](#메모)", out)

    def test_heading_link_finds_real_heading(self):
        # Obsidian은 링크에서 콜론 같은 기호를 뺀다. 굵게 표시와 블록 ID도 실제 위치에는 들어가지 않는다
        notes = {"Other": ("## Q&A:  왜? ^id\n\n## **굵은** `코드` [링크](https://e.com)", None)}
        links = {"Other": "/posts/other/"}
        out, _ = convert_body("[[Other#Q&A 왜?|x]]", links, no_attachment, notes)
        self.assertEqual(out, "[x](/posts/other/#qa--왜)")
        out, _ = convert_body("[[Other#굵은 코드 링크|x]]", links, no_attachment, notes)
        self.assertEqual(out, "[x](/posts/other/#굵은-코드-링크)")

    def test_heading_anchor_matches_site(self):
        # 사이트가 쓰는 github-slugger의 실제 결과
        for heading, slug in [
            ("Q&A: 왜?", "qa-왜"), ("v1.2 배포", "v12-배포"), ("a  b", "a--b"), ("C++와 C#", "c와-c"),
            ("snake_case 이름", "snake_case-이름"), ("“따옴표” — 줄표", "따옴표--줄표"), ("1. 첫째, 둘째", "1-첫째-둘째"),
            ("가·나/다", "가나다"), ("①번", "번"), ("이모지 🚀 제목", "이모지--제목"),
        ]:
            self.assertEqual(publish.heading_anchor(heading), slug)

    def test_markdown_style_note_link(self):
        links = {"My Note": "/posts/my-note/"}
        out, _ = convert_body("[글](My%20Note.md#제목) [비밀](Private.md) [밖](https://e.com/a.md)", links, no_attachment)
        self.assertEqual(out, "[글](/posts/my-note/#제목) 비밀 [밖](https://e.com/a.md)")

    def test_image_size_and_alt(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "p.png"
            src.write_bytes(b"x")
            find = {"p.png": src}.get
            for md, want in [
                ("![[p.png|300]]", "![|300](./p.png)"), ("![[p.png|300x200]]", "![|300x200](./p.png)"),
                ("![[p.png|설명]]", "![설명](./p.png)"), ("![[p.png|설명|300]]", "![설명|300](./p.png)"),
                ("![[sub/p.png]]", "![](./p.png)"), ("![설명|300](sub/p.png)", "![설명|300](./p.png)"),
                ("![밖](https://e.com/p.png)", "![밖](https://e.com/p.png)"),
            ]:
                self.assertEqual(convert_body(md, {}, find)[0], want)
            self.assertEqual(convert_body("![[p.png]] ![[p.png]]", {}, find)[1], [(src, "p.png")])

    def test_embed_published_note(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "p.png"
            src.write_bytes(b"x")
            notes = {"Other": ("첫 줄\n\n```\n[[x]]\n```\n\n![[p.png]] %%비밀%%", None)}
            out, assets = convert_body("앞\n![[Other]]\n뒤", {}, {"p.png": src}.get, notes)
            self.assertEqual(out, "앞\n\n첫 줄\n\n```\n[[x]]\n```\n\n![](./p.png)\n\n뒤")
            self.assertEqual(assets, [(src, "p.png")])

    def test_embed_section_and_block(self):
        body = "머리\n\n## 가\n가 내용\n\n### 가의 하위\n```\n## 코드\n```\n\n## 나\n나 내용\n\n한 문단 ^id\n\n끝"
        notes = {"Other": (body, None)}
        out, _ = convert_body("![[Other#가]]", {}, no_attachment, notes)
        self.assertEqual(out, "## 가\n가 내용\n\n### 가의 하위\n```\n## 코드\n```")
        out, _ = convert_body("![[Other#^id]]", {}, no_attachment, notes)
        self.assertEqual(out, "한 문단")
        with self.assertRaises(PublishError):
            convert_body("![[Other#없는 제목]]", {}, no_attachment, notes)

    def test_embed_inside_callout_keeps_prefix(self):
        notes = {"Other": ("가\n\n나", None)}
        out, _ = convert_body("> [!note] 제목\n> ![[Other]]", {}, no_attachment, notes)
        self.assertEqual(out, "> [!note] 제목\n>\n> 가\n>\n> 나")

    def test_embed_links_and_footnotes_point_to_their_note(self):
        notes = {"Other": ("[[#제목|x]] 글[^1]\n\n## 제목\n\n[^1]: 설명", None)}
        out, _ = convert_body("내 글[^1]\n\n![[Other]]\n\n[^1]: 내 설명", {"Other": "/posts/other/"}, no_attachment, notes)
        self.assertIn("[x](/posts/other/#제목)", out)
        self.assertEqual(out.count("[^1]"), 2)
        self.assertEqual(out.count("[^other-1]"), 2)

    def test_embed_private_note_aborts(self):
        with self.assertRaisesRegex(PublishError, "Private"):
            convert_body("![[Private]]", {}, no_attachment, {"Other": ("x", None)})

    def test_embed_cycle_aborts(self):
        notes = {"A": ("![[B]]", None), "B": ("![[A]]", None)}
        with self.assertRaisesRegex(PublishError, "A.*B"):
            convert_body("![[B]]", {}, no_attachment, notes, name="A")

    def test_embed_unsafe_note_aborts(self):
        with self.assertRaisesRegex(PublishError, "Other"):
            convert_body("![[Other]]", {}, no_attachment, {"Other": ("x", "줄 1: 이메일")})

    def test_inline_code_untouched(self):
        md = "`[[x]]` ``a ` %%b%%`` `![[p.png]]` `#태그`"
        self.assertEqual(convert_body(md, {}, no_attachment)[0], md)
        self.assertEqual(publish.inline_tags(md), [])

    def test_unclosed_comment_aborts(self):
        for md in ["앞 %% 비밀", "%%\n```\n비밀\n```\n%%", "` %%비밀 ` 더 비밀%%"]:
            with self.assertRaises(PublishError):
                convert_body(md, {}, no_attachment)

    def test_inline_tags(self):
        md = "#하나 글 #둘/셋, C# #1 `#코드`\n```\n#펜스\n```\n## 제목 #넷\nhttps://e.com/#다섯 #하나"
        self.assertEqual(publish.inline_tags(md), ["하나", "둘/셋", "넷"])

    def test_code_fence_untouched(self):
        src = "```md\n[[x]] %% y %% ![[z]]\n```\n~~~\n[[x]]\n~~~"
        out, _ = convert_body(src, {}, no_attachment)
        self.assertEqual(out, src)


class FrontMatterTest(unittest.TestCase):
    def test_front_matter_output(self):
        fm = to_front_matter({"kind": "설계", "published": "2026-11-09", "slug": "a"}, "파일이름")
        self.assertIn('title: "파일이름"', fm)
        self.assertIn("date: 2026-11-09", fm)
        # 노트의 kind는 블로그 스키마에서 category다
        self.assertIn('category: "설계"', fm)
        self.assertNotIn("kind:", fm)
        self.assertIn("generated: obsidian", fm)
        self.assertNotIn("slug", fm)
        self.assertTrue(fm.startswith("---\n") and fm.endswith("---\n"))

    def test_front_matter_lists_and_quotes(self):
        fm = to_front_matter({"title": '그가 "왜"라고', "tags": ["쿠버네티스", "kind"], "published": "2026-11-09"}, "x")
        self.assertIn('title: "그가 \\"왜\\"라고"', fm)
        self.assertIn('tags: ["쿠버네티스", "kind"]', fm)


class SafetyTest(unittest.TestCase):
    def problems(self, text, deny=(), allowed=("me@example.com",)):
        return check_safety(text, list(deny), set(allowed))

    def test_safety_email_allowlist(self):
        self.assertEqual(self.problems("연락: me@example.com"), [])
        self.assertEqual(len(self.problems("연락: other@corp.co.kr")), 1)

    def test_safety_phone(self):
        self.assertEqual(len(self.problems("전화 010-1234-5678")), 1)
        self.assertEqual(len(self.problems("전화 01012345678")), 1)

    def test_safety_local_paths(self):
        self.assertEqual(len(self.problems("경로 /Users/someone/x")), 1)
        self.assertEqual(len(self.problems("경로 ~/orca/x")), 1)

    def test_safety_private_ip(self):
        for ip in ("192.168.0.10", "10.0.0.5", "172.16.3.4"):
            self.assertEqual(len(self.problems(f"주소 {ip}")), 1, ip)
        for ip in ("172.32.0.1", "8.8.8.8"):
            self.assertEqual(self.problems(f"주소 {ip}"), [], ip)

    def test_safety_tokens(self):
        samples = [
            "sk-" + "a" * 24,
            "ghp_" + "A1" * 18,
            "github_pat_11ABCDEFG0123456789_abcdef",
            "AKIA" + "ABCDEFGHIJKLMNOP",
            "xoxb-123456-abcdef",
            "-----BEGIN OPENSSH PRIVATE KEY-----",
        ]
        for s in samples:
            self.assertEqual(len(self.problems(f"값 {s}")), 1, s)

    def test_safety_denylist_case_insensitive(self):
        self.assertEqual(len(self.problems("우리 foo corp 이야기", deny=["Foo Corp"])), 1)

    def test_safety_scans_code_blocks(self):
        self.assertEqual(len(self.problems("```console\n$ ls /Users/x/\n```")), 1)

    def test_safety_reports_line_numbers(self):
        p = self.problems("첫 줄\n둘째 줄\n셋째 줄 010-1234-5678")
        self.assertIn("줄 3", p[0])

    # ---- 우회 변형 ----

    def test_safety_denylist_split_across_lines(self):
        # Markdown은 줄바꿈 하나를 공백으로 렌더링한다
        p = self.problems("우리 Foo\nCorp 이야기", deny=["Foo Corp"])
        self.assertEqual(len(p), 1)
        self.assertIn("줄 1", p[0])
        self.assertEqual(len(self.problems("[[Foo\nCorp]]", deny=["Foo Corp"])), 1)

    def test_safety_denylist_fullwidth(self):
        self.assertEqual(len(self.problems("Ｆｏｏ Ｃｏｒｐ", deny=["Foo Corp"])), 1)

    def test_safety_denylist_mixed_whitespace(self):
        for text in ("Foo Corp", "Foo　Corp", "Foo  Corp", "Foo\tCorp", "Foo​ Corp"):
            with self.subTest(text=text):
                self.assertEqual(len(self.problems(text, deny=["Foo Corp"])), 1)
        for text in ("홍 길동", "홍​길동"):
            with self.subTest(text=text):
                self.assertEqual(len(self.problems(text, deny=["홍길동"])), 1)

    def test_safety_fullwidth_email_and_phone(self):
        self.assertEqual(len(self.problems("연락 other＠corp.example")), 1)
        self.assertEqual(len(self.problems("전화 ０１０-１２３４-５６７８")), 1)

    def test_safety_phone_with_spaces_or_dots(self):
        self.assertEqual(len(self.problems("전화 010 1234 5678")), 1)
        self.assertEqual(len(self.problems("전화 010.1234.5678")), 1)

    def test_safety_encoded_in_link_url(self):
        self.assertEqual(len(self.problems("[메일](mailto:other%40corp.example)")), 1)
        self.assertEqual(len(self.problems("[검색](https://x.example/?q=Foo%20Corp)", deny=["Foo Corp"])), 1)

    def test_safety_html_entity(self):
        self.assertEqual(len(self.problems("연락 other&#64;corp.example")), 1)

    def test_safety_normalization_does_not_overblock(self):
        self.assertEqual(self.problems("food corp, 100% 확실, 버전 1.0.10", deny=["Foo Corp"]), [])
        self.assertEqual(self.problems("연락 me＠example.com"), [])

    def test_load_denylist(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(load_denylist(Path(d)), [])
            (Path(d) / ".publish-denylist").write_text("# 주석\n\nFoo Corp\n  bar  \n")
            self.assertEqual(load_denylist(Path(d)), ["Foo Corp", "bar"])


def note(slug="hello", publish="true", kind="설계", extra="", body="본문입니다."):
    return (
        f"---\npublish: {publish}\nslug: {slug}\npublished: 2026-11-09\nkind: {kind}\n{extra}---\n{body}\n"
    )


class SyncTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.vault = root / "vault"
        self.content = root / "content"
        self.vault.mkdir()
        (self.content / "posts").mkdir(parents=True)
        self.allowed = {"me@example.com"}

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, name, text):
        path = self.vault / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def plan(self):
        return publish.plan_actions(self.vault, self.content, self.allowed)

    def kinds(self):
        return sorted((a.kind, a.slug) for a in self.plan())

    def run_write_ok(self):
        publish.apply_actions(a for a in self.plan() if a.kind != "abort")

    def run_write(self):
        publish.apply_actions(self.plan())

    def test_only_publish_true_notes(self):
        self.write("a.md", note(slug="a", publish="false"))
        self.write("b.md", "---\ntitle: x\n---\n본문")
        self.write("c.md", note(slug="c"))
        self.assertEqual(self.kinds(), [("create", "c")])

    def test_skips_templates_and_hidden(self):
        self.write("Templates/Post Template.md", note(slug="tpl"))
        self.write(".trash/old.md", note(slug="old"))
        self.assertEqual(self.kinds(), [])

    def test_create_then_same(self):
        self.write("Hello.md", note())
        self.assertEqual(self.kinds(), [("create", "hello")])
        self.run_write()
        index = (self.content / "posts" / "hello" / "index.md").read_text(encoding="utf-8")
        self.assertIn('title: "Hello"', index)
        self.assertIn("본문입니다.", index)
        self.assertEqual(self.kinds(), [("same", "hello")])

    def test_update_when_note_changes(self):
        self.write("Hello.md", note())
        self.run_write()
        self.write("Hello.md", note(body="고친 본문"))
        self.assertEqual(self.kinds(), [("update", "hello")])

    def test_unpublish_deletes_generated_bundle(self):
        self.write("Hello.md", note())
        self.run_write()
        self.write("Hello.md", note(publish="false"))
        self.assertEqual(self.kinds(), [("delete", "hello")])
        self.run_write()
        self.assertFalse((self.content / "posts" / "hello").exists())

    def test_refuses_to_overwrite_handwritten_bundle(self):
        hand = self.content / "posts" / "hello"
        hand.mkdir()
        (hand / "index.md").write_text("---\ntitle: 손으로\n---\n", encoding="utf-8")
        self.write("Hello.md", note())
        self.assertEqual(self.kinds(), [("abort", "hello")])
        self.run_write()
        self.assertIn("손으로", (hand / "index.md").read_text(encoding="utf-8"))

    def test_never_deletes_handwritten_bundle(self):
        hand = self.content / "posts" / "mine"
        hand.mkdir()
        (hand / "index.md").write_text("---\ntitle: 손으로\n---\n", encoding="utf-8")
        self.assertEqual(self.kinds(), [])

    def test_duplicate_slug_aborts_both(self):
        self.write("One.md", note(slug="same"))
        self.write("Two.md", note(slug="same"))
        actions = self.plan()
        self.assertEqual([a.kind for a in actions], ["abort", "abort"])
        self.assertIn("One.md", actions[0].detail + actions[1].detail)
        self.assertIn("Two.md", actions[0].detail + actions[1].detail)

    def test_missing_required_fields_abort(self):
        self.write("a.md", note(slug="Bad Slug"))
        self.write("b.md", note(slug="b", kind="잡담"))
        self.write("c.md", note(slug="c", extra="section: notes\nbook_author: 저자\n"))
        self.write("d.md", "---\npublish: true\nslug: d\nkind: 설계\n---\n본문")
        self.assertEqual([a.kind for a in self.plan()], ["abort"] * 4)

    def test_notes_section(self):
        self.write("Book.md", note(slug="book", kind="", extra="section: notes\nbook: 책\nbook_author: 저자\n"))
        self.assertEqual(self.kinds(), [("create", "book")])
        self.run_write()
        self.assertTrue((self.content / "notes" / "book" / "index.md").exists())

    def test_safety_failure_aborts_without_writing(self):
        self.write("Hello.md", note(body="연락 other@corp.com"))
        self.assertEqual(self.kinds(), [("abort", "hello")])
        self.run_write()
        self.assertFalse((self.content / "posts" / "hello").exists())

    def deny(self, *words):
        (self.vault / ".publish-denylist").write_text("\n".join(words) + "\n", encoding="utf-8")

    def test_safety_checks_title_from_filename(self):
        # title이 없으면 파일 이름이 제목으로 나간다
        self.deny("Foo Corp")
        self.write("Foo Corp 회고.md", note())
        self.assertEqual(self.kinds(), [("abort", "hello")])

    def test_safety_checks_decoded_front_matter(self):
        self.write("a.md", note(slug="a", extra='title: "other\\u0040corp.example"\n'))
        self.deny("Foo Corp")
        self.write("b.md", note(slug="b", extra='description: "Foo\\u0020Corp"\n'))
        self.assertEqual(self.kinds(), [("abort", "a"), ("abort", "b")])

    def svg(self, name, inner):
        (self.vault / "Attachments").mkdir(exist_ok=True)
        (self.vault / "Attachments" / name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg">{inner}</svg>', encoding="utf-8"
        )

    def test_safety_checks_embedded_svg_text(self):
        self.deny("Foo Corp")
        self.svg("Drawing 1.excalidraw.svg", "<text>Foo</text><text>Corp</text>")
        self.svg("Drawing 2.svg", "<text>other@corp.example</text>")
        self.write("a.md", note(slug="a", body="![[Drawing 1.excalidraw]]"))
        self.write("b.md", note(slug="b", body="![[Drawing 2.svg]]"))
        self.assertEqual(self.kinds(), [("abort", "a"), ("abort", "b")])

    def test_safety_checks_svg_inside_embedded_note(self):
        # 펼친 노트가 가져온 그림도 발행본에 들어간다
        self.svg("Drawing 1.svg", "<text>other@corp.example</text>")
        self.write("Inner.md", note(slug="inner", body="![[Drawing 1.svg]]"))
        self.write("Outer.md", note(slug="outer", body="![[Inner]]"))
        self.assertEqual(self.kinds(), [("abort", "inner"), ("abort", "outer")])

    def test_svg_scan_ignores_non_text_parts(self):
        # 폰트 데이터나 그림 원본(payload)은 화면에 보이지 않는다
        self.deny("bar")
        self.svg(
            "Drawing 1.excalidraw.svg",
            "<!-- payload-start -->xBARx<!-- payload-end -->"
            "<defs><style>@font-face { src: url(data:font/woff2;base64,AbarZ) }</style></defs>"
            '<path d="M10.0.0.5 l1 1"/><text>안녕</text>',
        )
        self.write("Hello.md", note(body="![[Drawing 1.excalidraw]]"))
        self.assertEqual(self.kinds(), [("create", "hello")])

    def test_aborted_note_keeps_previous_bundle(self):
        self.write("Hello.md", note())
        self.run_write()
        self.write("Hello.md", note(body="연락 other@corp.com"))
        self.assertEqual(self.kinds(), [("abort", "hello")])
        self.run_write()
        self.assertTrue((self.content / "posts" / "hello" / "index.md").exists())

    def test_invalid_section_keeps_previous_bundle(self):
        self.write("Hello.md", note())
        self.run_write()
        self.write("Hello.md", note(extra="section: post\n"))
        self.assertEqual(self.kinds(), [("abort", "hello")])

    def test_broken_front_matter_blocks_deletions(self):
        self.write("Hello.md", note())
        self.run_write()
        self.write("Hello.md", "---\npublish: true\nslug: hello\nfoo:\n  bar: 1\n---\n본문")
        kinds = [a.kind for a in self.plan()]
        self.assertNotIn("delete", kinds)
        self.assertIn("abort", kinds)

    def test_links_between_published_notes(self):
        self.write("First.md", note(slug="first", body="[[Second]] 참고, [[Secret]]"))
        self.write("Second.md", note(slug="second"))
        self.run_write()
        index = (self.content / "posts" / "first" / "index.md").read_text(encoding="utf-8")
        self.assertIn("[Second](/posts/second/) 참고, Secret", index)

    def test_inline_tags_join_front_matter(self):
        self.write("a.md", note(slug="a", body="본문 #새태그 #aws", extra="tags: [AWS]\n"))
        self.run_write()
        out = (self.content / "posts/a/index.md").read_text(encoding="utf-8")
        self.assertIn('tags: ["AWS", "새태그"]', out)

    def test_embeds_between_notes(self):
        self.write("A.md", note(slug="a", body="![[B]]"))
        self.write("B.md", note(slug="b", body="비 본문"))
        self.write("C.md", note(slug="c", body="![[Bad]]"))
        self.write("Bad.md", note(slug="bad", body="연락처 010-1234-5678"))
        self.assertEqual(self.kinds(), [("abort", "bad"), ("abort", "c"), ("create", "a"), ("create", "b")])
        self.run_write_ok()
        self.assertIn("비 본문", (self.content / "posts/a/index.md").read_text(encoding="utf-8"))

    def test_decomposed_korean_file_names(self):
        import unicodedata
        self.write(unicodedata.normalize("NFD", "한글 노트.md"), note(slug="k"))
        self.write("A.md", note(slug="a", body="[[한글 노트]]"))
        self.run_write()
        self.assertIn("(/posts/k/)", (self.content / "posts/a/index.md").read_text(encoding="utf-8"))

    def test_images_copied_into_bundle(self):
        (self.vault / "Attachments").mkdir()
        (self.vault / "Attachments" / "그림 1.png").write_bytes(b"png")
        self.write("Hello.md", note(body="![[그림 1.png]]"))
        self.run_write()
        self.assertEqual((self.content / "posts" / "hello" / "그림-1.png").read_bytes(), b"png")

    def test_fence_without_language_warns(self):
        self.write("Hello.md", note(body="```\ncode\n```"))
        action = self.plan()[0]
        self.assertEqual(action.kind, "create")
        self.assertIn("언어", action.detail)

    def test_dry_run_writes_nothing(self):
        self.write("Hello.md", note())
        code = publish.main(["--vault", str(self.vault), "--content", str(self.content)])
        self.assertEqual(code, 0)
        self.assertEqual(list((self.content / "posts").iterdir()), [])

    def test_main_returns_1_on_abort(self):
        self.write("Hello.md", note(kind="잡담"))
        code = publish.main(["--vault", str(self.vault), "--content", str(self.content), "--write"])
        self.assertEqual(code, 1)

    def test_read_allowed_email(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "site.ts").write_text('export const site = {\n  email: "me@example.com",\n};\n')
            self.assertEqual(publish.allowed_emails(Path(d) / "site.ts"), {"me@example.com"})
        self.assertEqual(len(publish.allowed_emails(publish.SITE / "src/lib/site.ts")), 1)


if __name__ == "__main__":
    unittest.main()
