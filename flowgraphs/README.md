# Flowgraphs

Um único flowgraph, o do projeto:

| Ficheiro | O que é |
|---|---|
| `projeto.grc` | recebe uma captura IQ de `captures/` e corre a cadeia do módulo até ao MAC |
| `projeto.py` | o Python gerado pelo GRC a partir do `.grc` (não editar à mão) |

Abre o `projeto.grc` no GNU Radio Companion 3.10 e corre com F6. O `File Source`
lê `captures/Sample1_20MHz_Channel36.bin` por omissão (caminho relativo à raiz do
projeto; a captura não vai para o git); para usares outra captura — por exemplo
uma tua do ADALM-PLUTO — muda só o campo `File` desse bloco. As saídas são
`results/c_gr.bin` (o `c[n]` em float) e um `Socket PDU` TCP na porta 12345.

Os blocos, os parâmetros que se mexem e o que verificar estão em
[`docs/wiki/Flowgraphs.md`](../docs/wiki/Flowgraphs.md).

## Verificar sem GNU Radio

```bash
python3 scripts/check_grc.py        # o .grc do projeto
python3 scripts/check_grc.py -v     # mostra também os avisos
```

Verifica o YAML, nomes e identificadores dos blocos, ligações a blocos que
existem, portas numeradas de 0 a N-1 sem buracos nem entradas ligadas duas
vezes, blocos pendurados e variáveis usadas mas não definidas. Só precisa de
`pyyaml`. Não substitui o GNU Radio — não conhece as portas nem os parâmetros de
cada tipo de bloco.
