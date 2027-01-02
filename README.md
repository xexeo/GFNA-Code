# GFNA-Code 0.3.0 — protótipo de geradores físicos de números aleatórios

Biblioteca Python experimental que implementa parte das propostas de formalização e de API do artigo sobre GFNA. Sem dependências de execução externas. Requer Python 3.12 ou superior (sintaxe nativa PEP 695). Não é uma biblioteca publicada no PyPI.

O manuscrito, suas referências e suas figuras são mantidos separadamente no repositório [GFNA](https://github.com/xexeo/GFNA). Este repositório contém exclusivamente a implementação Python, sua documentação, exemplos, testes e pacotes instaláveis.

## Projeto inverso de mecanismos aleatórios

O [experimento de síntese e calibração](results/inverse_design/README.md) inclui os programas, as instruções de reprodução e sete tabelas de resultados para o artigo GFNA-paper1.

## Instalação e testes

A partir da raiz deste repositório:

```sh
python -m pip install -e ".[dev]"
python -m ruff check gfna tests examples
python -m ruff format --check gfna tests examples
python -m pycodestyle --max-doc-length=72 gfna tests examples
python -m mypy
python -m unittest discover -s tests -v
python -m examples.mecanismos
```

Sem instalar, execute os testes na raiz deste diretório; para o exemplo, use `python -m examples.mecanismos`.

## Expressões e distribuições

```python
from fractions import Fraction
from gfna import Die, Spinner, Urn, parse, vector

d6 = Die(6)
expr = d6.repeat(2).sum() + 3
print(expr.sample(seed=42))
print(expr.distribution().pmf)
print(expr.distribution().mean())
print(expr.simulate(10000, seed=42).mean())

advantage = Die(20).repeat(2).max()
assert advantage.distribution()[20] == Fraction(39, 400)
assert parse("2D6+3").distribution() == expr.distribution()

custom = Die(faces=[1, 1, 2, 2, 2, 6])
weighted = Spinner([1, 2, 3], weights=[1, 2, 3])
mixed = d6 + weighted
```

Cada ocorrência avaliada de um gerador representa um novo sorteio independente. Para reutilizar uma realização, aplique uma função a seu valor: `d6.repeat(2).map(lambda v: (sum(v), v[0] == v[1]))`. O método `bind` permite selecionar o próximo experimento a partir de uma realização observada. Funções fornecidas pelo usuário devem ser puras e determinísticas; resultados da análise exata devem ser hashable. As probabilidades exatas são objetos `fractions.Fraction`.

A operação `d6.explode(lambda x: x == 6, limit=3)` permite até três lançamentos adicionais e acumula todos os valores. A expressão `d6.repeat(2).accumulate_while(lambda v: v[0] == v[1], limit=3)` repete o par inteiro quando ambos os valores coincidem. `repeat_until` exige um máximo de tentativas e devolve um objeto `Attempt` com leitura, sucesso e número de tentativas, preservando a massa de falhas.

### Repetir, com o efeito declarado

`roll_again` lança de novo enquanto a última leitura satisfaz a condição, até `limit` lançamentos adicionais. O argumento `effect` é obrigatório e diz o que fica valendo.

```python
low = lambda x: x <= 3
d6.roll_again(low, limit=1, effect="replace")       # só a última, média 17/4
d6.roll_again(low, limit=1, effect="add")           # a soma, média 21/4
d6.roll_again(low, limit=1, effect="keep_highest")  # a maior, média 157/36
d6.roll_again(low, limit=1, effect="keep_lowest")   # a menor, média 61/18
```

Em um grupo, como `d6.repeat(2)`, a condição recebe o vetor inteiro e todos são relançados. Com `replace`, o resultado continua a ser o vetor. Nos outros efeitos, cada tentativa vale a soma das leituras, ou o que a função opcional `score` calcular. `reroll_if`, `explode` e `accumulate_while` são atalhos para `roll_again`. `repeat_until` continua separado, porque devolve também o sucesso e o número de tentativas.

### A peça, o lançamento e a leitura

`Die(faces=[...])` cria de uma vez a peça, as marcas e a regra de leitura. Quando o mesmo lançamento é lido de mais de uma maneira, use os três elementos em separado.

```python
from gfna import Piece, ReadingRule

tetra = Piece(faces=4, conditions="copo, feltro")
number = ReadingRule([1, 2, 3, 4])
marks = ReadingRule([1, 1, 0, 0])

rest = tetra.throw(seed=42)      # lança uma vez
a = rest.read(number)            # lê, sem lançar de novo
b = rest.read(marks)
assert a.origin == b.origin      # mesmo lançamento, mesma peça
assert not a.same_reading(b)     # mas outra regra

law = tetra.joint(number, marks).distribution()  # lei conjunta exata
die = tetra.with_rule(number)                    # a forma curta
```

`same_reading` diz se a diferença entre duas leituras é zero por definição, o que exige a mesma origem e a mesma regra. Dois lançamentos com a mesma semente têm origens diferentes.

`conditions` é um texto livre com as condições de lançamento, aceito também por `Die`, `Spinner` e `Binary`. Não entra em conta alguma, mas acompanha os pesos medidos e distingue duas fontes na comparação.

## Sessões com estado

```python
from gfna import DicePool, Deck, Urn

pool = DicePool(5, sides=6, seed=42)
pool.roll()
pool.freeze(pool.select(lambda d: d.value == 6))
pool.reroll_active()
print(pool.readings, pool.sum())

deck = Deck([1, 2, 3], seed=42)
deck.shuffle()
item = deck.draw()
deck.reserve(item, until="fase 2", keep="item")
deck.release(item)
deck.return_item(item, position="top")   # devolve sem embaralhar

urn = Urn([1, 2])
assert urn.experiment(2).sum().distribution().pmf == {3: 1}
```

O baralho e a urna mantêm identidades de itens mesmo quando valores se repetem. Um baralho é inicialmente ordenado: `shuffle()` inicia uma ordem aleatória. A urna sorteia uniformemente entre itens disponíveis. `draw(n, replace=True)` realiza novos sorteios com reposição; os resultados são observações (os itens não são transferidos ao estado retirado). `experiment(n)` descreve uma distribuição da população atual, sem alterar a sessão; para um baralho de ordem conhecida, use `randomize=False`.

A seleção em `DicePool` retorna IDs locais ao conjunto. Estados de participação são ativo, congelado, reservado e excluído. Dados congelados continuam na soma.

- `pool.drop(ids)` exclui os números da soma e não mexe em estoque algum. `deck.discard(item)` manda a carta para o descarte.
- `reserve(..., keep="item")` guarda o objeto até `release`. `reserve(..., keep="value")` devolve uma anotação (`Note`) com os números, e os objetos ficam livres. Em `DicePool`, o dado perde a leitura anotada e precisa ser lançado ou excluído antes da próxima soma, para que o número não conte duas vezes. `release(note)` devolve os números uma única vez.
- `return_item` e `return_items` recebem `position="top"`, `position="bottom"` ou um lugar contado a partir de 1, no topo. Várias cartas entram em bloco, a primeira mais perto do topo. A urna não tem ordem e recusa o argumento.
- Cada leitura de `DicePool` tem `origin`, e `deck.origin(item)` informa a retirada de que a carta saiu. Dados lançados juntos têm o mesmo `throw` e peças diferentes.

 A condição de liberação de uma reserva e a decisão de continuar ou parar pertencem às regras do jogo; a sessão não interpreta automaticamente turnos, políticas humanas ou pontuação.

## Notação textual implementada

- Geradores: `D6`, `2D6`, `1D[1,1,2,2,2,6]`, `1R[1:1,2:2,3:3]`, `4B`.
- Operadores aritméticos: soma, diferença, produto e parênteses.
- Coleções: `V(4D6)`, `SUM`, `MAX`, `MIN`, `PRODUCT`, `SORT`, `KH`, `KL`, `KTH`, `COUNT(x>=5,V(6D6))`.
- Operações numéricas: `DIFF`, `ABS`, `CLAMP`, `CONCAT10`.
- Repetição: `REPEAT(2D6,x<=3,1,KH)`, com `REPLACE`, `ADD`, `KH` ou `KL`. A condição é uma comparação com `x` ou `TRUE` e se aplica a cada dado, antes da soma. `V(REPEAT(4D6,x==1,1,REPLACE))` conserva as leituras.

Não usa `eval`. A DSL é um subconjunto: declarações de estado, atribuições, `MAP` com funções arbitrárias e comandos de sessão são feitos pela API Python, não pelo parser atual.

## Limites deste protótipo

- A análise exata funciona para expressões e fotografias de populações de suporte finito. A análise automática de sessões arbitrárias com estado não foi implementada.
- A repetição e a explosão são limitadas explicitamente; não há representação simbólica de distribuições de suporte infinito.
- O cálculo de somas de repetições independentes usa convolução; outras operações podem enumerar produtos de resultados. Não é uma implementação do algoritmo de Icepool. A opção `max_work` limita a carga do avaliador exato; se excedida, lança `ExactLimitError`, sem normalizar um resultado parcial.
- A biblioteca não é um motor completo de jogos: as regras de progressão de fase, informações privadas, invalidação da tentativa (BUST) e políticas de parada são responsabilidade da aplicação.
- Amostragem realiza sorteios computacionais reproduzíveis, não medição de componentes físicos.

## Mudanças em relação à versão 0.2.0

As chamadas antigas continuam a funcionar como antes, com um `DeprecationWarning` quando deixam de dizer algo que a notação agora exige.

| Antes | Agora |
|---|---|
| `pool.discard(ids)` | `pool.drop(ids)` |
| `reserve(x, until)` | `reserve(x, until, keep="item")` |
| `deck.return_item(item)` | `deck.return_item(item, position="bottom")` |

Uma mudança não tem aviso: o estado de um dado excluído passou de `"discarded"` a `"dropped"`. Quem compara `Reading.status` com o nome antigo precisa atualizá-lo. Em cartas e bolas, `"discarded"` continua igual. As classes internas `Reroll` e `Accumulate`, de `gfna.core`, deram lugar a `RollAgain`.

## Validação

`tests/test_forms.py` confere a repetição por enumeração de todas as sequências de lançamentos, a lei conjunta de duas leituras do mesmo lançamento, as origens, as reservas, as posições de devolução e as chamadas antigas.

`tests/test_gfna.py` contém casos de referência matemáticos e operacionais: 2D6, dados de Sicherman, vantagem, seleção dos maiores, distribuições ponderadas, relançamento/explosão, dependência, urnas com/sem reposição, congelamento, identidade de componentes, restrições de ações, parser e reprodutibilidade. O arquivo `test-results.txt` registra a execução local.

## Tipagem e manutenção

Desde a versão 0.2.0, o projeto adota PEP 8 e PEP 257 para código, comentários e
docstrings; PEP 3107 e PEP 484 para parâmetros e retornos;
PEP 526 para variáveis e atributos; PEP 544 para protocolos estruturais;
PEP 585 e PEP 604 para coleções e uniões nativas; PEP 695 para
parâmetros de tipos e aliases genéricos. O marcador `py.typed` (PEP 561)
inclui o contrato público no pacote distribuído.

A sintaxe da PEP 695 exige Python 3.12: não é possível importar esta versão
em Python 3.9, 3.10 ou 3.11. A [versão 0.1.0](https://github.com/xexeo/GFNA-Code/tree/608e2ee65a87492e9b00c99810422af3fa4ee7f0/gfna-python) permanece disponível no histórico,
com suporte declarado a partir de 3.10.

```python
from fractions import Fraction
from gfna import Die, Distribution, Expr

rolls: Expr[tuple[int, ...]] = Die(6).repeat(2)
score: Expr[int] = rolls.sum()
law: Distribution[int] = score.distribution()
probability: Fraction = law[7]
```

Os retornos de `sample`, `distribution`, `map`, `bind` e `repeat`
propagam o tipo do resultado. `Deck.draw()` retorna `Item`, enquanto
`Deck.draw(n)` retorna `tuple[Item, ...]`. Como o conteúdo de uma string
não é determinado estaticamente, `parse` apresenta um tipo genérico
`Expr[Hashable]`; prefira a API de composição quando a forma do resultado
precisar ser conhecida pelo verificador de tipos.

O documento [DESIGN.md](DESIGN.md) explica a arquitetura, os invariantes,
as decisões de tipagem e os critérios de validação. Os cinco testes
adicionais em `tests/test_typing.py` verificam contratos públicos, além
dos testes de regressão matemática e operacional.

## Pacote instalável

A versão 0.3.0 ainda não tem pacote em `dist/`. O mais recente é o da versão 0.2.0, em [`dist/gfna-0.2.0-py3-none-any.whl`](dist/gfna-0.2.0-py3-none-any.whl). A versão 0.1.0 é mantida como registro histórico.

## Síntese e censo de dados

Execute na raiz desta revisão com Python 3.12 ou superior. As rodas de distribuição anteriores em `dist/` não contêm a extensão experimental.

```sh
python -m examples.sintese
python -m examples.censo
python -m unittest discover -s tests
```

O módulo `gfna.synthesis` fornece `uniform_counts` para calcular multiplicidades mínimas em sorteios uniformes, `difference` para identificar um resultado com massas diferentes e `dice_pairs` para enumerar pares de dados independentes de seis faces com rótulos inteiros de 1 até o limite indicado. A distribuição conjunta opcional inclui a soma e o teste de igualdade. Os cálculos usam massas racionais.

O exemplo de deslocamento admite 18 cartas ou dois pares alternativos de dados com probabilidades de dupla 2/9 e 1/6. O censo verifica a recuperação exata de 377 distribuições de somas e 406 distribuições conjuntas para rótulos até 3. Para rótulos até 6, classifica 106.953 configurações sem executar a busca inversa para cada classe. As colunas são número de classes, classes unitárias, tamanho máximo e pares de configurações indistinguíveis. Os resultados se referem a modelos ideais sem memória.

Para reproduzir os dados dos gráficos, execute `python -m examples.tabelas` em uma pasta de trabalho do projeto. O comando grava ou substitui `deslocamento.dat` e `limiar.dat` no diretório atual. Compare essas tabelas com as da raiz do GFNA. Cada linha conta, entre 36 realizações, a soma indicada, as duplas e as ocorrências de máximo maior ou igual a 5 para cada alternativa. Os desenhos são produzidos no próprio manuscrito com TikZ e PGFPlots.

## Ordem das observações

A partir da raiz, execute `python -m examples.ordem` para gerar ou substituir `ordem.dat` no diretório atual. A tabela registra, para cada regra, o número de blocos entre 36 leituras, as classes de 106.953 configurações e os pares de configurações distintas na mesma classe. O programa também imprime as arestas do diagrama de cobertura e o resultado de uma redução de colunas. Use `python -m unittest discover -s tests` para os testes.

R indica o par ordenado, U o par sem ordem, S a soma, D a dupla, H o teste de máximo pelo menos 5, K o número de leituras ímpares e P a paridade da soma. Smax, Smin e Sprod juntam à soma o máximo, o mínimo e o produto, respectivamente. O censo usa uma ordem canônica dos dados. A leitura R retém a posição de cada um nessa ordem.

Em `gfna.observations`, forneça as observações na mesma ordem sobre o mesmo domínio de resultados. `partition` numera os blocos, `witness` devolve dois índices que refutam uma recuperação e `reduce_columns` elimina, uma por vez, as colunas recuperáveis das demais. O resultado é irredundante, sem garantia de cardinalidade mínima. Distribuições-alvo devem ser conferidas antes de projetar as colunas.

## Aproximação por custo de produção

Execute com Python 3.12 ou posterior, a partir da raiz desta revisão.

```sh
python -m examples.custos --catalog examples/custos.csv --target examples/alvo.csv --copies 100 1000 --budget 45
python -m examples.custos --copies 100 1000 --budget 45 --support-only
```

O catálogo é hipotético. Use uma cópia do CSV com um modelo por linha. Em `id` use um identificador único sem espaços. Em `unit` e `setup` informe os custos inteiros não negativos por exemplar e por preparação do modelo na mesma unidade, por exemplo centavos. Em `faces` separe as inscrições inteiras por espaços e repita as que ocorrem em mais de uma face. O orçamento é por jogo na mesma unidade. A preparação é cobrada uma vez por modelo usado na tiragem. Se o preço já a incluir, use zero em `setup`.

No alvo, cada soma aparece em uma única linha. `total` é a frequência desejada e `doubles` conta quantas dessas ocorrências são duplas. Use contagens inteiras com uma escala comum. As demais somas têm massa zero. O programa compara tanto a soma isolada quanto a distribuição conjunta com o indicador de dupla. Outras regras simétricas podem usar `gfna.cost.evaluate` diretamente.

O cálculo usa frações exatas e avalia todos os pares com repetição. O resultado minimiza variação total sob um teto de custo por jogo, com desempate por menor custo. Colchetes vazios indicam inviabilidade. A opção `--support-only` proíbe resultados de massa zero no alvo, mas admite deixar de produzir uma saída desejada. O programa gera ou substitui no diretório atual as fronteiras `cost-TIRAGEM-S.dat` e `cost-TIRAGEM-SD.dat` (sufixo `-fixed` com o filtro), com decimais para uso em gráficos. Os cálculos de decisão não usam os arredondamentos.

## Preços da The Game Crafter

Execute `python -m examples.tgc` para reproduzir as fronteiras de dois dados para a corrida, gravando ou substituindo `tgc.dat`. A consulta das fichas identificadas nas tabelas ocorreu em 29/12/2026. Valores em USD, separados da tabela hipotética. As cotações não incluem frete, tributos, montagem, embalagem, mão de obra nem garantia de disponibilidade. Preços sujeitos a alteração.

- `examples/tgc-stock.csv` contém preços por unidade nas faixas iniciadas em 1, 10, 100 e 1.000 peças de um modelo, inclusive peças auxiliares. Dois dados idênticos em cada jogo somam suas quantidades para o desconto.
- `examples/tgc-printed.csv` contém os exemplos de preço por tiragem de jogos, por dado personalizado ou por folha inteira no caso dos demais materiais. A coluna per_sheet indica a capacidade da folha ou 1 para um dado impresso. O conjunto SpinnerMat requer uma seta à parte.
- O programa compara sete modelos convencionais com as quatro marcações de D6 da corrida. Os dados convencionais têm leituras de 1 a n, com zero interpretado como dez no D10. As marcações A1 a B2 vêm de custos.csv, cujos preços são ignorados para este experimento. Combinar preços de peças avulsas e de impressão é uma hipótese de orçamento. As peças auxiliares não entram na busca sobre dados.

## Estudos de equivalência, síntese, mesa e aproximação

Na raiz, Python 3.12+ e biblioteca padrão. Saídas de referência em `results/`, Windows e Python 3.14.5. Os tempos dependem da máquina. Falhas de controles geram exceção. Na mesa use uma pasta temporária gravável, com SQLite e threads disponíveis.

| Comando | Resultado |
|---|---|
| `python -m examples.identifica` | Teste de Sidon fraco e enumeração independente de alfabetos |
| `python -m examples.sensibilidade` | Censo por suporte, marginais e distância conjunta |
| `python -m examples.inversa` | Comparação de conjuntos de soluções, segundos incluindo construção do índice e verificação, excluindo construção do oráculo |
| `python -m examples.mesa` | Leis exatas por observador e transações SQLite locais com identidades confiáveis |
| `python -m examples.otimo` | CSV do estudo de aproximação. A última linha de cada execução é uma instância, sem rodapé |

Em otimo.csv, uniform é o alvo de dois dados uniformes convencionais de m faces, shift transfere uma ocorrência da soma 2 para 3. Divida arithmetic, relaxed, optimum, single e multi por denom para obter distâncias. O orçamento é a soma dos tamanhos dos suportes individuais. Os campos a e b são sequências de inscrições, que devem ser lidas como texto. Os tempos em microssegundos separam oráculo (incluindo geração dos dados), inicialização por descida e busca com limites. A checagem posterior dos limites fica fora dos tempos. Os contadores visited e warm_calls medem etapas diferentes e podem incluir pares comuns.

## Fabricação com inscrições livres

Execute na raiz, em ordem, com Python 3.12 ou superior. Os dois primeiros comandos usam a biblioteca padrão. A auditoria opcional usa NumPy (execução de referência com Python 3.14.5 e NumPy 2.5.3, sem -O).

1. `python -m examples.producao` calcula os mínimos por par de produtos e as fronteiras preço–erro nas cinco tiragens do catálogo arquivado. O programa usa o alvo da corrida em alvo.csv e as duas planilhas tgc. A base 512 e os índices de expoentes pressupõem no máximo 20 faces e valores de 1 a 20.
2. `python -m examples.suportes` verifica as contagens de equipamentos admissíveis por uma decomposição em suportes compatíveis.
3. `python -m examples.confere_producao` verifica histogramas por produto matricial, testemunhas, número de empates, preços e dominância. Compartilha os dados e a geração das marcações com o cálculo principal.

Os arquivos results/production-*.csv são reescritos. Em blocks e frontier, fixed é o catálogo de 11 modelos e free inclui D4, D6 e D8 personalizados (C4, C6, C8) com valores de 1 a 6 e repetições. D indica estoque. strict=1 exclui resultados ausentes do alvo, sem obrigar que todos os demais ocorram. O campo tv vazio indica inviabilidade. ties conta empates no bloco. O preço usd é por jogo. A fronteira guarda uma testemunha por ponto. Em support, tested e compatible contam pares de suportes e designs conta pares de produtos marcados. Os CSV se referem a escolhas de fabricação, incluindo alternativas com a mesma lei. Nenhum preço é atualizado pela rede.

## Conversão com dados comuns e custo total

`python -m examples.economia` produz conversion.csv, conversion.tex, prices.tex, economics.csv e economics.dat em results. A enumeração ordena tabelas pelo número de inversões dentro de cada classe de dupla, depois por jogadas e células alteradas. `node examples/verify_conversion.js` reproduz a conversão de referência a partir do alvo fixo da corrida. Compare a saída com results/conversion.csv.

Os D6 convencionais de 16 mm da [BoardGamesMaker](https://www.boardgamesmaker.com/print/dice-16mm.html) usam preços por quantidade de unidades idênticas consultados em 29/12/2026, sem transporte. A outra fonte é a tabela TGC do repositório. TGC e BGM comparam dois dados personalizados TGC com dois comuns do fornecedor indicado. reuse compara dois D6 BGM com um lançado duas vezes. Valores em dólares, participações e redução em porcentagem sobre o total aplicável. O custo dos demais itens, o investimento de US$ 500 e o adicional de US$ 0,10 por cópia são cenários, não cotações. Não há dados de usuários.

## Orçamentos externos, tema e mecanismos alternativos

Execute `python -m examples.comparacao` (biblioteca padrão). Dados consultados em 29/12/2026, com endereços de origem por registro. As tabelas em examples usam ponto e vírgula como separador. Os valores são históricos e não implicam estoque, encomenda confirmada ou custo de produção inferido de varejo.

- external-bom.csv contém sete orçamentos, com linhas de custo por lote. PN8, PN14, PNX, PN20 e PN1 são fichas estimativas PrintNinja, Y20 é uma projeção do projeto 2020: The Game e BIO é o gasto informado para Bioflash. Os itens somam a produção, com envio separado. O campo vazio de envio não representa envio gratuito. Em BIO a linha agrupa dados e pinos. Não interpretar seu valor como preço dos dados. Os resultados external-shares.csv e .dat distinguem denominadores e o corte necessário na rubrica para reduzir a produção em 5%.
- external-bulk.csv registra pisos de quantidade e valores unitários em dólares da BoardGamesMaker. external-costs.csv inclui conjuntos hipotéticos com peças idênticas. Seis fichas simples exigem identificação adicional. Cartas são em branco, a seta avulsa não inclui base. D20M é marmorizado.
- external-special.csv registra exemplos de varejo em moeda local, com componentes, conjuntos e jogos completos identificados separadamente. theme.csv restringe as razões aos conjuntos de sete dados da TDSO.
- uniform-targets.csv compara blocos mínimos de lançamentos uniformes independentes com rejeição, sem otimização do comprimento. binary-sensitivity.csv supõe lançamentos independentes e três probabilidades ilustrativas. Não houve medição física de equilíbrio.
