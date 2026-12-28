import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_publish as rp

ME, OTHER, ROOM = 1, 2, 10
BASE = "## Career\n### 회사 | 2026.05 ~ 재직 중\n설명\n"
NEW = BASE.replace("설명", "새 설명")
HEAD = "---\ntitle: 이력서\nstatus: active\n---\n\n"


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd, check=True, capture_output=True, text=True,
    ).stdout.strip()


class PublicTextTest(unittest.TestCase):
    def test_removes_front_matter_and_memos(self):
        raw = HEAD + "%%\n비밀\n둘째 줄\n%%\n\n## A\n글 %%옆%% 끝\n"
        self.assertEqual(rp.normalize(rp.public_text(raw)), "## A\n글  끝\n")

    def test_keeps_line_numbers(self):
        raw = HEAD + "%%\n비밀\n%%\n## A\n글\n"
        public = rp.public_text(raw).split("\n")
        self.assertEqual(public.index("글"), raw.split("\n").index("글"))

    def test_refuses_what_could_leak(self):
        for raw in ("## A\n%%비밀", "---\ntitle: x\n## A\n", "## A\n<!-- blocks: A -->\n글\n"):
            with self.subTest(raw=raw), self.assertRaises(rp.Blocked) as e:
                rp.public_text(raw)
            self.assertNotIn("비밀", str(e.exception))

    def test_windows_newlines(self):
        self.assertEqual(rp.normalize(rp.public_text("## A\r\n글\r\n")), "## A\n글\n")


