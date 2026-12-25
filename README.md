# playdelaybluelay-blog

Astro와 shadcn/ui로 만든 개인 기술 블로그. `main`에 push하면 GitHub Actions가 테스트하고 배포한다. 테스트가 실패하면 배포하지 않는다.

## 실행

Node 22.23.4 이상이 필요하다.

```bash
npm ci
npm run dev      # 초안까지 보이는 미리보기
npm run verify   # 타입 검사, 빌드, 테스트
python3 -m unittest scripts/test_publish.py
```

## Obsidian에서 글 발행하기

1. Obsidian의 Post Template으로 쓰고, front matter에 `slug`, `published`, `kind`(설계, 트러블슈팅, 회고, 개념)를 채운다. 블로그에는 `kind`가 `category`로 들어간다. 독서 정리는 `section: notes`와 `book`, `book_author`를 쓴다.
2. 발행할 준비가 되면 `publish: true`로 바꾼다.
3. `python3 scripts/publish.py`로 미리보기를 본다. 개인정보나 차단어가 걸리면 그 노트는 중단되고 이유가 나온다.
4. `python3 scripts/publish.py --write`로 `src/content/`에 반영하고 `npm run dev`로 확인한다.
5. 커밋하고 push한다. 스크립트는 git을 건드리지 않는다.

콜아웃, 형광펜, 각주, 수식, Mermaid, 이미지 크기, 태그, 블록 링크, 노트 임베드를 그대로 쓸 수 있다. 임베드는 `publish: true`인 노트만 펼치고, 아니면 발행을 멈춘다. `%%주석%%`은 빠진다. Dataview나 Canvas 같은 플러그인 문법은 지원하지 않는다.

## 어디를 고치나

| 바꿀 것 | 파일 |
|---|---|
| 프로젝트 | `src/content/projects/<slug>/index.md` |
| 이력서 | `src/content/resume.md` |
| 이름, 이메일, GitHub 주소 | `src/lib/site.ts` |
| 색과 글꼴 | `src/styles/global.css` |
| 본문 모양 | `src/styles/prose.css` |
