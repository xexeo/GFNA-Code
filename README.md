# GFNA — arquivos de trabalho

Material de trabalho do artigo **Geradores físicos de números aleatórios em jogos de mesa: História, geometria, probabilidade, operações e descrição formal**.

## Texto LaTeX

- [notacao-gfna.tex](notacao-gfna.tex): seção de notação e operações com estado.
- [algebra-gfna.tex](algebra-gfna.tex): revisão da literatura sobre linguagens e análise probabilística.
- [algebra-gfna.bib](algebra-gfna.bib): referências complementares em BibLaTeX.
- [propostas-gfna.tex](propostas-gfna.tex): proposta de formalização, API e validação, com diagramas ModelTeX.

As três seções devem ser incorporadas nessa ordem ao artigo; as referências do artigo original continuam necessárias. A notação mantém a figura externa `explosao-duplas` do projeto Overleaf. Os diagramas da proposta empregam [ModelTeX-basic, ModelTeX-c4 e ModelTeX-automata](https://xexeo.github.io/ModelTeX/pt/). Instalar esses pacotes (e seu núcleo ModelTeX-base) e declará-los no preâmbulo. Os diagramas foram compilados e inspecionados em pdfLaTeX em uma prévia independente, não no artigo completo.

## Protótipo Python

[gfna-python/](gfna-python/) contém o código-fonte, documentação, exemplos e testes da versão 0.2.0 (Python 3.12+, PEP 8 e tipagem moderna). Para instalar localmente, a partir da raiz deste repositório:

```sh
python -m pip install ./gfna-python
cd gfna-python
python -m unittest discover -s tests -v
python -m examples.mecanismos
```

Alternativamente, instalar [gfna-0.2.0-py3-none-any.whl](dist/gfna-0.2.0-py3-none-any.whl) diretamente. A wheel 0.1.0 é preservada como versão histórica. A biblioteca implementa expressões, distribuições discretas exatas, simulação, operações de dados e sessões de baralho, urna e conjunto de dados. Consulte os limites no manual do pacote; não é um motor de jogos completo. A execução de testes local está registrada em `gfna-python/test-results.txt`.

## Figuras

A composição de três jogos inclui a fotografia de gamão de Bdevel (versão Ptkfgs), Wikimedia Commons, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/), recortada proporcionalmente: [fonte](https://commons.wikimedia.org/wiki/File:Backgammon_board.jpg). As demais fotografias foram mantidas do PDF fornecido pelo autor e seus créditos devem acompanhar a figura no artigo.