class CheckTest(unittest.TestCase):
    def problems(self, text, deny=("Foo Corp",)):
        return rp.find_problems(text, list(deny), set())

    def test_clean(self):
        self.assertEqual(self.problems(BASE), [])

    def test_reasons_do_not_carry_the_content(self):
        text = "## A\n메일 other@corp.example\nFoo Corp\n010-1234-5678\n"
        out = self.problems(text)
        self.assertEqual(out, ["줄 2: 이메일", "줄 4: 전화번호", "줄 3: 차단어"])

    def test_format_errors_do_not_carry_the_content(self):
        for text in ("비밀 글\n## A\n", "## A\n#### 비밀 제목\n"):
            out = self.problems(text)
            self.assertEqual(len(out), 1)
            self.assertNotIn("비밀", out[0])

    def test_empty_resume_is_a_problem(self):
        self.assertTrue(self.problems("\n\n"))

    def test_missing_denylist_is_a_problem(self):
        self.assertEqual(self.problems(BASE, deny=()), ["차단어 파일이 없거나 비어 있다"])


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.remote, self.other, self.vault = root / "remote.git", root / "other", root / "vault"
        git(root, "init", "-q", "--bare", "-b", "main", str(self.remote))
        git(root, "clone", "-q", str(self.remote), str(self.other))
        git(self.other, "checkout", "-q", "-B", "main")
        self.push_elsewhere(BASE, "처음")
        git(root, "clone", "-q", str(self.remote), str(root / "site"))
        for key, value in (("user.name", "봇"), ("user.email", "bot@example.com")):
            git(root / "site", "config", key, value)
        self.vault.mkdir()
        (self.vault / ".publish-denylist").write_text("Foo Corp\n", encoding="utf-8")
        self.config = rp.Config(
            user_id=ME, channel_id=ROOM, source=root / "public.md", vault=self.vault,
            site=root / "site", state=root / "state.json",
        )
        self.now = 1_000_000.0
        self.write(BASE)
        self.flow = rp.Flow(self.config)

    def push_elsewhere(self, text, message, name=rp.RESUME):
        path = self.other / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(self.other, "add", "-A")
        git(self.other, "commit", "-q", "-m", message)
        git(self.other, "push", "-q", "origin", "main")

    def write(self, text, age=3600):
        self.config.source.write_text(HEAD + text, encoding="utf-8")
        os.utime(self.config.source, (self.now - age, self.now - age))

    def tick(self):
        return self.flow.tick(self.now)

    def ask(self, text=NEW):
        self.write(text)
        events = self.tick()
        self.assertEqual([e.kind for e in events], ["ask"])
        self.flow.asked(events[0].token, 77)
        return events[0]

    def press(self, action, token, user=ME, channel=ROOM):
        return self.flow.press(user, channel, f"resume:{action}:{token}")

    def deployed(self):
        return git(self.remote, "show", f"main:{rp.RESUME}")

    def commits(self):
        return int(git(self.remote, "rev-list", "--count", "main"))

    # ---- 묻기 ----

    def test_same_content_is_quiet(self):
        self.assertEqual(self.tick(), [])

    def test_memo_only_change_is_quiet(self):
        self.write("%%메모%%\n\n" + BASE)
        self.assertEqual(self.tick(), [])

    def test_waits_ten_minutes_after_the_last_edit(self):
        self.write(NEW, age=599)
        self.assertEqual(self.tick(), [])
        self.write(NEW, age=600)
        self.assertEqual([e.kind for e in self.tick()], ["ask"])

    def test_ask_shows_before_and_after_once(self):
        event = self.ask()
        self.assertIn("-설명", event.text)
        self.assertIn("+새 설명", event.text)
        self.assertEqual(self.tick(), [])

    def test_asks_again_when_the_message_was_not_sent(self):
        self.write(NEW)
        first = self.tick()[0]
        self.assertEqual(self.tick()[0].token, first.token)

    def test_nothing_reaches_the_remote_before_approval(self):
        self.ask()
        self.assertEqual(self.commits(), 1)
        self.assertEqual(git(self.remote, "for-each-ref", "--format=%(refname)"), "refs/heads/main")

    # ---- 승인 ----

    def test_publish_commits_only_the_resume(self):
        event = self.ask()
        out = self.press("publish", event.token)
        self.assertEqual(out.kind, "published")
        self.assertEqual(self.deployed(), NEW.strip())
        self.assertEqual(git(self.remote, "show", "--format=", "--name-only", "main"), rp.RESUME)
        self.assertEqual(self.flow.deploying(), (out.sha, 77))
        self.flow.deployed()
        self.assertEqual(self.tick(), [])

    def test_publish_keeps_other_work_on_main(self):
        event = self.ask()
        self.push_elsewhere("글", "다른 글", "post.md")
        self.assertEqual(self.press("publish", event.token).kind, "published")
        self.assertEqual(git(self.remote, "show", "main:post.md"), "글")

    def test_memo_and_front_matter_never_reach_the_remote(self):
        event = self.ask("%%협상 메모%%\n" + NEW)
        self.press("publish", event.token)
        log = git(self.remote, "log", "-p", "main")
        self.assertNotIn("협상", log)
        self.assertNotIn("title: 이력서", log)

    def test_second_press_does_nothing(self):
        event = self.ask()
        self.press("publish", event.token)
        self.assertEqual(self.press("publish", event.token).kind, "stale")
        self.assertEqual(self.commits(), 2)

    def test_other_people_and_channels_are_ignored(self):
        event = self.ask()
        for user, channel in ((OTHER, ROOM), (ME, 99)):
            for action in ("publish", "hold"):
                self.assertEqual(self.press(action, event.token, user, channel).kind, "denied")
        self.assertEqual(self.commits(), 1)
        self.assertEqual(self.press("publish", event.token).kind, "published")

    def test_unknown_buttons_are_not_ours(self):
        self.assertIsNone(self.flow.press(ME, ROOM, "flex:done:1"))

    # ---- 무효 ----

    def test_edit_after_asking_invalidates_right_away(self):
        event = self.ask()
        self.write(NEW + "- 더\n", age=0)
        self.assertEqual([(e.kind, e.message_id) for e in self.tick()], [("close", 77)])
        self.assertEqual(self.press("publish", event.token).kind, "stale")
        self.assertEqual(self.commits(), 1)

    def test_edit_just_before_the_press_is_caught(self):
        event = self.ask()
        self.write(NEW + "- 더\n", age=0)
        self.assertEqual(self.press("publish", event.token).kind, "stale")
        self.assertEqual(self.commits(), 1)

    def test_deployed_resume_changed_since_asking(self):
        event = self.ask()
        self.push_elsewhere(BASE + "- 직접 고침\n", "직접")
        self.assertEqual(self.press("publish", event.token).kind, "stale")
        self.assertIn("직접 고침", self.deployed())
        again = self.tick()
        self.assertEqual([e.kind for e in again], ["ask"])
        self.assertIn("-- 직접 고침", again[0].text)

    def test_denylist_added_after_asking_blocks(self):
        event = self.ask()
        (self.vault / ".publish-denylist").write_text("새 설명\n", encoding="utf-8")
        self.assertEqual(self.press("publish", event.token).kind, "stale")
        self.assertEqual(self.commits(), 1)

    # ---- 보류 ----

    def test_hold_until_the_next_edit(self):
        event = self.ask()
        self.assertEqual(self.press("hold", event.token).kind, "held")
        self.assertEqual(self.tick(), [])
        self.flow = rp.Flow(self.config)
        self.assertEqual(self.tick(), [])
        self.write(NEW + "- 더\n", age=0)
        self.assertEqual(self.tick(), [])
        self.write(NEW)
        self.assertEqual([e.kind for e in self.tick()], ["ask"])

    # ---- 검사 실패 ----

    def test_blocked_once_without_content(self):
        self.write(NEW + "Foo Corp\n")
        events = self.tick()
        self.assertEqual([e.kind for e in events], ["blocked"])
        self.assertIn("차단어", events[0].text)
        self.assertNotIn("Foo", events[0].text)
        self.assertEqual([e.kind for e in self.tick()], ["blocked"])
        self.flow.warned(events[0].token)
        self.assertEqual(self.tick(), [])
        self.assertEqual([e.kind for e in rp.Flow(self.config).tick(self.now)], [])

    def test_missing_source_is_reported(self):
        self.config.source.unlink()
        self.assertEqual([e.kind for e in self.tick()], ["blocked"])

    # ---- 고장과 재시작 ----

    def reject_pushes(self):
        hook = self.remote / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        return hook

    def test_push_failure_keeps_the_site_and_asks_again(self):
        event = self.ask()
        hook = self.reject_pushes()
        self.assertEqual(self.press("publish", event.token).kind, "failed")
        self.assertEqual(self.commits(), 1)
        hook.unlink()
        again = self.tick()
        self.assertEqual([e.kind for e in again], ["ask"])
        self.flow.asked(again[0].token, 78)
        self.assertEqual(self.press("publish", again[0].token).kind, "published")
        self.assertEqual(self.commits(), 2)

    def test_restart_keeps_the_question(self):
        event = self.ask()
        self.flow = rp.Flow(self.config)
        self.assertEqual(self.tick(), [])
        self.assertEqual(self.press("publish", event.token).kind, "published")

    def test_restart_after_push_still_reports_the_deploy(self):
        event = self.ask()
        out = self.press("publish", event.token)
        self.assertEqual(rp.Flow(self.config).deploying(), (out.sha, 77))

    def test_crash_between_push_and_saving(self):
        event = self.ask()
        out = self.press("publish", event.token)
        state = json.loads(self.config.state.read_text())
        state["pending"].update(stage="publishing", sha=None)
        self.config.state.write_text(json.dumps(state))
        self.assertEqual(rp.Flow(self.config).deploying(), (out.sha, 77))

    def test_crash_before_push_asks_again(self):
        self.ask()
        state = json.loads(self.config.state.read_text())
        state["pending"]["stage"] = "publishing"
        self.config.state.write_text(json.dumps(state))
        self.flow = rp.Flow(self.config)
        self.assertIsNone(self.flow.deploying())
        self.assertIn("ask", [e.kind for e in self.tick()])

    def test_change_while_the_program_was_off(self):
        self.write(NEW)
        self.assertEqual([e.kind for e in rp.Flow(self.config).tick(self.now)], ["ask"])

    def test_state_file_is_private(self):
        self.ask()
        self.assertEqual(self.config.state.stat().st_mode & 0o777, 0o600)


class DeployStatusTest(unittest.TestCase):
    def status(self, *runs):
        return rp.deploy_result({"workflow_runs": [{"event": "push", "status": s, "conclusion": c} for s, c in runs]})

    def test_results(self):
        self.assertIsNone(self.status())
        self.assertIsNone(self.status(("in_progress", None)))
        self.assertEqual(self.status(("completed", "success")), "success")
        self.assertEqual(self.status(("completed", "failure")), "failure")


if __name__ == "__main__":
    unittest.main()
