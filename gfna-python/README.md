# GFNA 0.1.0 — protótipo de geradores físicos de números aleatórios

Biblioteca Python experimental que implementa parte das propostas de formalização e de API do artigo sobre GFNA. Sem dependências de execução externas. Requer Python 3.10 ou superior. Não é uma biblioteca publicada no PyPI.

## Instalação e testes

A partir deste diretório:

```sh
python -m pip install .
python -m unittest discover -s tests -v
python examples/mecanismos.py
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
deck.reserve(item, until="fase 2")
deck.release(item)
deck.return_item(item)   # devolve sem embaralhar

urn = Urn([1, 2])
assert urn.experiment(2).sum().distribution().pmf == {3: 1}
```

O baralho e a urna mantêm identidades de itens mesmo quando valores se repetem. Um baralho é inicialmente ordenado: `shuffle()` inicia uma ordem aleatória. A urna sorteia uniformemente entre itens disponíveis. `draw(n, replace=True)` realiza novos sorteios com reposição; os resultados são observações (os itens não são transferidos ao estado retirado). `experiment(n)` descreve uma distribuição da população atual, sem alterar a sessão; para um baralho de ordem conhecida, use `randomize=False`.

A seleção em `DicePool` retorna IDs locais ao conjunto. Estados de participação são ativo, congelado, reservado e descartado. Dados congelados continuam na soma. A condição de liberação de uma reserva e a decisão de continuar ou parar pertencem às regras do jogo; a sessão não interpreta automaticamente turnos, políticas humanas ou pontuação.

## Notação textual implementada

- Geradores: `D6`, `2D6`, `1D[1,1,2,2,2,6]`, `1R[1:1,2:2,3:3]`, `4B`.
- Operadores aritméticos: soma, diferença, produto e parênteses.
- Coleções: `V(4D6)`, `SUM`, `MAX`, `MIN`, `PRODUCT`, `SORT`, `KH`, `KL`, `KTH`, `COUNT(x>=5,V(6D6))`.
- Operações numéricas: `DIFF`, `ABS`, `CLAMP`, `CONCAT10`.

Não usa `eval`. A DSL é um subconjunto: declarações de estado, atribuições, `MAP` com funções arbitrárias e comandos de sessão são feitos pela API Python, não pelo parser atual.

## Limites deste protótipo

- A análise exata funciona para expressões e fotografias de populações de suporte finito. A análise automática de sessões arbitrárias com estado não foi implementada.
- A repetição e a explosão são limitadas explicitamente; não há representação simbólica de distribuições de suporte infinito.
- O cálculo de somas de repetições independentes usa convolução; outras operações podem enumerar produtos de resultados. Não é uma implementação do algoritmo de Icepool. A opção `max_work` limita a carga do avaliador exato; se excedida, lança `ExactLimitError`, sem normalizar um resultado parcial.
- A biblioteca não é um motor completo de jogos: as regras de progressão de fase, informações privadas, invalidação da tentativa (BUST) e políticas de parada são responsabilidade da aplicação.
- Amostragem realiza sorteios computacionais reproduzíveis, não medição de componentes físicos.

## Validação

`tests/test_gfna.py` contém casos de referência matemáticos e operacionais: 2D6, dados de Sicherman, vantagem, seleção dos maiores, distribuições ponderadas, relançamento/explosão, dependência, urnas com/sem reposição, congelamento, identidade de componentes, restrições de ações, parser e reprodutibilidade. O arquivo `test-results.txt` registra a execução local.
