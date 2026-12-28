"""이력서 원본이 바뀌면 승인을 받아 src/content/resume.md로 올린다. 디스코드는 resume_bot.py가 맡는다.

승인 전 내용은 저장소의 어떤 브랜치에도 올리지 않는다. 확신할 수 없으면 묻지 않고, 올리지 않는다.
메시지와 로그에는 검사에 걸린 내용을 싣지 않는다.
"""
import difflib
import hashlib
import json
import os
import re
import secrets
import subprocess
import time
import urllib.request
from collections import namedtuple
from dataclasses import dataclass
from pathlib import Path

import publish

RESUME = "src/content/resume.md"
SETTLE_SECONDS = 600
BUTTON = re.compile(r"resume:(publish|hold):([0-9a-f]{16})")

Event = namedtuple("Event", "kind text token message_id", defaults=(None, None))
Outcome = namedtuple("Outcome", "kind text sha", defaults=(None,))


class Blocked(Exception):
    """공개할 수 없는 이유. 원문은 담지 않는다."""


class Stale(Exception):
    """물어본 뒤에 배포본이 바뀌었다."""


class GitError(Exception):
    pass


@dataclass
class Config:
    user_id: int
    channel_id: int
    source: Path
    site: Path
    state: Path
    vault: Path = publish.DEFAULT_VAULT
    repo: str = "playdelaybluelay-stack/playdelaybluelay-stack.github.io"

    @classmethod
    def load(cls, path: Path):
        values = json.loads(path.read_text(encoding="utf-8"))
        for key in {"source", "vault", "site", "state"} & values.keys():
            values[key] = Path(values[key]).expanduser()
        return cls(**values)


# ---- 본문 ----

def public_text(raw: str) -> str:
    """front matter와 %%메모%%를 뺀다. 줄 번호가 원본과 같도록 줄바꿈은 남긴다."""
    def blank(m):
        return "\n" * m.group(0).count("\n")

    text = raw.replace("\r\n", "\n")
    if text.startswith("---\n"):
        text, found = re.subn(r"\A---\n.*?\n---(?=\n|\Z)", blank, text, count=1, flags=re.S)
        if not found:
            raise Blocked("front matter가 닫히지 않았다")
    text = re.sub(r"%%.*?%%", blank, text, flags=re.S)
    if "%%" in text:
        raise Blocked("닫히지 않은 %% 메모가 있다")
    if "<!--" in text:
        raise Blocked("HTML 주석은 화면에 그대로 보인다. %%메모%%를 쓴다")
    return text


