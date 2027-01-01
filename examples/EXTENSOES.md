# Experimentos dos capítulos 21 a 23

Na raiz do GFNA-Code use Python 3.12 ou posterior, com as asserções habilitadas e sem dependências externas.

```sh
python -m examples.extensoes
python -m examples.fatores
```

Os comandos substituem, respectivamente, results/extensoes.json e results/fatores.json. O segundo usa os alvos do primeiro. Guarde uma cópia dos resultados de referência antes de medir novamente. Os tempos dependem da máquina e da carga. Para reproduzir o censo original e as consultas exaustivas de síntese execute também `python -m examples.inversa`.

* census usa faces do primeiro e do segundo dado na chave e inscrições de 1 a 5. As colunas contam equipamentos e pares de equipamentos equivalentes pela soma, pelas duas marginais e pela lei conjunta.
* race usa a distância de chegada. Cada linha traz, para E e F, probabilidade de vitória e duração média em frações e em decimais. Os nomes A e B no programa correspondem a E e F no texto.
* bench usa faces e limite de inscrição. Os tempos brutos estão em ns por lote de seis consultas, com preparação separada. peak é o pico adicional em bytes do construtor medido pelo tracemalloc. fatores.json repete as consultas por fatoração com coeficientes inteiros não negativos.
* costs.rows usa observação, índice do alvo (0, 1, 2 para E, F, H), política (1 proíbe saídas novas) e número de D6 personalizados. Cada linha registra erro em unidades de 1/36, uma solução e a quantidade viável. Ausência significa inviabilidade. costs.prices registra dólares por par em ordem de zero a dois personalizados. As faixas são aplicadas por posição, sem consolidar pedidos.
* Os preços TGC vêm dos CSV desta pasta. O cenário alternativo usa o [D6 de madeira da BoardGamesMaker](https://www.boardgamesmaker.com/print/custom-d6-16mm-wooden-dice.html), consultado em 2027-01-01, a US$ 2,50, 1,75 e 1,30 por dado para 100, 500 e 1.000 unidades. Estoque sempre TGC. Frete e tributos excluídos.
