# playdelaybluelay-blog

Astro와 shadcn/ui로 만든 개인 기술 블로그. `main`에 push하면 GitHub Actions가 테스트하고 배포한다. 테스트가 실패하면 배포하지 않는다.

## 실행

Node 22.23.4 이상이 필요하다.

```bash
npm ci
npm run dev      # 초안까지 보이는 미리보기
npm run verify   # 타입 검사, 빌드, 테스트
python3 -m unittest scripts/test_publish.py scripts/test_resume_publish.py
```

## Obsidian에서 글 발행하기

1. Obsidian의 Post Template으로 쓰고, front matter에 `slug`, `published`, `kind`(설계, 트러블슈팅, 회고, 개념)를 채운다. 블로그에는 `kind`가 `category`로 들어간다. 독서 정리는 `section: notes`와 `book`, `book_author`를 쓴다.
2. 발행할 준비가 되면 `publish: true`로 바꾼다.
3. `python3 scripts/publish.py`로 미리보기를 본다. 개인정보나 차단어가 걸리면 그 노트는 중단되고 이유가 나온다.
4. `python3 scripts/publish.py --write`로 `src/content/`에 반영하고 `npm run dev`로 확인한다.
5. 커밋하고 push한다. 스크립트는 git을 건드리지 않는다.

콜아웃, 형광펜, 각주, 수식, Mermaid, 이미지 크기, 태그, 블록 링크, 노트 임베드를 그대로 쓸 수 있다. 임베드는 `publish: true`인 노트만 펼치고, 아니면 발행을 멈춘다. `%%주석%%`은 빠진다. Dataview나 Canvas 같은 플러그인 문법은 지원하지 않는다.

## 이력서 발행하기

이력서 원본은 이 저장소 밖에 있다. 원본을 고치고 10분이 지나면 맥미니의 봇이 바뀐 부분을 디스코드로 보여준다. **공개**를 누르면 그 내용 그대로 `src/content/resume.md`만 커밋해 `main`에 올리고, **보류**를 누르면 다음 수정까지 묻지 않는다. 승인 전 내용은 어떤 브랜치에도 올라가지 않는다. `src/content/resume.md`를 직접 고치면 원본과 달라져 봇이 되돌릴지 묻는다.

형식은 `## 구역`, `### 항목 | 기간`, 문단, `- 목록`이다. `%%메모%%`와 맨 위 front matter는 공개되지 않는다. 형식이 틀리거나 개인정보, 차단어가 있으면 이유와 줄 번호만 알려 준다.

- 설치: 맥미니에서 `sh scripts/install_resume_bot.sh <사용자 ID> <채널 ID> <원본 파일>`. 토큰은 키체인의 `blog-resume-bot`에 둔다.
- 준비 상태 확인: `~/.local/share/blog-resume/venv/bin/python ~/.local/share/blog-resume/site/scripts/resume_bot.py --check`
- 로그: `~/Library/Logs/blog-resume-bot.log`
- 봇 코드를 바꾸면 설치 스크립트를 다시 실행하고 `launchctl kickstart -k gui/$(id -u)/com.blog.resume-bot`으로 다시 켠다.

## 어디를 고치나

| 바꿀 것 | 파일 |
|---|---|
| 프로젝트 | `src/content/projects/<slug>/index.md` |
| 이력서 | 저장소 밖의 원본(위 참고) |
| 이름, 이메일, GitHub 주소 | `src/lib/site.ts` |
| 색과 글꼴 | `src/styles/global.css` |
| 본문 모양 | `src/styles/prose.css` |
