#!/usr/bin/env python3
"""Verifica os .grc do projeto sem precisar de GNU Radio instalado.

O GNU Radio Companion só valida um flowgraph quando o abre e gera o Python.
Este script faz as verificações estruturais que o GRC faria ao abrir/gerar,
lendo apenas o YAML do `.grc`:

  1. o ficheiro é YAML válido e tem `options`, `blocks`, `connections`;
  2. `metadata.grc_version` existe (formato GR 3.10) e `options` tem
     `id`, `generate_options` e `output_language`;
  3. cada bloco tem `name`, `id` e `parameters`, e os nomes são únicos e
     identificadores Python válidos (o GRC usa o nome como variável);
  4. cada ligação tem 4 campos e aponta para blocos que existem;
  5. as portas numéricas usadas vão de 0 a N-1, sem saltos, e não excedem
     o número de portas declarado no bloco (`ninputs`, `num_inputs`,
     `num_ports`, `num_outputs`, `nconnections`);
  6. uma mesma entrada não está ligada duas vezes;
  7. todos os blocos com portas estão ligados a alguma coisa;
  8. todos os identificadores usados nas expressões (`window_size`,
     `max_symbols`, ...) existem como bloco `variable`/`variable_qtgui_*`.

Não substitui uma execução no GNU Radio — não conhece as portas nem os
parâmetros de cada tipo de bloco. Apanha, no entanto, os erros que impedem o
GRC de gerar o flowgraph, incluindo variáveis que faltam definir.

Uso:
    python3 scripts/check_grc.py                     # todos os flowgraphs/*.grc
    python3 scripts/check_grc.py flowgraphs/w07*.grc
    python3 scripts/check_grc.py -v                  # mostra também os avisos

Sai com código 0 se não houver erros e 1 se houver.
"""

from __future__ import annotations

import argparse
import glob
import io
import keyword
import os
import sys
import tokenize

try:
    import yaml
except ImportError:  # pragma: no cover - depende do ambiente
    sys.exit("Falta o PyYAML: pip install pyyaml")

# Chaves cujo conteúdo é texto/estilo e não expressões Python. Não são
# analisadas à procura de variáveis (trariam falsos positivos).
TEXT_KEYS = {
    "affinity", "alias", "axislabels", "block_tags", "bus_sink", "bus_source",
    "bus_structure", "cmake_opt", "color1", "color2", "color3", "color4",
    "color5", "color6", "color7", "color8", "color9", "color10", "comment",
    "coordinate", "copyright", "debug", "description", "file", "generate_options",
    "gen_cmake", "gen_linking", "gui_hint", "hier_block_src_path", "in_type",
    "label", "label0", "label1", "label2", "label3", "label4", "label5",
    "label6", "label7", "label8", "label9", "label10", "labels", "marker1",
    "marker2", "marker3", "marker4", "marker5", "marker6", "marker7", "marker8",
    "marker9", "marker10", "name", "note", "orient", "out_type", "output_language",
    "placement", "qt_qss_theme", "realtime_scheduling", "rotation", "run_command",
    "run_options", "sizing_mode", "state", "style1", "style2", "style3", "style4",
    "style5", "style6", "style7", "style8", "style9", "style10", "thread_safe_setters",
    "title", "tr_mode", "tr_slope", "tr_tag", "type", "widget", "width1", "width2",
    "width3", "width4", "width5", "width6", "width7", "width8", "width9", "width10",
    "ylabel", "yunit", "alpha1", "alpha2", "alpha3", "alpha4", "alpha5", "alpha6",
    "alpha7", "alpha8", "alpha9", "alpha10",
}

# Módulos/constantes que podem aparecer nas expressões sem serem variáveis.
ALLOWED_NAMES = {
    "__builtins__", "abs", "all", "any", "bin", "bool", "bytes", "chr", "complex",
    "dict", "divmod", "enumerate", "filter", "float", "format", "hex", "int",
    "isinstance", "len", "list", "map", "max", "min", "oct", "ord", "pow", "print",
    "range", "repr", "reversed", "round", "set", "sorted", "str", "sum", "tuple",
    "type", "zip", "True", "False", "None", "and", "or", "not", "if", "else",
    "for", "in", "lambda", "self", "firdes", "fft", "filter", "digital", "analog",
    "blocks", "channels", "gr", "ieee802_11", "qtgui", "pmt", "math", "numpy",
    "np", "os", "sys", "wifi", "filter_python", "foo", "parse", "eval", "open",
    # nomes que o código gerado pelo GRC injecta: `window` vem de
    # gnuradio.fft e é usado nas janelas do FFT; `auto`/`manual`/`input` são
    # literais das opções do bloco Throttle.
    "window", "auto", "manual", "input", "output",
    # atributos de módulo e builtins que o código gerado pode usar em expressões
    "__import__", "__file__", "__name__", "__doc__",
}

