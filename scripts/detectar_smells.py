import ast
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

LIMITE_METODOS = 5
LIMITE_LINHAS = 80
LIMITE_ATRIBUTOS = 5


def analisar_arquivo(caminho: Path) -> list[dict]:
    codigo = caminho.read_text(encoding="utf-8")
    arvore = ast.parse(codigo, filename=str(caminho))
    ocorrencias = []

    for node in ast.walk(arvore):
        if isinstance(node, ast.ClassDef):
            metodos = [
                n for n in node.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            atributos = set()
            for sub in ast.walk(node):
                if (
                    isinstance(sub, ast.Attribute)
                    and isinstance(sub.value, ast.Name)
                    and sub.value.id == "self"
                ):
                    atributos.add(sub.attr)

            linha_inicio = node.lineno
            linha_fim = getattr(node, "end_lineno", linha_inicio)
            total_linhas = linha_fim - linha_inicio + 1

            motivos = []
            if len(metodos) > LIMITE_METODOS:
                motivos.append(f"{len(metodos)} métodos (limite: {LIMITE_METODOS})")
            if total_linhas > LIMITE_LINHAS:
                motivos.append(f"{total_linhas} linhas (limite: {LIMITE_LINHAS})")
            if len(atributos) > LIMITE_ATRIBUTOS:
                motivos.append(f"{len(atributos)} atributos (limite: {LIMITE_ATRIBUTOS})")

            if motivos:
                ocorrencias.append(
                    {
                        "arquivo": caminho.as_posix(),
                        "classe": node.name,
                        "linha": linha_inicio,
                        "motivos": motivos,
                    }
                )

    return ocorrencias


def detectar_god_classes(pasta_raiz: Path) -> list[dict]:
    todas = []
    for arquivo in sorted(pasta_raiz.rglob("*.py")):
        if any(parte in {"tests", "scripts", ".venv", "venv"} for parte in arquivo.parts):
            continue
        todas.extend(analisar_arquivo(arquivo))
    return todas


def criar_issue_github(repo: str, token: str, ocorrencia: dict) -> None:
    titulo = f"[Code Smell] God Class detectada: {ocorrencia['classe']} ({ocorrencia['arquivo']})"
    url_base = f"https://api.github.com/repos/{repo}/issues"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    }

    req_lista = urllib.request.Request(f"{url_base}?state=open&per_page=100", headers=headers)
    with urllib.request.urlopen(req_lista) as resp:
        abertas = json.loads(resp.read().decode("utf-8"))

    if any(issue.get("title") == titulo for issue in abertas):
        print(f"Issue já existente para {ocorrencia['classe']}, ignorando duplicata.")
        return

    motivos_md = "\n".join(f"- {m}" for m in ocorrencia["motivos"])
    corpo = (
        f"### Ocorrência de Code Smell: **God Class**\n\n"
        f"- **Arquivo:** `{ocorrencia['arquivo']}` (linha {ocorrencia['linha']})\n"
        f"- **Classe:** `{ocorrencia['classe']}`\n\n"
        f"#### Critérios excedidos:\n{motivos_md}\n\n"
        f"Refatore a classe dividindo suas responsabilidades e feche esta issue no commit (ex.: `Closes #<numero>`)."
    )

    payload = json.dumps({"title": titulo, "body": corpo}).encode("utf-8")
    req_criar = urllib.request.Request(url_base, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req_criar) as resp:
        criada = json.loads(resp.read().decode("utf-8"))
        print(f"Issue #{criada['number']} criada: {titulo}")


def main() -> None:
    ocorrencias = detectar_god_classes(Path("."))
    if not ocorrencias:
        print("Nenhuma God Class detectada.")
        return

    repo = os.getenv("GITHUB_REPOSITORY")
    token = os.getenv("GITHUB_TOKEN")

    for oc in ocorrencias:
        print(f"Smell encontrado: {oc['classe']} em {oc['arquivo']} -> {', '.join(oc['motivos'])}")
        if repo and token:
            try:
                criar_issue_github(repo, token, oc)
            except urllib.error.HTTPError as e:
                print(f"Erro ao criar issue no GitHub: {e.code} - {e.read().decode('utf-8')}")


if __name__ == "__main__":
    main()