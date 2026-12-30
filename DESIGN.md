# Arquitetura e contratos de GFNA 0.3.0

## Interpretação do modelo

O núcleo (`gfna/core.py`) representa uma expressão como uma árvore de
experimentos finitos, em vez de guardar uma realização. Os nós concretos são
dataclasses imutáveis. Dois caminhos interpretam a árvore: `_sample` consome
uma fonte de aleatoriedade computacional, e `_exact` calcula massas racionais
com `Fraction`. Uma chamada a `distribution` cria um orçamento compartilhado
(`_Budget`) para que operações combinadas possam interromper uma enumeração
excessivamente cara sem retornar uma distribuição parcial normalizada.

| Nó | Contrato | Interpretação |
| --- | --- | --- |
| Source | Expr[int] | Leituras inteiras indexadas com pesos normalizados. |
| Constant[T] | Expr[T] | Uma leitura determinística. |
| Repeat[T] | Expr[tuple[T, ...]] | Produto ordenado independente. |
| SumRepeat | Expr[int] | Convolução das massas dos somandos. |
| Transform[A, B] | Expr[B] | Imagem de uma distribuição por função pura. |
| PairOp[A, B, C] | Expr[C] | Produto independente seguido de transformação. |
| Bind[A, B] | Expr[B] | Seleção condicional da próxima expressão. |
| RollAgain[T, U] | Expr[U] | Repetição condicional e limitada, com o efeito declarado. |
| RepeatUntil[T] | Expr[Attempt[T]] | Registro de tentativas, inclusive falha. |

O tipo do resultado é um parâmetro genérico limitado a `Hashable`, pois
a análise exata emprega resultados como chaves de mapas. A função fornecida
a `map`, `bind` ou a um predicado deve ser pura e determinística para que
as duas interpretações tenham a mesma semântica. A tipagem não prova essa
propriedade. Cada ocorrência de um gerador é independente, mesmo que duas
ocorrências referenciem o mesmo objeto. Para reutilizar uma observação,
transforma-se ou condiciona-se uma única realização.

As operações aritméticas usam resultados inteiros e as operações de ordem
e redução aplicam-se às coleções apropriadas. A distribuição mantém massa
total exatamente igual a um e disponibiliza uma cópia defensiva de seu mapa.
O cálculo intermediário pode usar subdistribuições: os ramos de parada e
continuação não devem ser normalizados isoladamente.

### Um nó para todas as repetições

Relançar, explodir e ficar com a melhor leitura diferem apenas na função
que junta o resultado guardado ao novo. `RollAgain` recebe essa função em
`merge`. Sem ela, o novo resultado substitui os anteriores, e a análise
exata precisa conhecer só a massa total que continua. A condição examina
sempre o último resultado, e por isso o número de lançamentos não depende
do efeito.

`RepeatUntil` não foi absorvido porque seu resultado é um registro, com
sucesso e número de tentativas. O valor que ele devolve tem a mesma lei de
uma repetição com `replace`, condição negada e uma tentativa a menos no
limite, o que é verificado nos testes.

## Peça, lançamento e leitura

O módulo `gfna/pieces.py` separa o que `Die` cria de uma vez. `Piece` tem
faces, pesos, condições de lançamento e identidade, mas nenhum número.
`throw` produz um `Rest`, a posição em que a peça parou, e `read` aplica a
ela uma `ReadingRule`. A `Observation` resultante leva a regra e a `Origin`,
formada pelo lançamento e pela peça.

Os identificadores vêm de `uuid`, e não da fonte pseudoaleatória. Assim,
gerar uma origem não altera a sequência de sorteios de uma semente, e duas
sessões com a mesma semente não produzem origens iguais.

Leituras de mesma origem são funções da mesma face, e sua lei conjunta não
é o produto das marginais. `Piece.joint` calcula essa lei por uma fonte
sobre os índices das faces, seguida de uma transformação.

As condições de lançamento são um campo de `Source`. Entram na igualdade
entre fontes, porque pesos medidos em condições diferentes descrevem
geradores diferentes, e não entram no cálculo.

## Modelo operacional

