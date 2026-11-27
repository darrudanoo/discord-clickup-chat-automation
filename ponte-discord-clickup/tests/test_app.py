import asyncio
import os
import re
import struct
import sys
import tempfile
import tomllib
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import yaml
from aiohttp import ClientSession, web
from aiohttp.test_utils import TestClient, TestServer

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP / "container"))
import relay
import server

CONFIG = {
    "discord_token": "discord-token-exemplo",
    "discord_channel_id": "123456789012345678",
    "clickup_token": "pk_token-exemplo",
    "clickup_workspace_id": "12345678",
    "clickup_channel_id": "demo-chat_123",
}


class AppTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.starts = []
        self.stopped = 0

    async def runner(self, config, *, state_dir, report):
        self.starts.append((dict(config), state_dir))
        report("source", "ready")
        try:
            await asyncio.Future()
        finally:
            self.stopped += 1

    async def wait_ready(self, client):
        async with asyncio.timeout(3):
            while True:
                async with client.get("/status") as response:
                    if (await response.json())["state"] == "ready":
                        return
                await asyncio.sleep(0.02)

    async def test_form_save_token_rotation_and_restart(self):
        async with TestClient(TestServer(server.create_app(self.directory, self.runner))) as client:
            async with client.get("/") as response:
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                csrf = re.search(r'name="csrf" value="([^"]+)"', await response.text()).group(1)
            async with client.get("/status") as response:
                self.assertEqual((await response.json())["state"], "setup")
            async with client.post("/config", data=CONFIG, allow_redirects=False) as response:
                self.assertEqual(response.status, 403)
            config_file = self.directory / "config.toml"
            bad = dict(CONFIG, csrf=csrf, discord_channel_id="https://discord.com/channels/1/2")
            async with client.post("/config", data=bad, allow_redirects=False) as response:
                self.assertEqual(response.status, 400)
                self.assertNotIn(CONFIG["discord_token"], await response.text())
            self.assertFalse(config_file.exists())
            async with client.post("/config", data=dict(CONFIG, csrf=csrf), allow_redirects=False) as response:
                self.assertEqual(response.status, 303)
            await self.wait_ready(client)
            self.assertEqual(self.starts, [(CONFIG, self.directory / "queue")])
            with config_file.open("rb") as file:
                self.assertEqual(tomllib.load(file), CONFIG)
            async with client.get("/") as response:
                html = await response.text()
                self.assertIn("Token salvo", html)
                self.assertNotIn(CONFIG["discord_token"], html)
                self.assertNotIn(CONFIG["clickup_token"], html)
            async with client.get("/manual") as response:
                html = await response.text()
                for field in CONFIG:
                    self.assertIn(field, html)
            blank = dict(CONFIG, csrf=csrf, discord_token="", clickup_token="")
            async with client.post("/config", data=blank, allow_redirects=False) as response:
                self.assertEqual(response.status, 303)
            self.assertEqual(len(self.starts), 1)
            edited = dict(blank, clickup_token="pk_replacement")
            async with client.post("/config", data=edited, allow_redirects=False) as response:
                self.assertEqual(response.status, 303)
            await self.wait_ready(client)
            self.assertEqual(self.stopped, 1)
            self.assertEqual(self.starts[-1][0], dict(CONFIG, clickup_token="pk_replacement"))
        async with TestClient(TestServer(server.create_app(self.directory, self.runner))) as client:
            await self.wait_ready(client)
        self.assertEqual((len(self.starts), self.stopped), (3, 3))

    async def test_pending_delivery_recovers_and_preserves_github_format(self):
        attempts = []
        states = []

        async def receive(request):
            self.assertEqual(request.headers["Authorization"], CONFIG["clickup_token"])
            attempts.append(await request.json())
            if len(attempts) == 1:
                return web.Response(status=429, headers={"Retry-After": "1"})
            return web.Response(status=201)

        fake_clickup = web.Application()
        fake_clickup.router.add_post("/messages", receive)
        embed = relay.discord.Embed(
            title="[projeto:main] 1 new commit",
            url="https://github.com/demo/project/compare/abc...def",
            description="[abc1234](https://github.com/demo/project/commit/abc1234) Atualiza exemplo",
        ).set_author(name="conta-github", icon_url="https://avatars.githubusercontent.com/u/42")
        message = SimpleNamespace(
            id=101, guild=object(), channel=SimpleNamespace(id=7), clean_content="",
            system_content="", embeds=[embed], attachments=[], stickers=[],
        )
        path = self.directory / "queue.sqlite3"
        with closing(relay.open_database(path, 100)) as database:
            client = relay.Relay(7, database)
            await client.on_message(message)
            await client.close()
        with closing(relay.open_database(path, 999)) as database:
            self.assertEqual(database.execute("SELECT cursor FROM history").fetchone(), (100,))
            client = relay.Relay(7, database, lambda kind, state: states.append((kind, state)))
            client.record(message, from_history=True)
            self.assertEqual(database.execute("SELECT count(*) FROM messages").fetchone(), (1,))
            async with TestServer(fake_clickup) as endpoint:
                async with ClientSession(headers={"Authorization": CONFIG["clickup_token"]}) as session:
                    worker = asyncio.create_task(client.deliver(session, endpoint.make_url("/messages")))
                    try:
                        async with asyncio.timeout(5):
                            while ("delivery", "sent") not in states:
                                await asyncio.sleep(0.02)
                    finally:
                        worker.cancel()
                        await asyncio.gather(worker, return_exceptions=True)
            await client.close()
            self.assertEqual(database.execute("SELECT content FROM messages").fetchone(), (None,))
        self.assertEqual(states, [("delivery", "limited"), ("delivery", "sent")])
        self.assertEqual(attempts[0], attempts[1])
        self.assertEqual(attempts[0]["content_format"], "text/md")
        content = attempts[0]["content"]
        self.assertTrue(content.startswith("**conta-github**\n"))
        self.assertIn("[abc1234]", content)
        self.assertNotIn("Original:", content)
        self.assertNotIn("githubusercontent.com", content)


