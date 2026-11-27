import asyncio
import hashlib
import logging
import os
import re
import sqlite3
import sys
import time
import tomllib
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import aiohttp
import discord


ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("encaminhador")
EMPTY_MESSAGE = "Mensagem sem conteúdo de texto."


def load_config():
    path = ROOT / "config.toml"
    with path.open("rb") as file:
        config = tomllib.load(file)
    for name in (
        "discord_token",
        "discord_channel_id",
        "clickup_token",
        "clickup_workspace_id",
        "clickup_channel_id",
    ):
        value = str(config.get(name, "")).strip()
        if not value:
            raise ValueError(f"Preencha {name} em config.toml.")
        config[name] = value
    for name in ("discord_channel_id", "clickup_workspace_id"):
        if not config[name].isascii() or not config[name].isdecimal():
            raise ValueError(f"{name} precisa ser um ID numérico.")
    return config


def open_database(path, first_cursor):
    database = sqlite3.connect(path)
    database.executescript(
        """
        CREATE TABLE IF NOT EXISTS history (
            slot INTEGER PRIMARY KEY CHECK (slot = 1),
            cursor INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY,
            content TEXT
        );
        CREATE INDEX IF NOT EXISTS pending_messages
            ON messages(id) WHERE content IS NOT NULL;
        """
    )
    with database:
        database.execute(
            "INSERT INTO history(slot, cursor) VALUES (1, ?) ON CONFLICT DO NOTHING",
            (first_cursor,),
        )
        update_pending_messages(database)
    return database


def update_pending_messages(database):
    version = database.execute("PRAGMA user_version").fetchone()[0]
    if version >= 2:
        return

    if version == 0:
        remove_legacy_message_links(database)

    avatar = re.compile(
        r"(?m)^!\[Foto de (.+?)\]\(https://avatars\d*\.githubusercontent\.com/[^\s)]+\)"
        r" (?=\*\*\1\*\*)"
    )
    pending = database.execute(
        "SELECT id, content FROM messages WHERE content LIKE '%![Foto de %'"
    ).fetchall()
    for message_id, content in pending:
        body = avatar.sub("", content)
        if body != content:
            database.execute(
                "UPDATE messages SET content = ? WHERE id = ?", (body, message_id)
            )
    database.execute("PRAGMA user_version = 2")


def remove_legacy_message_links(database):
    pending = database.execute(
        "SELECT id, content FROM messages WHERE content LIKE 'Discord · #%'"
    ).fetchall()
    for message_id, content in pending:
        previous_body, _, original = content.rpartition("\n\nOriginal: ")
        if not re.fullmatch(rf"https://discord\.com/channels/\d+/\d+/{message_id}", original):
            continue
        body = previous_body.partition("\n\n")[2]
        body = re.sub(r"(?:^|\n\n)Em resposta a: https://discord\.com/channels/\d+/\d+/\d+$", "", body)
        database.execute(
            "UPDATE messages SET content = ? WHERE id = ?", (body or EMPTY_MESSAGE, message_id)
        )


def markdown_label(text):
    return re.sub(r"([\\\x60*_~\[\]<>])", r"\\\1", " ".join(text.split()))


def markdown_destination(url):
    return quote(url, safe=":/?#[]@!$&'*+,;=%~")


def markdown_link(text, url):
    label = markdown_label(text)
    if url and url.startswith(("https://", "http://")):
        return f"[{label}]({markdown_destination(url)})"
    return label


def format_embed(embed, message_text):
    lines = []
    if embed.author.name:
        lines.append(f"**{markdown_label(embed.author.name)}**")

    if embed.title and embed.title != message_text:
        lines.append(f"**{markdown_link(embed.title, embed.url)}**")
    elif embed.url and not embed.title and embed.url != message_text:
        lines.append(embed.url)
    if embed.description and embed.description != message_text:
        lines.append(embed.description)
    for field in embed.fields:
        heading = markdown_label(field.name)
        lines.append(f"**{heading}**\n{field.value}")
    if embed.image.url and embed.image.url != message_text:
        lines.append(markdown_link("Imagem", embed.image.url))
    return "\n".join(lines)


def format_message(message):
    text = message.clean_content or message.system_content
    parts = [text] if text else []
    for embed in message.embeds:
        card = format_embed(embed, text)
        if card:
            parts.append(card)
    for attachment in message.attachments:
        parts.append(f"Anexo: {markdown_link(attachment.filename, attachment.url)}")
    for sticker in message.stickers:
        parts.append(f"Figurinha: {markdown_link(sticker.name, sticker.url)}")
    body = "\n\n".join(parts).strip() or EMPTY_MESSAGE
    # Count conservatively in UTF-16 units and leave room for the truncation note.
    encoded = body.encode("utf-16-le")
    if len(encoded) > 78_000:
        body = encoded[:78_000].decode("utf-16-le", errors="ignore") + "\n[Texto cortado]"
    return body


def retry_delay(headers, now):
    try:
        return max(1.0, float(headers["Retry-After"]))
    except (KeyError, ValueError):
        try:
            return max(1.0, float(headers["X-RateLimit-Reset"]) - now + 1)
        except (KeyError, ValueError):
            return 60.0


