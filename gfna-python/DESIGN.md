# Arquitetura e contratos de GFNA 0.2.0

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
| Reroll[T] | Expr[T] | Substituição condicional e limitada de leituras. |
| RepeatUntil[T] | Expr[Attempt[T]] | Registro de tentativas, inclusive falha. |
| Accumulate[T] | Expr[int] | Acumulação de escores com parada condicional. |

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

## Modelo operacional

O módulo `gfna/state.py` separa definição, identidade, observação e estado.
A classe `Reading` contém a identidade local, a definição de dado, a última
observação, o estado de participação e a condição de reserva. Dados ativos
podem ser lançados. Congelados contribuem ao escore, mas não são relançados.
Reservados e descartados ficam fora do escore até uma transição autorizada.
As regras do jogo decidem quando liberar reservas e reiniciar tentativas.

Em populações, cada `Item` possui identidade local e um identificador de
propriedade que impede que a identidade de um baralho seja confundida com
a de outro. O estado `available` corresponde exatamente à presença de um
item na lista de disponíveis. O baralho usa a ordem dessa lista, enquanto a
urna escolhe um índice aleatório. A análise por `experiment` fotografa a
população e não altera a sessão. Compras com reposição observam itens sem
transferir sua posse.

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
