"""이력서 승인 봇. 판단은 resume_publish.py가 하고 여기서는 디스코드와 주고받기만 한다.

python3 scripts/resume_bot.py --check   디스코드 없이 원본, 차단어, 배포본을 확인한다
python3 scripts/resume_bot.py           봇을 켠다. 토큰은 키체인의 blog-resume-bot에서 읽는다
"""
import argparse
import asyncio
import io
import subprocess
import sys
import time
from pathlib import Path

from resume_publish import Blocked, Config, Flow, describe_change, fetch_deploy_result, normalize

CONFIG = Path.home() / ".config/blog-resume/config.json"
KEYCHAIN_SERVICE = "blog-resume-bot"
CHECK_SECONDS = 60
DEPLOY_CHECK_SECONDS = 30
DEPLOY_TIMEOUT_SECONDS = 900
MESSAGE_LIMIT = 2000


def log(message: str):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), message, flush=True)


def question(change: str) -> tuple[str, str | None]:
    """(메시지, 길어서 파일로 붙일 내용). 바뀐 내용을 잘라서 보여주지 않는다."""
    title = "**이력서가 바뀌었습니다. 공개할까요?**\n"
    text = title + "```diff\n" + change.replace("```", "`\u200b``") + "\n```"
    if len(text) <= MESSAGE_LIMIT:
        return text, None
    return title + "바뀐 부분이 길어 파일로 붙입니다. 모두 읽고 눌러 주세요.", change


def deploy_message(result: str | None, age: float) -> str | None:
    if result == "success":
        return "공개했습니다. 배포가 끝났습니다."
    if result:
        return f"배포에 실패했습니다({result}). 사이트에는 이전 이력서가 남아 있습니다. GitHub Actions를 확인해 주세요."
    if age > DEPLOY_TIMEOUT_SECONDS:
        return "올렸지만 15분 안에 배포가 끝나지 않았습니다. GitHub Actions를 확인해 주세요."
    return None


def make_client(flow: Flow):
    import discord

    config = flow.config
    lock = asyncio.Lock()  # 확인과 버튼이 겹치지 않게 한다

    class Bot(discord.Client):
        async def setup_hook(self):
            self.room = await self.fetch_channel(config.channel_id)
            self.watcher = asyncio.create_task(self.watch())

        async def watch(self):
            last_error = None
            while True:
                try:
                    async with lock:
                        waiting = await self.step()
                    last_error = None
                except Exception as e:  # 네트워크가 끊겨도 다음 차례에 이어서 한다
                    error = f"{type(e).__name__}: {e}"
                    if error != last_error:
                        log(f"확인 실패: {error}")
                    last_error, waiting = error, False
                await asyncio.sleep(DEPLOY_CHECK_SECONDS if waiting else CHECK_SECONDS)

        async def step(self) -> bool:
            deploying = flow.deploying()
            if deploying:
                sha, message_id = deploying
                try:
                    result = await asyncio.to_thread(fetch_deploy_result, config.repo, sha)
                except OSError:
                    result = None
                text = deploy_message(result, flow.deploy_age())
                if text is None:
                    return True
                await self.rewrite(message_id, text)
                flow.deployed()
                log(f"배포 확인: {result}")
            for event in await asyncio.to_thread(flow.tick, time.time()):
                log(event.kind)
                if event.kind == "ask":
                    text, attachment = question(event.text)
                    files = [discord.File(io.BytesIO(attachment.encode()), "resume.diff")] if attachment else []
                    message = await self.room.send(text, files=files, view=self.buttons(event.token))
                    flow.asked(event.token, message.id)
                elif event.kind == "close":
                    await self.rewrite(event.message_id, event.text)
                else:
                    await self.room.send(event.text)
                    flow.warned(event.token)
            return False

        def buttons(self, token):
            view = discord.ui.View(timeout=None)
            view.add_item(discord.ui.Button(label="공개", style=discord.ButtonStyle.success, custom_id=f"resume:publish:{token}"))
            view.add_item(discord.ui.Button(label="보류", style=discord.ButtonStyle.secondary, custom_id=f"resume:hold:{token}"))
            return view

        async def rewrite(self, message_id, text):
            """결과를 같은 메시지에 남기고 버튼을 뗀다. 메시지가 지워졌으면 새로 보낸다."""
            try:
                if message_id:
                    await self.room.get_partial_message(message_id).edit(content=text, view=None)
                    return
            except discord.NotFound:
                pass
            await self.room.send(text)

        async def on_ready(self):
            log("연결됨")

        async def on_interaction(self, interaction):
            # 메시지에 붙은 View가 아니라 여기서 받는다. 다시 켜져도 예전 버튼이 동작한다
            if interaction.type is not discord.InteractionType.component:
                return
            await interaction.response.defer()
            async with lock:
                outcome = await asyncio.to_thread(
                    flow.press, interaction.user.id, interaction.channel_id, interaction.data["custom_id"]
                )
            if outcome is None:
                return
            log(f"버튼: {outcome.kind}")
            if outcome.kind == "denied":
                await interaction.followup.send(outcome.text, ephemeral=True)
            else:
                await self.rewrite(interaction.message.id, outcome.text)

    return Bot(intents=discord.Intents.none(), allowed_mentions=discord.AllowedMentions.none())


def check(flow: Flow) -> int:
    """상태를 바꾸지 않고 준비가 됐는지만 본다. 이력서 내용은 바뀐 줄 수만 적는다."""
    try:
        source = flow._read()[0]
    except Blocked as e:
        print(f"원본: {e}")
        return 1
    problems = flow._problems(source)
    print("검사:", "; ".join(problems) or "통과")
    base, text = flow.site.deployed(), normalize(source)
    changed = [x for x in describe_change(base, text).split("\n") if x[:1] in ("+", "-")] if base != text else []
    print("배포본과", f"다름({len(changed)}줄)" if changed else "같음")
    return 1 if problems else 0


def read_token() -> str:
    found = subprocess.run(
        ["/usr/bin/security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"], capture_output=True, text=True
    )
    if found.returncode or not found.stdout.strip():
        raise SystemExit(f"키체인에 {KEYCHAIN_SERVICE} 토큰이 없다")
    return found.stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser(description="이력서 승인 봇")
    ap.add_argument("--config", type=Path, default=CONFIG)
    ap.add_argument("--check", action="store_true", help="디스코드 없이 준비 상태만 확인한다")
    args = ap.parse_args()
    config = Config.load(args.config)
    if args.check:
        return check(Flow(config, recover=False))  # 켜져 있는 봇의 상태를 건드리지 않는다
    token = read_token()
    make_client(Flow(config)).run(token)
    return 0


if __name__ == "__main__":
    sys.exit(main())
