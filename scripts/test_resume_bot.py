import asyncio
import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resume_bot as bot
from test_resume_publish import BASE, ME, NEW, OTHER, ROOM, FlowTest


class MessageTest(unittest.TestCase):
    def test_short_change_is_shown_whole(self):
        text, attachment = bot.question("-앞\n+뒤 ```")
        self.assertIn("-앞\n+뒤", text)
        self.assertEqual(text.count("```"), 2)
        self.assertIsNone(attachment)

    def test_long_change_is_attached_whole(self):
        change = "+가\n" * 1500
        text, attachment = bot.question(change)
        self.assertLessEqual(len(text), bot.MESSAGE_LIMIT)
        self.assertEqual(attachment, change)

    def test_deploy_message(self):
        self.assertIsNone(bot.deploy_message(None, 10))
        self.assertIn("끝났습니다", bot.deploy_message("success", 10))
        self.assertIn("이전 이력서", bot.deploy_message("failure", 10))
        self.assertIn("15분", bot.deploy_message(None, 901))


class Room:
    def __init__(self):
        self.messages = {}

    async def send(self, text, files=(), view=None):
        message_id = 100 + len(self.messages)
        self.messages[message_id] = SimpleNamespace(text=text, view=view)
        return SimpleNamespace(id=message_id)

    def get_partial_message(self, message_id):
        async def edit(content, view):
            self.messages[message_id] = SimpleNamespace(text=content, view=view)
        return SimpleNamespace(edit=edit)


@unittest.skipUnless(importlib.util.find_spec("discord"), "discord.py가 없다")
class BotTest(FlowTest):
    """FlowTest의 임시 저장소를 그대로 쓴다"""

    def client(self, room):
        client = bot.make_client(self.flow)
        client.room = room
        return client

    async def click(self, client, room, label, user=ME):
        import discord
        message_id = max(i for i, m in room.messages.items() if m.view)
        button = next(b for b in room.messages[message_id].view.children if b.label == label)
        replies = []

        async def defer():
            pass

        async def reply(text, ephemeral):
            replies.append((text, ephemeral))
        await client.on_interaction(SimpleNamespace(
            type=discord.InteractionType.component, user=SimpleNamespace(id=user), channel_id=ROOM,
            data={"custom_id": button.custom_id}, message=SimpleNamespace(id=message_id),
            response=SimpleNamespace(defer=defer), followup=SimpleNamespace(send=reply),
        ))
        return message_id, replies

    def run_bot(self, scenario):
        self.write(NEW)
        with mock.patch("time.time", return_value=self.now), mock.patch.object(bot, "log"):
            asyncio.run(scenario())

    def test_bot_publish_and_deploy(self):
        async def scenario():
            room = Room()
            client = self.client(room)
            await client.step()
            _, replies = await self.click(client, room, "공개", user=OTHER)
            self.assertTrue(replies[0][1])
            self.assertEqual(self.commits(), 1)
            message_id, _ = await self.click(client, room, "공개")
            self.assertEqual(self.deployed(), NEW.strip())
            self.assertIsNone(room.messages[message_id].view)
            with mock.patch.object(bot, "fetch_deploy_result", return_value=None):
                self.assertTrue(await client.step())
            with mock.patch.object(bot, "fetch_deploy_result", return_value="success"):
                self.assertFalse(await client.step())
            self.assertIn("끝났습니다", room.messages[message_id].text)
            self.assertEqual(len(room.messages), 1)
        self.run_bot(scenario)

    def test_bot_hold_and_restart(self):
        async def scenario():
            room = Room()
            await self.client(room).step()
            self.flow = bot.Flow(self.config)
            message_id, _ = await self.click(self.client(room), room, "보류")
            self.assertIn("보류", room.messages[message_id].text)
            self.assertEqual(self.commits(), 1)
        self.run_bot(scenario)


# 상속으로 다시 실행되는 FlowTest의 테스트를 뺀다
for name in [n for n in dir(FlowTest) if n.startswith("test_")]:
    setattr(BotTest, name, None)
del FlowTest

if __name__ == "__main__":
    unittest.main()