def normalize(text: str) -> str:
    lines = "\n".join(line.rstrip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", lines).strip("\n") + "\n"


CHECK_FORMAT = """
const { parseResume } = await import(process.argv[1]);
let text = ""; for await (const chunk of process.stdin) text += chunk;
try { if (!parseResume(text).length) console.log("구역(##)이 하나도 없다"); }
catch (e) { console.log(e.message.split(":")[0]); }
"""


def _format_problems(text: str) -> list[str]:
    """사이트가 쓰는 파서를 그대로 불러 빌드가 깨질 이력서를 미리 거른다"""
    parser = (publish.SITE / "src/lib/resume.ts").as_uri()
    try:
        done = subprocess.run(
            ["node", "--input-type=module", "-e", CHECK_FORMAT, parser],
            input=text, capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ["형식 검사를 실행할 수 없다"]
    if done.returncode:
        return ["형식 검사를 실행할 수 없다"]
    return done.stdout.split("\n")[:1] if done.stdout.strip() else []


def find_problems(text: str, denylist: list[str], allowed: set[str]) -> list[str]:
    if not denylist:
        return ["차단어 파일이 없거나 비어 있다"]
    # check_safety는 이유 뒤의 괄호에 걸린 글자를 붙인다. 디스코드로 나가지 않게 뺀다
    unsafe = [re.sub(r" \(.*", "", p, flags=re.S) for p in publish.check_safety(text, denylist, allowed)]
    return _format_problems(text) + list(dict.fromkeys(unsafe))


def describe_change(before: str, after: str) -> str:
    """바뀐 줄과 그 줄이 있는 구역"""
    new, out = after.split("\n"), []
    for line in list(difflib.unified_diff(before.split("\n"), new, lineterm="", n=1))[2:]:
        m = re.match(r"@@ -\S+ \+(\d+)", line)
        if m:
            above = new[: int(m.group(1)) + 1]
            section = next((x[3:] for x in reversed(above) if x.startswith("## ")), "")
            line = f"@@ {section} @@"
        out.append(line)
    return "\n".join(out)


# ---- git ----

class Site:
    """자동화만 쓰는 저장소 복사본"""

    def __init__(self, path: Path):
        self.path = path

    def git(self, *args) -> str:
        try:
            return subprocess.run(
                ["git", *args], cwd=self.path, check=True, capture_output=True, text=True, timeout=90,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            ).stdout
        except subprocess.CalledProcessError as e:
            raise GitError(f"git {args[0]}: {e.stderr.strip()[-300:]}")
        except subprocess.TimeoutExpired:
            raise GitError(f"git {args[0]}: 시간 초과")

    def deployed(self) -> str:
        """원격 main에 지금 올라가 있는 이력서"""
        self.git("fetch", "-q", "origin", "main")
        return normalize(self.git("show", f"origin/main:{RESUME}"))

    def head(self) -> str:
        return self.git("rev-parse", "origin/main").strip()

    def publish(self, text: str, base: str) -> str:
        error = None
        for _ in range(2):  # 그 사이 다른 커밋이 올라왔으면 그 위에 한 번 더 시도한다
            current = self.deployed()
            if error and current == text:  # push는 됐는데 응답만 끊겼다
                return self.head()
            if current != base:
                raise Stale
            self.git("checkout", "-q", "-f", "--detach", "origin/main")
            (self.path / RESUME).write_text(text, encoding="utf-8")
            self.git("add", "--", RESUME)
            self.git("-c", "commit.gpgsign=false", "commit", "-q", "-m", "docs: 이력서 갱신", "--", RESUME)
            try:
                self.git("push", "-q", "origin", "HEAD:refs/heads/main")
                return self.git("rev-parse", "HEAD").strip()
            except GitError as e:
                error = e
                self.git("checkout", "-q", "-f", "--detach", "origin/main")
        if self.deployed() == text:
            return self.head()
        raise error


# ---- 배포 확인 ----

def deploy_result(data: dict) -> str | None:
    """push로 시작한 실행의 결과. 아직이면 None"""
    runs = [r for r in data.get("workflow_runs", []) if r["event"] == "push"]
    return runs[0]["conclusion"] if runs and runs[0]["status"] == "completed" else None


def fetch_deploy_result(repo: str, sha: str) -> str | None:
    request = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/runs?head_sha={sha}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "resume-publisher"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return deploy_result(json.load(response))


# ---- 흐름 ----

def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Flow:
    """무엇을 물었고 무엇을 승인받았는지 기억한다. 꺼졌다 켜져도 이어서 한다.

    pending.stage: asked(물어봄) → publishing(올리는 중) → deploying(배포 확인 중)
    """

    def __init__(self, config: Config, recover: bool = True):
        self.config = config
        self.site = Site(config.site)
        self.state = {"pending": None, "held": None, "warned": None}
        if config.state.exists():
            self.state.update(json.loads(config.state.read_text(encoding="utf-8")))
        pending = self.state["pending"]
        if recover and pending and pending["stage"] == "publishing":
            # 올리는 도중에 꺼졌다. 실제로 올라갔는지는 원격을 봐야 안다
            if self.site.deployed() == pending["text"]:
                self._update(stage="deploying", sha=self.site.head(), since=time.time())
            else:
                self._save(pending=None)

    def _save(self, **changes):
        self.state.update(changes)
        self.config.state.parent.mkdir(parents=True, exist_ok=True)
        temp = self.config.state.with_suffix(".tmp")
        with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(self.state, f, ensure_ascii=False)
        temp.replace(self.config.state)

    def _update(self, **changes):
        self._save(pending={**self.state["pending"], **changes})

    def _read(self) -> tuple[str, float]:
        """(메모를 뺀 원본, 마지막 수정 시각)"""
        try:
            modified = self.config.source.stat().st_mtime
            raw = self.config.source.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            raise Blocked("원본 파일을 읽을 수 없다")
        try:
            return public_text(raw), modified
        except Blocked as e:
            e.modified = modified
            raise

    def _problems(self, text: str) -> list[str]:
        try:
            denylist = publish.load_denylist(self.config.vault)
        except (OSError, UnicodeDecodeError):
            denylist = []
        return find_problems(text, denylist, publish.allowed_emails(publish.SITE / "src/lib/site.ts"))

    def tick(self, now: float) -> list[Event]:
        """1분마다 부른다. 디스코드에 할 일을 돌려준다."""
        pending, events = self.state["pending"], []
        if pending and pending["stage"] != "asked":
            return []
        source, problems = None, []
        try:
            source, modified = self._read()
        except Blocked as e:
            problems, modified = [str(e)], getattr(e, "modified", 0)
        text = normalize(source) if source is not None else None

        def close(reason):
            nonlocal pending
            events.append(Event("close", reason, pending["token"], pending["message_id"]))
            pending = None
            self._save(pending=None)

        if pending and text != pending["text"]:
            close("원본이 다시 바뀌어 이 요청은 무효입니다.")
        if self.state["held"] and (text is None or _digest(text) != self.state["held"]):
            self._save(held=None)
        if now - modified < SETTLE_SECONDS:
            return events

        if text is not None:
            base = self.site.deployed()
            if pending and pending["base"] != base:
                close("배포된 이력서가 그 사이 바뀌어 이 요청은 무효입니다.")
            if text == base:
                if self.state["warned"]:
                    self._save(warned=None)
                return events
            if self.state["held"]:
                return events
            if pending:
                # 메시지를 보내지 못했으면 같은 요청을 다시 보낸다
                return events if pending["message_id"] else [*events, self._question()]
            problems = self._problems(source)
        if problems:
            key = _digest(f"{text}\n{problems}")
            if self.state["warned"] != key:
                body = "이력서를 공개할 수 없습니다. 원본을 고치면 다시 확인합니다.\n" + "\n".join(f"- {p}" for p in problems)
                events.append(Event("blocked", body, key))
            return events
        self._save(warned=None, pending={
            "token": secrets.token_hex(8), "text": text, "base": base, "stage": "asked", "message_id": None, "sha": None,
        })
        return [*events, self._question()]

    def _question(self) -> Event:
        pending = self.state["pending"]
        return Event("ask", describe_change(pending["base"], pending["text"]), pending["token"])

    def asked(self, token: str, message_id: int):
        if self.state["pending"] and self.state["pending"]["token"] == token:
            self._update(message_id=message_id)

    def warned(self, key: str):
        self._save(warned=key)

    def press(self, user_id: int, channel_id: int, button: str) -> Outcome | None:
        m = BUTTON.fullmatch(button)
        if not m:
            return None
        if user_id != self.config.user_id or channel_id != self.config.channel_id:
            return Outcome("denied", "이 버튼을 누를 수 없습니다.")
        action, token = m.groups()
        pending = self.state["pending"]
        if not pending or pending["token"] != token or pending["stage"] != "asked":
            return Outcome("stale", "이미 처리했거나 무효가 된 요청입니다.")
        if action == "hold":
            self._save(pending=None, held=_digest(pending["text"]))
            return Outcome("held", "보류했습니다. 원본을 고치면 다시 묻습니다.")

        try:
            source = self._read()[0]
            valid = normalize(source) == pending["text"] and not self._problems(source)
        except Blocked:
            valid = False
        if not valid:
            self._save(pending=None)
            return Outcome("stale", "누르기 전에 원본이나 차단어가 바뀌어 공개하지 않았습니다. 다시 확인합니다.")
        self._update(stage="publishing")
        try:
            sha = self.site.publish(pending["text"], pending["base"])
        except Stale:
            self._save(pending=None)
            return Outcome("stale", "배포된 이력서가 그 사이 바뀌어 공개하지 않았습니다. 다시 확인합니다.")
        except GitError as e:
            print(f"공개 실패: {e}", flush=True)
            self._save(pending=None)
            return Outcome("failed", "GitHub에 올리지 못했습니다. 잠시 뒤 다시 묻습니다.")
        self._update(stage="deploying", sha=sha, since=time.time())
        return Outcome("published", "승인한 내용을 올렸습니다. 배포를 기다립니다.", sha)

    def deploying(self) -> tuple[str, int] | None:
        pending = self.state["pending"]
        return (pending["sha"], pending["message_id"]) if pending and pending["stage"] == "deploying" else None

    def deploy_age(self) -> float:
        return time.time() - self.state["pending"]["since"]

    def deployed(self):
        self._save(pending=None)