# Parâmetros que declaram o número de portas de um bloco (nome -> eixo).
PORT_COUNT_PARAMS = {
    "ninputs": "in",
    "num_inputs": "in",
    "noutputs": "out",
    "num_outputs": "out",
    "num_ports": "in",  # blocks_delay: entradas numeradas
    "nconnections": "in",
}

# Blocos sem portas de stream: variáveis, notas e parâmetros.
NO_PORT_PREFIXES = ("variable", "note", "options", "parameter", "epy_", "import")


class Report:
    def __init__(self, path: str) -> None:
        self.path = path
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)

    @property
    def ok(self) -> bool:
        return not self.errors


def identifiers(text: str) -> set[str]:
    """Nomes livres numa expressão Python (ignora atributos, strings e `for`)."""
    names: set[str] = set()
    try:
        tokens = [
            t
            for t in tokenize.generate_tokens(io.StringIO(text).readline)
            if t.type not in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE,
                              tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER)
        ]
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return names
    for i, tok in enumerate(tokens):
        if tok.type != tokenize.NAME:
            continue
        prev = tokens[i - 1] if i else None
        nxt = tokens[i + 1] if i + 1 < len(tokens) else None
        if prev is not None and prev.string == ".":
            continue  # atributo: pmt.intern, ieee802_11.LS
        if nxt is not None and nxt.string == "in":
            continue  # variável de compreensão: for i in range(...)
        if nxt is not None and nxt.string == "=":
            continue  # argumento nomeado
        names.add(tok.string)
    return names


def check_file(path: str, report: Report) -> tuple[int, int]:
    try:
        with open(path, encoding="utf-8") as fh:
            doc = yaml.safe_load(fh)
    except yaml.YAMLError as exc:
        report.error(f"YAML inválido: {exc}")
        return 0, 0
    except OSError as exc:
        report.error(f"não consegui abrir: {exc}")
        return 0, 0

    if not isinstance(doc, dict):
        report.error("o topo do ficheiro não é um mapa YAML")
        return 0, 0

    for key in ("options", "blocks", "connections"):
        if key not in doc:
            report.error(f"falta a chave de topo `{key}`")
    if report.errors:
        return 0, 0

    # --- metadados e options ------------------------------------------------
    version = (doc.get("metadata") or {}).get("grc_version")
    if not version:
        report.error("falta `metadata.grc_version` (GRC não sabe em que versão abrir)")
    else:
        numeric = str(version).lstrip("v")
        if not numeric.startswith("3."):
            report.warn(f"grc_version {version} não é do GNU Radio 3.x")

    opts = (doc.get("options") or {}).get("parameters") or {}
    for key in ("id", "generate_options", "output_language"):
        if not opts.get(key):
            report.error(f"`options` sem `{key}`")
    if opts.get("id") and not str(opts["id"]).isidentifier():
        report.error(f"options.id `{opts['id']}` não é identificador Python")

    # --- blocos -------------------------------------------------------------
    blocks: dict[str, dict] = {}
    for n, block in enumerate(doc["blocks"], start=1):
        if not isinstance(block, dict):
            report.error(f"bloco #{n} não é um mapa")
            continue
        name, bid = block.get("name"), block.get("id")
        if not name or not bid:
            report.error(f"bloco #{n} sem `name` ou `id` ({bid!r})")
            continue
        if name in blocks:
            report.error(f"nome de bloco duplicado: `{name}`")
        if not str(name).isidentifier() or keyword.iskeyword(str(name)):
            report.error(f"nome `{name}` não serve de variável Python")
        if not isinstance(block.get("parameters"), dict):
            report.error(f"bloco `{name}` sem mapa `parameters`")
            block["parameters"] = {}
        blocks[name] = block

    # --- ligações -----------------------------------------------------------
    in_ports: dict[str, list[str]] = {n: [] for n in blocks}
    out_ports: dict[str, list[str]] = {n: [] for n in blocks}
    n_conn = 0
    seen_inputs: dict[tuple[str, str], int] = {}
    for i, conn in enumerate(doc["connections"], start=1):
        if not isinstance(conn, list) or len(conn) != 4:
            report.error(f"ligação #{i} não tem 4 campos: {conn!r}")
            continue
        src, sport, dst, dport = (str(x) for x in conn)
        n_conn += 1
        for side, blk, port in (("origem", src, sport), ("destino", dst, dport)):
            if blk not in blocks:
                report.error(f"ligação #{i}: bloco de {side} `{blk}` não existe")
        if src not in blocks or dst not in blocks:
            continue
        if not sport or not dport:
            report.error(f"ligação #{i}: porta vazia ({src}:{sport!r} → {dst}:{dport!r})")
            continue
        out_ports[src].append(sport)
        in_ports[dst].append(dport)
        if src == dst:
            report.error(f"ligação #{i}: `{src}` ligado a si próprio")
        key = (dst, dport)
        if key in seen_inputs:
            report.error(
                f"ligação #{i}: a entrada `{dport}` de `{dst}` já estava ligada "
                f"(ligaç��o #{seen_inputs[key]})"
            )
        seen_inputs[key] = i

    # --- coerência das portas ----------------------------------------------
    for name, ports in in_ports.items():
        check_ports(report, name, "entrada", ports, blocks[name], "in")
    for name, ports in out_ports.items():
        check_ports(report, name, "saída", ports, blocks[name], "out")

    # --- blocos pendurados --------------------------------------------------
    for name, block in blocks.items():
        if name in in_ports and (in_ports[name] or out_ports[name]):
            continue
        bid = str(block.get("id", ""))
        if bid.startswith(NO_PORT_PREFIXES):
            continue
        report.warn(f"bloco `{name}` ({bid}) não tem nenhuma ligação")

    # --- variáveis ----------------------------------------------------------
    defined = {
        name for name, block in blocks.items()
        if str(block.get("id", "")).startswith("variable")
    }
    for name, block in blocks.items():
        for key, value in (block.get("parameters") or {}).items():
            if key in TEXT_KEYS or not isinstance(value, str):
                continue
            for ident in sorted(identifiers(value)):
                if ident in ALLOWED_NAMES or keyword.iskeyword(ident):
                    continue
                if ident == name:
                    continue
                if ident in defined:
                    continue
                report.error(
                    f"`{name}` usa `{ident}` em `{key}`, que não está definido "
                    f"como variável"
                )

    return len(blocks), n_conn


