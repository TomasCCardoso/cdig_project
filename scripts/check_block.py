#!/usr/bin/env python3
"""Verifica um bloco de GRC (`.block.yml`) sem instalar o GNU Radio.

O GRC valida um bloco quando arranca e lê `share/gnuradio/grc/blocks`. Este
script faz as verificações que dão erro nesse arranque, lendo só o YAML e o
Python do módulo:

  1. YAML válido, com `id`, `label`, `category`, `parameters`, `templates` e
     `file_format: 1`;
  2. `id` = nome do ficheiro e identificador Python válido (o GRC usa-o como
     chave e como classe);
  3. `parameters` com `id`/`label`/`dtype` e ids únicos; as `options` de um
     `dtype: bool` são `True`/`False`;
  4. `templates.imports` e `templates.make` presentes, e o `make` só usa
     parâmetros declarados (`${nome}`);
  5. `make` chama `pacote.classe(...)` com a classe que o módulo define: o
     `imports` importa `pacote`, o ficheiro `python/<id>.py` existe e tem uma
     `class <id>`;
  6. portos de mensagem/stream com `domain` e `id` válidos.

Não substitui o GRC: não conhece o `dtype` de cada parâmetro nem prova que o
bloco corre dentro do GNU Radio. Apanha, no entanto, os erros que impedem o
bloco de aparecer na biblioteca ou de instanciar.

Uso:
    python3 scripts/check_block.py                 # gr-*/grc/*.block.yml
    python3 scripts/check_block.py -v              # mostra também o resumo
    python3 scripts/check_block.py caminho.block.yml

Sai com código 0 se não houver erros e 1 se houver.
"""

from __future__ import annotations

import argparse
import ast
import glob
import keyword
import os
import re
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - depende do ambiente
    sys.exit("Falta o PyYAML: pip install pyyaml")

REQUIRED = ("id", "label", "category", "parameters", "templates", "file_format")
PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
MAKE_CALL = re.compile(r"([A-Za-z_][\w.]*)\.([A-Za-z_]\w*)\s*\(")


