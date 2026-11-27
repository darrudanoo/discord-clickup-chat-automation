import asyncio
import json
import logging
import os
import re
import secrets
import tempfile
import tomllib
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from string import Template

from aiohttp import web
from markdown_it import MarkdownIt

from relay import run


ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("ponte")
FIELDS = {
    "discord_token": "Token do bot do Discord",
    "discord_channel_id": "ID do canal do Discord",
    "clickup_token": "Token pessoal do ClickUp",
    "clickup_workspace_id": "ID do espaço de trabalho do ClickUp",
    "clickup_channel_id": "ID do canal do Chat do ClickUp",
}
TOKEN_FIELDS = ("discord_token", "clickup_token")
STATUS_TEXT = {
    "setup": "Aguardando configuração",
    "connecting": "Conectando ao Discord",
    "checking": "Verificando o canal do Discord",
    "ready": "Canal do Discord monitorado",
    "reconnecting": "Reconectando ao Discord",
    "source_error": "Confira o ID e as permissões do canal do Discord",
    "error": "A conexão precisa de atenção",
}
DELIVERY_TEXT = {
    "waiting": "Aguardando a primeira mensagem para confirmar o ClickUp.",
    "sent": "O ClickUp recebeu uma mensagem.",
    "limited": "Limite temporário do ClickUp. A fila será reenviada.",
    "access_error": "Confira o token do ClickUp, os IDs e o acesso ao Chat.",
    "retry": "Envio pendente. O app vai tentar de novo.",
}


def validate_config(values):
    result = {}
    for key, label in FIELDS.items():
        value = str(values.get(key, "")).strip()
        if not value:
            raise ValueError(f"Preencha o campo {label}.")
        if not value.isascii() or any(ord(char) < 33 or ord(char) > 126 for char in value):
            raise ValueError(f"Confira o campo {label}. Cole o valor sem espaços.")
        if len(value) > 512:
            raise ValueError(f"O campo {label} excede o tamanho esperado.")
        result[key] = value
    for key in ("discord_channel_id", "clickup_workspace_id"):
        if not re.fullmatch(r"[1-9][0-9]{0,18}", result[key]) or int(result[key]) >= 2**63:
            raise ValueError(f"Informe apenas os números do campo {FIELDS[key]}.")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,200}", result["clickup_channel_id"]):
        raise ValueError("Copie o valor de id do canal do Chat, sem a URL.")
    return result


def save_config(path, config):
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".config-", delete=False
        ) as file:
            temp_path = Path(file.name)
            for key in FIELDS:
                file.write(f"{key} = {json.dumps(config[key])}\n")
            file.flush()
            os.fsync(file.fileno())
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


class Supervisor:
    def __init__(self, data_dir, runner):
        self.data_dir = data_dir
        self.config_file = data_dir / "config.toml"
        self.runner = runner
        self.config = {}
        self.job = None
        self.lock = asyncio.Lock()
        self.state = "setup"
        self.detail = ""
        self.delivery = "waiting"
        self.last_delivery = ""

    async def load(self):
        self.data_dir.mkdir(parents=True, exist_ok=True)
        try:
            with self.config_file.open("rb") as file:
                self.config = validate_config(tomllib.load(file))
        except FileNotFoundError:
            return
        except (ValueError, OSError):
            self.state = "error"
            self.detail = "Abra a configuração e salve novamente os cinco campos."
            return
        self.start()

    def start(self):
        self.state = "connecting"
        self.detail = ""
        self.delivery = "waiting"
        self.last_delivery = ""
        self.job = asyncio.create_task(self.run_forever())

    async def stop(self):
        if self.job is not None:
            self.job.cancel()
            await asyncio.gather(self.job, return_exceptions=True)
            self.job = None

    async def configure(self, values):
        async with self.lock:
            fields = {key: values.get(key, "").strip() for key in FIELDS}
            for key in TOKEN_FIELDS:
                fields[key] = fields[key] or self.config.get(key, "")
            config = validate_config(fields)
            if config == self.config and self.job is not None and not self.job.done():
                return
            save_config(self.config_file, config)
            await self.stop()
            self.config = config
            self.start()

    def report(self, event, value):
        if event == "source":
            self.state = value
            self.detail = ""
        if event == "delivery":
            self.delivery = value
            if value == "sent":
                self.last_delivery = datetime.now(timezone.utc).isoformat()

    async def run_forever(self):
        while True:
            self.state = "connecting"
            self.detail = ""
            try:
                await self.runner(
                    self.config, state_dir=self.data_dir / "queue", report=self.report
                )
                self.detail = "A conexão foi encerrada. O app vai tentar de novo."
            except ValueError as error:
                self.detail = str(error)
            except Exception as error:
                LOG.error("Falha no encaminhamento (%s).", type(error).__name__)
                self.detail = "O serviço foi interrompido. O app vai tentar de novo."
            self.state = "error"
            await asyncio.sleep(60)

    def status(self):
        return {
            "state": self.state,
            "source": STATUS_TEXT[self.state],
            "detail": self.detail,
            "delivery": self.delivery,
            "deliveryText": DELIVERY_TEXT[self.delivery],
            "lastDelivery": self.last_delivery,
        }