def check_ports(report: Report, name: str, kind: str, ports: list[str],
                block: dict, axis: str) -> None:
    numeric = sorted({p for p in ports if p.isdigit()}, key=int)
    if numeric:
        expected = [str(i) for i in range(len(numeric))]
        if numeric != expected:
            report.error(
                f"`{name}`: portas de {kind} usadas {numeric}, deviam ser {expected} "
                f"(buraco na numeração)"
            )
    params = block.get("parameters") or {}
    for param, paxis in PORT_COUNT_PARAMS.items():
        if paxis != axis or param not in params:
            continue
        try:
            count = int(str(params[param]))
        except ValueError:
            continue
        used = {int(p) for p in ports if p.isdigit()}
        if used and max(used) >= count:
            report.error(
                f"`{name}`: usa a porta {max(used)} mas `{param}` = {count} "
                f"(portas 0..{count - 1})"
            )


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", help="ficheiros .grc (por omissão flowgraphs/*.grc)")
    ap.add_argument("-v", "--verbose", action="store_true", help="mostra os avisos")
    args = ap.parse_args(argv)

    files = args.files or sorted(glob.glob(os.path.join("flowgraphs", "*.grc")))
    if not files:
        print("nenhum .grc encontrado — corre a partir da raiz do projeto")
        return 1

    total_errors = 0
    for path in files:
        report = Report(path)
        n_blocks, n_conn = check_file(path, report)
        total_errors += len(report.errors)
        if report.errors:
            print(f"ERRO {path}")
            for msg in report.errors:
                print(f"     - {msg}")
        else:
            print(f"ok   {path}  ({n_blocks} blocos, {n_conn} ligações)")
        if report.warnings and (args.verbose or report.errors):
            for msg in report.warnings:
                print(f"     aviso: {msg}")

    if total_errors:
        print(f"\n{total_errors} erro(s) em {len(files)} ficheiro(s)")
        return 1
    print(f"\n{len(files)} ficheiro(s) sem erros")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