def check_file(path: str) -> list[str]:
    errors: list[str] = []
    name = os.path.basename(path)
    # `wifi_pcap_sink.block.yml` -> `wifi_pcap_sink` (o `splitext` só tirava o `.yml`)
    stem = name[:-len(".block.yml")] if name.endswith(".block.yml") else os.path.splitext(name)[0]

    try:
        with open(path, encoding="utf-8") as fh:
            doc = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        return [f"YAML inválido: {exc}"]
    except OSError as exc:
        return [f"não consegui abrir: {exc}"]

    if not isinstance(doc, dict):
        return ["o topo do ficheiro não é um mapa YAML"]

    for key in REQUIRED:
        if key not in doc:
            errors.append(f"falta a chave `{key}`")
    if errors:
        return errors

    bid = str(doc["id"])
    if bid != stem:
        errors.append(f"`id` {bid!r} não bate com o nome do ficheiro {stem!r}")
    if not bid.isidentifier() or keyword.iskeyword(bid):
        errors.append(f"`id` {bid!r} não serve de nome de classe Python")
    if doc.get("file_format") != 1:
        errors.append(f"`file_format` devia ser 1, é {doc.get('file_format')!r}")
    for key in ("label", "category"):
        if not str(doc.get(key, "")).strip():
            errors.append(f"`{key}` vazio")

    # --- parâmetros ---------------------------------------------------------
    params = doc.get("parameters")
    if not isinstance(params, list) or not params:
        errors.append("`parameters` tem de ser uma lista com pelo menos um parâmetro")
        params = []
    names = set()
    for i, par in enumerate(params, start=1):
        if not isinstance(par, dict):
            errors.append(f"parâmetro #{i} não é um mapa")
            continue
        for key in ("id", "label", "dtype"):
            if not par.get(key):
                errors.append(f"parâmetro #{i} sem `{key}`")
        pid = str(par.get("id", ""))
        if pid in names:
            errors.append(f"parâmetro repetido: `{pid}`")
        names.add(pid)
        if not pid.isidentifier():
            errors.append(f"`id` de parâmetro {pid!r} não é identificador")
        if par.get("dtype") == "bool":
            opts = [str(o) for o in par.get("options", [])]
            if opts != ["True", "False"]:
                errors.append(f"`{pid}`: num bool as options deviam ser "
                              "['True', 'False']")

    # --- templates ----------------------------------------------------------
    tpl = doc.get("templates")
    if not isinstance(tpl, dict):
        errors.append("`templates` tem de ser um mapa")
        tpl = {}
    imports, make = tpl.get("imports"), tpl.get("make")
    if not imports:
        errors.append("`templates.imports` vazio (o GRC não importa o módulo)")
    if not make:
        errors.append("`templates.make` vazio (não há como instanciar o bloco)")
    for used in sorted(set(PLACEHOLDER.findall(str(make)))):
        if used not in names:
            errors.append(f"`make` usa ${{{used}}} que não é um parâmetro declarado")

    # --- implementação ------------------------------------------------------
    m = MAKE_CALL.search(str(make))
    if m:
        pkg, cls = m.group(1), m.group(2)
        if cls != bid:
            errors.append(f"`make` instancia `{cls}` mas o `id` é `{bid}`")
        # `imports: from gnuradio import wifi_extra` + `make: wifi_extra.x(...)`:
        # o nome que tem de casar é o que fica ligado no namespace (`wifi_extra`)
        frm = re.search(r"from\s+(\S+)\s+import\s+([\w.]+)", str(imports))
        plain = re.search(r"^\s*import\s+([\w.]+)", str(imports), re.M)
        target = frm.group(2) if frm else (plain.group(1) if plain else None)
        if target and target.split(".")[0] != pkg.split(".")[0]:
            errors.append(f"`imports` liga `{target}` mas o `make` usa `{pkg}`")
        module = os.path.join(os.path.dirname(os.path.dirname(path)),
                              "python", f"{bid}.py")
        if not os.path.exists(module):
            errors.append(f"não existe {os.path.relpath(module)}")
        else:
            try:
                tree = ast.parse(open(module, encoding="utf-8").read())
                classes = {n.name for n in ast.walk(tree)
                           if isinstance(n, ast.ClassDef)}
                if bid not in classes:
                    errors.append(f"{os.path.relpath(module)} não define "
                                  f"`class {bid}`")
            except SyntaxError as exc:
                errors.append(f"{os.path.relpath(module)}: {exc}")
        init = os.path.join(os.path.dirname(os.path.dirname(path)), "python", "__init__.py")
        if os.path.exists(init):
            with open(init, encoding="utf-8") as fh:
                if bid not in fh.read():
                    errors.append(f"{os.path.relpath(init)} não exporta `{bid}` "
                                  f"(o GRC chama `pacote.{bid}`)")

    # --- portos -------------------------------------------------------------
    for key in ("inputs", "outputs"):
        ports = doc.get(key) or []
        if not isinstance(ports, list):
            errors.append(f"`{key}` tem de ser uma lista")
            continue
        for j, port in enumerate(ports, start=1):
            if not isinstance(port, dict):
                errors.append(f"{key} #{j} não é um mapa")
                continue
            if port.get("domain") not in ("message", "stream"):
                errors.append(f"{key} #{j}: `domain` devia ser message ou stream")
            if not str(port.get("id", "")):
                errors.append(f"{key} #{j}: falta `id`")

    return errors


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", help="ficheiros .block.yml")
    ap.add_argument("-v", "--verbose", action="store_true", help="mostra o resumo")
    args = ap.parse_args(argv)

    files = args.files or sorted(glob.glob(os.path.join("gr-*", "grc", "*.block.yml")))
    if not files:
        print("nenhum .block.yml encontrado — corre a partir da raiz do projeto")
        return 1

    total = 0
    for path in files:
        errors = check_file(path)
        total += len(errors)
        if errors:
            print(f"ERRO {path}")
            for msg in errors:
                print(f"     - {msg}")
        elif args.verbose:
            print(f"ok   {path}")

    if total:
        print(f"\n{total} erro(s) em {len(files)} ficheiro(s)")
        return 1
    print(f"{len(files)} bloco(s) sem erros")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