O módulo `gfna/state.py` separa definição, identidade, observação e estado.
A classe `Reading` contém a identidade local, a definição de dado, a última
observação, o estado de participação e a condição de reserva. Dados ativos
podem ser lançados. Congelados contribuem ao escore, mas não são relançados.
Reservados e excluídos ficam fora do escore até uma transição autorizada.
As regras do jogo decidem quando liberar reservas e reiniciar tentativas.

Em populações, cada `Item` possui identidade local e um identificador de
propriedade que impede que a identidade de um baralho seja confundida com
a de outro. O estado `available` corresponde exatamente à presença de um
item na lista de disponíveis. O baralho usa a ordem dessa lista, enquanto a
urna escolhe um índice aleatório. A análise por `experiment` fotografa a
população e não altera a sessão. Compras com reposição observam itens sem
transferir sua posse.

Excluir um dado (`drop`) altera apenas a sua participação. Descartar uma
carta (`discard`) altera o que poderá ser comprado depois. Os dois estados
têm nomes diferentes, `dropped` e `discarded`.

Reservar um número cria uma `Note`, guardada na sessão até ser liberada. O
dado volta a ser ativo sem leitura, e a soma falha enquanto ele não for
lançado ou excluído. A alternativa, manter o número também no dado, faria
com que ele contasse duas vezes. Uma carta retirada não entra em soma
alguma, e por isso basta impedir que seu número seja anotado de novo
enquanto a primeira anotação estiver pendente.

A posição de devolução é convertida em índice por `_place`, que cada
população implementa. O baralho interpreta topo, fundo ou lugar contado a
partir de 1. A urna recusa qualquer posição.

Operações em lote validam todas as precondições antes de alterar o estado.
Isso não implica rollback do estado interno da fonte pseudoaleatória
injetada se essa fonte falhar durante uma operação.

## Notação

O módulo `gfna/notation.py` utiliza análise descendente recursiva. A análise
léxica reconhece uma lista fechada de símbolos, e os métodos `expr`,
`term` e `atom` implementam precedência e associatividade. A notação
constrói as mesmas expressões que a API Python, não um avaliador separado.
As conversões de tipo localizadas na fronteira entre sintaxe e expressão
representam a forma esperada dos operandos; não executam conversões de
valores nem substituem as verificações dinâmicas.

## Convenções e decisões de tipagem

| PEP | Aplicação no projeto |
| --- | --- |
| 8 | Imports ordenados, nomes, indentação e linhas de até 79 caracteres; comentários e docstrings até 72. |
| 257 | Docstrings de módulos, classes, funções e métodos com descrição de finalidade. |
| 3107 / 484 | Anotações dos parâmetros e retornos, incluindo funções internas e testes. |
| 526 | Atributos, coleções vazias, variáveis de estado e outras variáveis cuja tipagem precisa ser explícita. |
| 544 | Protocolo estrutural RandomSource, independente da classe concreta da fonte. |
| 585 / 604 | Coleções parametrizadas nativas e uniões com o operador vertical. |
| 695 | Parâmetros de tipo nativos nas classes e funções, e declaração de aliases com type. |
| 561 | Inclusão de py.typed no pacote para verificadores consumidores. |

A tipagem não depende de `Any` explícito nem de supressões de diagnóstico.
As variáveis locais de tipo evidente são inferidas; declará-las
redundantemente não é exigido por PEP 526. Atributos com estados discretos
utilizam aliases `Literal`. Sobrecargas em `draw`, `bind` e `vector`
preservam a inferência dos resultados conforme a assinatura utilizada.

A verificação estática é diferente de uma validação em tempo de execução.
Por exemplo, uma anotação inteira permite que um verificador aceite
`bool`, subtipo de `int`; os validadores de leituras rejeitam esse caso
quando a semântica exige um inteiro propriamente dito.

## Validação e limites

A configuração em `pyproject.toml` define a versão-alvo do Python, a
checagem estrita do Mypy e as regras de lint de Ruff. Pycodestyle verifica
também o limite de 72 caracteres para comentários e docstrings. Os testes
de tipagem usam `typing.assert_type`, que é interpretado pelos verificadores
estáticos e não realiza uma verificação de tipo em tempo de execução.

A versão mínima é 3.12 por causa da PEP 695; manter as versões 3.9–3.11
exigiria outra implementação ou abandonar a sintaxe nativa moderna.
A checagem estrita e os testes não constituem prova formal de correção
para toda expressão arbitrária, nem validação estatística de dados físicos.
