# Projeto inverso de mecanismos aleatórios

Estudo computacional exploratório de 2 de janeiro de 2027.
O [artigo em inglês](https://github.com/xexeo/GFNA-paper1/tree/main/inverse-design) discute as hipóteses e fontes das regras.
A referência desta execução é Python 3.14.5 em Windows com biblioteca padrão.
Execute a partir da raiz com Python 3.12 ou superior, mantendo as asserções habilitadas.
Os comandos substituem somente as sete tabelas derivadas no diretório indicado.

```sh
python -m examples.inverse_design
python -m examples.battle_design
python -m examples.battle_policy
python -m unittest discover -s tests
git diff -- results/inverse_design
```

## Como construir uma solução

Em [decisions.csv](decisions.csv), escolha o alvo, a tiragem, a família e a tolerância.
Localize em [designs.csv](designs.csv) as linhas do dispositivo e alvo.
Numere as classes de leitura a partir de 1.
Cada número de `early` encerra, inclusive, um intervalo.
Os valores acima do último corte pertencem à última categoria.
Por exemplo, com o D20 e três dados de ataque contra dois de defesa, os cortes 6 e 13 representam nenhuma baixa do defensor em 1–6, uma em 7–13 e duas em 14–20.
A coluna `late` fornece outra solução extrema, que pode coincidir com a primeira.
As colunas `target` e `realized` são contagens, cada uma com seu próprio denominador igual à soma da linha correspondente.

- Dn usa a leitura de um dado de estoque de 1 a n.
- Sa×b usa a soma de dois dados, com índice igual à soma menos um.
- Ia×b usa o índice (x−1)b+y, com dois dados em papéis fixos. Para dados iguais, lançar em ordem e lembrar o primeiro. Cobram-se duas peças em ambos os modelos.
- Deck usa cartas numeradas com devolução e nova seleção uniforme. O sufixo indica quantas cartas usar da folha.
- W usa uma roleta ideal com setores iguais numerados. A base e uma seta são cobradas por jogo.

As famílias simple, flat e all abrangem respectivamente dado único ou soma, baralhos ou roletas, e o catálogo inteiro incluindo índices.
A tabela contextual é necessária mesmo nas famílias mais simples.
Os preços em `units` e `lower` usam décimos de milésimo de dólar por jogo.
A coluna lower dá o maior dos custos mínimos por contexto, um limite inferior que permite escolher equipamentos diferentes sem somar seus preços.
O sinal de menos indica inviabilidade.
A fronteira em [frontier.csv](frontier.csv) retém cada redução estrita de erro com o aumento do preço.
As comparações usam as tabelas históricas tgc-stock e tgc-printed em examples, com descontos de peças idênticas e folhas inteiras.
Não estão incluídos custos de manuais, memorização, tempo ou montagem.

## Dados e ordem das análises

1. [battles.csv](battles.csv) avalia as duas escolhas de cortes em 400 estados de combate. A coluna delta é a diferença com sinal no estado de maior erro absoluto. Flips conta travessias estritas de 50%.
2. Após observar a propagação do erro, [calibration.csv](calibration.csv) compara a regra local com uma busca nas opções de arredondamento adjacentes. As seis colunas finais são contagens de faces por categoria, não cortes.
3. A análise de sensibilidade aplica as tabelas congeladas a duas políticas adicionais. Após observar perdas com o limite de dois dados, [robust.csv](robust.csv) reajusta as tabelas no conjunto das três políticas. [policy.csv](policy.csv) compara os três critérios na faixa externa. Os estados externos compartilham subproblemas com a faixa de ajuste e já tinham sido inspecionados. Trata-se de extrapolação descritiva, sem teste confirmatório.
4. O teste independente de programação dinâmica confere os 3.587 erros locais. A propagação direta de massas verifica cinco estados do combate original. Os testes incluem a tabela de preços e o tratamento de empates.

O modelo trata a distribuição de um resultado ordenado por consulta.
Efeitos que dependem da identidade das faces, de escolhas durante o sorteio ou de informação oculta demandam uma especificação adicional.
Não há dados de participantes ou de protótipos físicos.