class CatalogTests(unittest.TestCase):
    def test_catalog_and_gallery(self):
        def load(file):
            return yaml.safe_load(file.read_text(encoding="utf-8"))

        store = load(APP.parent / "umbrel-app-store.yml")
        manifest = load(APP / "umbrel-app.yml")
        compose = load(APP / "docker-compose.yml")
        self.assertEqual(manifest["id"], APP.name)
        self.assertTrue(manifest["id"].startswith(store["id"] + "-"))
        self.assertEqual(manifest["manifestVersion"], 1)
        self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
        services = compose["services"]
        self.assertEqual(services["app_proxy"]["environment"]["APP_HOST"], APP.name + "_web_1")
        self.assertNotIn("ports", services["web"])
        self.assertEqual(services["web"]["volumes"], ["${APP_DATA_DIR}/data:/data"])
        self.assertTrue(services["web"]["image"].endswith(":" + manifest["version"]))
        expected = os.getenv("PONTE_EXPECTED_REPO", "").lower()
        if expected:
            self.assertEqual(manifest["repo"].lower(), f"https://github.com/{expected}")
            self.assertEqual(services["web"]["image"], f"ghcr.io/{expected}:{manifest['version']}")
            for url in [manifest["icon"], *manifest["gallery"]]:
                self.assertIn(expected, url.lower())
        self.assertEqual(len(manifest["gallery"]), 3)
        for url in manifest["gallery"]:
            file = APP / "gallery" / url.rsplit("/", 1)[-1]
            with file.open("rb") as image:
                header = image.read(24)
            self.assertTrue(header.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual(struct.unpack(">II", header[16:24]), (1280, 800))