class Relay(discord.Client):
    def __init__(self, source_id, database, report=None):
        intents = discord.Intents.none()
        intents.guilds = True
        intents.guild_messages = True
        intents.message_content = True
        super().__init__(intents=intents)
        self.source_id = source_id
        self.database = database
        self.report = report or (lambda event, value: None)
        self.queued = asyncio.Event()
        self.check_history = asyncio.Event()

    def record(self, message, from_history=False):
        with self.database:
            self.database.execute(
                "INSERT INTO messages(id, content) VALUES (?, ?) ON CONFLICT DO NOTHING",
                (message.id, format_message(message)),
            )
            # Live events can arrive ahead of gaps. Only a history scan can move this cursor.
            if from_history:
                self.database.execute(
                    "UPDATE history SET cursor = MAX(cursor, ?) WHERE slot = 1",
                    (message.id,),
                )
        self.queued.set()

    async def on_message(self, message):
        if message.channel.id == self.source_id and message.guild is not None:
            self.record(message)

    async def on_ready(self):
        LOG.info("Bot conectado ao Discord. Canal de origem %s.", self.source_id)
        self.report("source", "checking")
        self.check_history.set()

    async def on_resumed(self):
        self.report("source", "checking")
        self.check_history.set()

    async def on_disconnect(self):
        self.report("source", "reconnecting")

    async def recover_history(self):
        while True:
            await self.wait_until_ready()
            self.check_history.clear()
            try:
                channel = self.get_channel(self.source_id) or await self.fetch_channel(
                    self.source_id
                )
                if not isinstance(channel, (discord.TextChannel, discord.Thread)):
                    raise ValueError("Informe o ID de um canal de texto ou tópico do servidor.")
                member = channel.guild.me
                if member:
                    permissions = channel.permissions_for(member)
                    if not permissions.view_channel or not permissions.read_message_history:
                        raise ValueError("Permissões para ver o canal e ler o histórico são necessárias.")
                cursor = self.database.execute(
                    "SELECT cursor FROM history WHERE slot = 1"
                ).fetchone()[0]
                async for message in channel.history(
                    limit=None, after=discord.Object(id=cursor), oldest_first=True
                ):
                    self.record(message, from_history=True)
                self.report("source", "ready")
            except (discord.DiscordException, aiohttp.ClientError, TimeoutError, ValueError) as error:
                self.report("source", "source_error")
                LOG.warning(
                    "Falha ao consultar o histórico do Discord (%s). Verifique o ID e as permissões.",
                    getattr(error, "status", type(error).__name__),
                )
            try:
                await asyncio.wait_for(self.check_history.wait(), timeout=60)
            except TimeoutError:
                pass

    async def deliver(self, session, url):
        backoff = 1
        while True:
            self.queued.clear()
            pending = self.database.execute(
                "SELECT id, content FROM messages WHERE content IS NOT NULL ORDER BY id LIMIT 1"
            ).fetchone()
            if pending is None:
                await self.queued.wait()
                continue
            message_id, content = pending
            payload = {"type": "message", "content_format": "text/md", "content": content}

            try:
                async with session.post(url, json=payload, allow_redirects=False) as response:
                    status = response.status
                    delay = retry_delay(response.headers, time.time()) if status == 429 else backoff
            except (aiohttp.ClientError, TimeoutError) as error:
                status = type(error).__name__
                delay = backoff

            if status == 201:
                with self.database:
                    self.database.execute(
                        "UPDATE messages SET content = NULL WHERE id = ?", (message_id,)
                    )
                LOG.info("Mensagem %s publicada no ClickUp.", message_id)
                self.report("delivery", "sent")
                backoff = 1
                continue

            if isinstance(status, int) and 300 <= status < 500 and status != 429:
                delay = 60
                self.report("delivery", "access_error")
                LOG.error(
                    "ClickUp retornou HTTP %s. Verifique o token, os IDs e o acesso ao Chat.",
                    status,
                )
            else:
                self.report("delivery", "limited" if status == 429 else "retry")
            LOG.warning("Mensagem %s pendente (%s). Nova tentativa em %.0f s.", message_id, status, delay)
            await asyncio.sleep(delay)
            backoff = min(backoff * 2, 60)


async def run(config, *, state_dir=None, report=None):
    source_id = int(config["discord_channel_id"])
    workspace = config["clickup_workspace_id"]
    target = quote(config["clickup_channel_id"], safe="")
    url = f"https://api.clickup.com/api/v3/workspaces/{workspace}/chat/channels/{target}/messages"
    route = hashlib.sha256(f"{source_id}/{workspace}/{target}".encode()).hexdigest()
    if state_dir is None:
        state_dir = Path(os.getenv("RELAY_DATA_DIR", ROOT / "data"))
    state_dir.mkdir(parents=True, exist_ok=True)
    first_cursor = discord.utils.time_snowflake(datetime.now(timezone.utc))
    headers = {"Authorization": config["clickup_token"], "Accept": "application/json"}

    with closing(open_database(state_dir / f"{route}.sqlite3", first_cursor)) as database:
        client = Relay(source_id, database, report)
        timeout = aiohttp.ClientTimeout(total=20)
        async with client, aiohttp.ClientSession(headers=headers, timeout=timeout) as session:
            connection_error = None
            async with asyncio.TaskGroup() as tasks:
                history = tasks.create_task(client.recover_history())
                delivery = tasks.create_task(client.deliver(session, url))
                try:
                    await client.start(config["discord_token"])
                except discord.LoginFailure:
                    connection_error = "O Discord recusou o token do bot."
                except discord.PrivilegedIntentsRequired:
                    connection_error = "Ative Intenção de conteúdo da mensagem no bot do Discord."
                finally:
                    history.cancel()
                    delivery.cancel()
            if connection_error:
                raise ValueError(connection_error)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        asyncio.run(run(load_config()))
    except FileNotFoundError:
        sys.exit("Copie config.example.toml para config.toml e preencha os dados.")
    except KeyboardInterrupt:
        LOG.info("Bot encerrado.")
    except ValueError as error:
        sys.exit(str(error))