SUPERVISOR = web.AppKey("supervisor", Supervisor)
CSRF = web.AppKey("csrf", str)


def view(name, **values):
    return Template((ROOT / "views" / name).read_text(encoding="utf-8")).substitute(values)


def document(title, active, body, *, status=200):
    return web.Response(
        text=view(
            "layout.html",
            title=title,
            settings_active='aria-current="page"' if active == "settings" else "",
            manual_active='aria-current="page"' if active == "manual" else "",
            body=body,
        ),
        content_type="text/html",
        status=status,
    )


def settings_page(request, message="", *, input_values=None, status=200):
    worker = request.app[SUPERVISOR]
    settings = input_values if input_values is not None else worker.config
    has_token = {
        key: "Token salvo. Preencha para substituir." if worker.config.get(key) else "Cole o token"
        for key in TOKEN_FIELDS
    }
    status_info = worker.status()
    notice = ""
    if message:
        style = "error" if status >= 400 else "success"
        notice = f'<p class="notice {style}" role="status">{escape(message)}</p>'
    body = view(
        "settings.html",
        csrf=request.app[CSRF],
        discord_token_hint=has_token["discord_token"],
        clickup_token_hint=has_token["clickup_token"],
        discord_channel_id=escape(settings.get("discord_channel_id", ""), quote=True),
        clickup_workspace_id=escape(settings.get("clickup_workspace_id", ""), quote=True),
        clickup_channel_id=escape(settings.get("clickup_channel_id", ""), quote=True),
        source=escape(status_info["source"]),
        detail=escape(status_info["detail"]),
        delivery=escape(status_info["deliveryText"]),
        state=status_info["state"],
        delivery_state=status_info["delivery"],
        notice=notice,
    )
    return document("Configuração", "settings", body, status=status)


async def settings(request):
    notice = "Configuração salva." if request.query.get("salvo") == "1" else ""
    return settings_page(request, notice)


async def configure(request):
    if request.content_type != "application/x-www-form-urlencoded":
        raise web.HTTPUnsupportedMediaType(text="Envie o formulário de configuração.")
    form = await request.post()
    csrf = form.get("csrf", "")
    if not isinstance(csrf, str) or not csrf.isascii() or not secrets.compare_digest(csrf, request.app[CSRF]):
        raise web.HTTPForbidden(text="Recarregue a página e tente salvar de novo.")
    try:
        await request.app[SUPERVISOR].configure(form)
    except ValueError as error:
        return settings_page(request, str(error), input_values=form, status=400)
    except OSError:
        return settings_page(request, "O app não conseguiu salvar os dados. Confira o espaço em disco.", status=500)
    raise web.HTTPSeeOther("/?salvo=1")


async def manual(request):
    renderer = MarkdownIt("commonmark", {"html": False}).enable("table")
    renderer.renderer.rules["table_open"] = lambda *_: '<div class="table-scroll"><table>\n'
    renderer.renderer.rules["table_close"] = lambda *_: "</table></div>\n"
    article = renderer.render((ROOT / "manual.md").read_text(encoding="utf-8"))
    return document("Manual de uso", "manual", f'<article class="manual">{article}</article>')


async def status(request):
    return web.json_response(request.app[SUPERVISOR].status())


async def health(request):
    return web.Response(text="ok")


async def secure_headers(request, response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"


async def runtime(app):
    await app[SUPERVISOR].load()
    try:
        yield
    finally:
        await app[SUPERVISOR].stop()


def create_app(data_dir, runner=run):
    app = web.Application(client_max_size=16 * 1024)
    app[SUPERVISOR] = Supervisor(data_dir, runner)
    app[CSRF] = secrets.token_urlsafe(32)
    app.cleanup_ctx.append(runtime)
    app.on_response_prepare.append(secure_headers)
    app.router.add_get("/", settings)
    app.router.add_post("/config", configure)
    app.router.add_get("/manual", manual)
    app.router.add_get("/status", status)
    app.router.add_get("/healthz", health)
    app.router.add_static("/assets", ROOT / "assets")
    return app


def prepare_container_storage(data_dir):
    os.umask(0o077)
    if not hasattr(os, "geteuid") or os.geteuid() != 0:
        return
    if data_dir != Path("/data"):
        raise RuntimeError("O contêiner precisa montar o diretório /data.")
    queue = data_dir / "queue"
    queue.mkdir(parents=True, exist_ok=True)
    for path in (data_dir, queue):
        if path.is_symlink():
            raise RuntimeError("Use um diretório de dados regular.")
        path.chmod(0o700)
        os.chown(path, 1000, 1000)
    for path in (data_dir / "config.toml", *queue.glob("*.sqlite3*")):
        if path.is_file() and not path.is_symlink():
            path.chmod(0o600)
            os.chown(path, 1000, 1000)
    os.setgroups([])
    os.setgid(1000)
    os.setuid(1000)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    data_dir = Path(os.getenv("PONTE_DATA_DIR", "/data"))
    prepare_container_storage(data_dir)
    web.run_app(
        create_app(data_dir),
        host=os.getenv("PONTE_HOST", "0.0.0.0"),
        port=int(os.getenv("PONTE_PORT", "8080")),
        access_log=None,
    )
