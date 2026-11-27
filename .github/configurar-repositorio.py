import argparse
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "ponte-discord-clickup"


def configure(repository, branch):
    match = re.fullmatch(
        r"(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9_.-]+?)(?:\.git)?/?",
        repository.strip(),
    )
    if not match:
        raise ValueError("Informe CONTA/REPO ou a URL pública do GitHub.")
    owner, name = match.groups()
    if name in {".", ".."} or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", branch):
        raise ValueError("Confira o nome do repositório e da branch.")

    replacements = {
        "__GITHUB_REPO__": f"{owner}/{name}",
        "__GITHUB_BRANCH__": f"refs/heads/{branch}",
        "__GITHUB_OWNER__": owner,
        "__GITHUB_IMAGE__": f"{owner}/{name}".lower(),
    }
    manifest = APP / "umbrel-app.yml"
    compose = APP / "docker-compose.yml"
    manifests = {path: path.read_text(encoding="utf-8") for path in (manifest, compose)}
    if "__GITHUB_REPO__" not in manifests[manifest]:
        target = f"https://github.com/{owner}/{name}\n"
        if (
            f"repo: {target}" in manifests[manifest]
            and f"refs/heads/{branch}/" in manifests[manifest]
            and f"ghcr.io/{owner.lower()}/{name.lower()}:" in manifests[compose]
        ):
            return
        raise ValueError("O pacote já tem outro destino. Use uma cópia original do pacote para trocá-lo.")

    for path, text in manifests.items():
        for placeholder, value in replacements.items():
            text = text.replace(placeholder, value)
        path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Vincula o catálogo Umbrel ao seu repositório.")
    parser.add_argument("repository")
    parser.add_argument("--branch", default="main")
    args = parser.parse_args()
    try:
        configure(args.repository, args.branch)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    print("O catálogo está vinculado ao repositório.")
