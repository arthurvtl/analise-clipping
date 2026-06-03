# Métodos de Integração Numérica

> Dados reais usados nos exemplos: **Inversor 01 — dia 01/01/2025**
> Régua calculada: 936,7 W/m² | Janela: 06:00 às 18:30
> Referência (Δt = 5 min, 151 pontos): **2222 kWh gerados** | **43,25 kWh perdidos por clipping**

O objetivo de todos os métodos é o mesmo: **aproximar a área sob a curva de potência** usando apenas os pontos discretos que o sensor coletou.

$$E = \int_{t_{inicio}}^{t_{fim}} P(t)\, dt \approx \text{método numérico}$$

A diferença entre eles está em *como* cada método imagina o comportamento da função entre dois pontos amostrados.

## Como usar esta nota na apresentação

Esta nota é o material de apoio para explicar as contas com calma, caso alguém pergunte "mas como esse número saiu?".

A ordem mais natural para falar é:

1. **Começar pela ideia física:** potência é uma taxa instantânea; energia é potência acumulada no tempo.
2. **Mostrar a integral contínua:** $E = \int P(t)\,dt$.
3. **Explicar a limitação prática:** o sistema não tem uma função contínua, tem leituras de 5 em 5 minutos.
4. **Mostrar a aproximação discreta:** cada leitura vira uma fatia de área.
5. **Comparar os métodos:** Riemann usa retângulos, Trapézio usa retas, Simpson usa parábolas.
6. **Fechar com clipping:** a mesma lógica calcula a área vermelha da perda.

O ponto principal para defender oralmente:

> A integral definida entra porque tanto a energia gerada quanto a energia perdida por clipping são áreas em gráficos de potência contra tempo.

---

## Base comum: o que está sendo integrado

No dashboard, o eixo horizontal é o **tempo** e o eixo vertical é a **potência**.

| Grandeza | Símbolo | Unidade | Interpretação |
|---|---:|---:|---|
| Tempo | $t$ | h | Horário da medição |
| Potência real | $P_{real}(t)$ | kW | O que o inversor realmente entregou |
| Potência teórica | $P_{teorica}(t)$ | kW | O que seria possível sem o limite do inversor |
| Potência perdida | $P_{perdida}(t)$ | kW | Diferença entre o possível e o que foi entregue |
| Energia | $E$ | kWh | Potência acumulada ao longo do tempo |

### Por que a unidade vira kWh?

A unidade da área vem da multiplicação dos eixos:

$$\text{área} = \text{potência} \times \text{tempo} = \text{kW} \times \text{h} = \text{kWh}$$

Exemplo simples:

Se o inversor fica constante em $200 \text{ kW}$ durante $3 \text{ h}$:

$$E = 200 \times 3 = 600 \text{ kWh}$$

Mas no projeto a potência **não** fica constante. Ela sobe de manhã, satura no pico e cai à tarde. Por isso a conta correta é a integral:

$$E_{gerada} = \int_{t_{inicio}}^{t_{fim}} P_{real}(t)\,dt$$

Como os dados são discretos, o software troca a integral por uma soma de áreas pequenas:

$$E_{gerada} \approx \sum \text{área das fatias}$$

### Como ler a fórmula da integral

A fórmula mais importante da apresentação é:

$$E_{gerada} = \int P_{real}(t)\,dt$$

Ela pode ser lida em voz alta assim:

> "A energia gerada é igual à integral da potência real em função do tempo."

Ou, em linguagem mais simples:

> "Para saber quanta energia foi gerada, eu acumulo a potência real ao longo do tempo."

Agora, parte por parte:

| Símbolo | Como ler | O que significa no projeto |
|---|---|---|
| $E_{gerada}$ | energia gerada | Resultado final em kWh |
| $=$ | é igual a | Indica como a energia será calculada |
| $\int$ | integral | Uma soma contínua de pequenas partes da curva |
| $P_{real}(t)$ | potência real em função do tempo | A curva do `active_power`, em kW |
| $t$ | tempo | O horário da medição |
| $dt$ | pedacinho de tempo | Uma fatia muito pequena de tempo |

O símbolo $\int$ parece estranho no começo, mas a ideia é simples: ele representa uma **soma de área**.

Se a potência fosse constante, bastaria fazer:

$$E = P \times \Delta t$$

Mas como a potência muda durante o dia, a integral faz essa soma para toda a curva:

$$E_{gerada} = \int P_{real}(t)\,dt$$

Na prática, como o sistema mede de 5 em 5 minutos, o $dt$ vira:

$$\Delta t = 5\text{ min} = \frac{5}{60}\text{ h} \approx 0{,}0833\text{ h}$$

Então a integral contínua vira uma soma discreta:

$$E_{gerada} \approx P_1\Delta t + P_2\Delta t + P_3\Delta t + \ldots$$

Exemplo de uma única fatia:

Se às 12:00 o inversor registrou:

$$P_{real} = 252{,}97 \text{ kW}$$

e essa leitura representa 5 minutos:

$$E_{12:00} \approx 252{,}97 \times \frac{5}{60} = 21{,}08 \text{ kWh}$$

Essa é a energia aproximada daquela fatia de 5 minutos. A energia do dia é a soma de todas as fatias.

> Fala curta: "A integral soma potência no tempo. Como potência está em kW e tempo em horas, o resultado sai em kWh."

### As duas integrais do projeto

Existem duas integrais importantes:

#### 1. Energia gerada

É a área sob a curva verde:

$$E_{gerada} = \int P_{real}(t)\,dt$$

Com os dados reais do Inversor 01 em 01/01/2025:

$$E_{gerada} \approx 2222{,}14 \text{ kWh}$$

#### 2. Energia perdida por clipping

É a área vermelha, isto é, a área da potência que o inversor não conseguiu entregar:

$$E_{clip} = \int P_{perdida}(t)\,dt$$

Onde:

$$P_{perdida}(t) = \max(0,\;P_{teorica}(t)-P_{real}(t))$$

No caso demonstrado:

$$E_{clip} \approx 43{,}25 \text{ kWh}$$

> Para falar de forma simples: energia gerada é a área verde; clipping é a área vermelha.

### Exemplo pontual do clipping às 12:00

Dados do Inversor 01 em 01/01/2025 às 12:00:

| Dado | Valor |
|---|---:|
| Irradiância medida | $1004{,}79 \text{ W/m}^2$ |
| Régua de saturação | $936{,}7 \text{ W/m}^2$ |
| Potência nominal | $253 \text{ kW}$ |
| Intervalo da leitura | $5 \text{ min} = \frac{5}{60}\text{ h}$ |

Primeiro calculamos o excedente de irradiância:

$$G_{excedente} = 1004{,}79 - 936{,}7 = 68{,}09 \text{ W/m}^2$$

Depois calculamos o coeficiente angular que transforma irradiância em potência:

$$k = \frac{253}{936{,}7} \approx 0{,}2701 \text{ kW/(W/m}^2)$$

A potência perdida naquele instante é:

$$P_{perdida} = 68{,}09 \times 0{,}2701 \approx 18{,}4 \text{ kW}$$

Como esse ponto representa 5 minutos:

$$E_{perdida,\;12:00} = 18{,}4 \times \frac{5}{60} \approx 1{,}53 \text{ kWh}$$

Essa é a lógica de uma fatia. O software repete a conta em todos os horários do dia e soma:

$$E_{clip} \approx \sum P_{perdida}(t_i)\Delta t \approx 43{,}25 \text{ kWh}$$

---

## Leitura do gráfico (o que cada elemento significa)

Antes de entrar nos métodos, o que você vê no Lab de Cálculo 1:

- **Linha verde contínua** → Potência Gerada Real: todos os 151 pontos de 5 em 5 minutos. É a "verdade"
- **Linha azul tracejada** → Potência Teórica: o que seria gerado sem o limite do inversor
- **Área colorida** → a aproximação do método selecionado, usando apenas os pontos amostrados (13 pontos se Δt = 60 min)
- **Pontos marcados** → as posições onde o método efetivamente "leu" a potência

---

## 1. Soma de Riemann — Esquerda

### O que ela assume sobre a função

Entre dois pontos consecutivos $t_i$ e $t_{i+1}$, a Soma de Riemann Esquerda assume que a potência é **constante e igual ao valor no ponto esquerdo** $P(t_i)$. Ela congela o valor do início do intervalo e o mantém até o próximo ponto.

Geometricamente isso cria um retângulo: base = $\Delta t$, altura = $P(t_i)$.

### A fórmula destrinchada

$$E \approx \sum_{i=0}^{N-1} P(t_i) \cdot \Delta t$$

Expandindo para tornar explícito o que está sendo somado:

$$E \approx P(t_0) \cdot \Delta t + P(t_1) \cdot \Delta t + P(t_2) \cdot \Delta t + \ldots + P(t_{N-1}) \cdot \Delta t$$

Cada termo é a **área de um retângulo**:
- $P(t_i)$ é a altura (em kW)
- $\Delta t$ é a largura (em horas)
- $P(t_i) \cdot \Delta t$ é a área = energia naquele intervalo (em kWh)

O índice vai de $i = 0$ até $i = N-1$ — isso significa que o **último ponto coletado** ($t_N$) **não entra na soma**. Ele seria o ponto esquerdo do próximo intervalo, mas não há intervalo depois dele.

**Com Δt = 60 min e os dados reais:** cada retângulo tem 1 hora de largura. Com 13 pontos amostrados (06:00, 07:00, ..., 18:00), formam-se 12 retângulos. A altura de cada um é a potência medida na hora do início daquele bloco.

### Exemplo numérico rápido

Pegando só o trecho de 06:00 até 08:00 com $\Delta t = 1\text{ h}$:

| Horário | Potência real |
|---|---:|
| 06:00 | $65{,}96 \text{ kW}$ |
| 07:00 | $100{,}00 \text{ kW}$ |
| 08:00 | $145{,}94 \text{ kW}$ |

Para a Soma de Riemann Esquerda, usamos as alturas do início de cada intervalo:

- Intervalo 06:00–07:00 → altura $P(06:00) = 65{,}96$
- Intervalo 07:00–08:00 → altura $P(07:00) = 100{,}00$

Então:

$$E_{06-08}^{esq} \approx 65{,}96 \cdot 1 + 100{,}00 \cdot 1 = 165{,}96 \text{ kWh}$$

Observe a interpretação geométrica: são dois retângulos de largura 1 hora.

> Fala curta: "A esquerda olha para o começo do intervalo. Se a curva está subindo, ela tende a ficar abaixo da curva real."

### O que o gráfico mostra

![[lab_riemann_esquerda_60min.png]]

Com Δt = 60 min e 13 pontos: **2180,81 kWh** — erro de −41,34 kWh (−1,9% vs referência).

O que observar no gráfico:
- Os degraus ficam **atrasados em relação à curva real** — o retângulo mantém a altura baixa do início do intervalo enquanto a curva já subiu
- Na fase crescente (manhã, 06:00–12:00): os retângulos ficam **abaixo** da curva real → subestimação
- Na fase decrescente (tarde, 12:00–18:30): os retângulos ficam **acima** → superestimação
- Os erros de manhã e de tarde têm sinais opostos mas não se cancelam perfeitamente nessa curva assimétrica

Quando Δt vai a 5 min (151 pontos), os retângulos ficam tão finos que a área se torna praticamente indistinguível da curva real — resultado: **2222,77 kWh**, sem delta visível.

---

## 2. Soma de Riemann — Direita

### O que ela assume sobre a função

O espelho da Esquerda: entre $t_i$ e $t_{i+1}$, assume potência constante e igual ao **ponto direito** $P(t_{i+1})$.

### A fórmula destrinchada

$$E \approx \sum_{i=1}^{N} P(t_i) \cdot \Delta t$$

Expandindo:

$$E \approx P(t_1) \cdot \Delta t + P(t_2) \cdot \Delta t + \ldots + P(t_N) \cdot \Delta t$$

Diferença crítica em relação à Esquerda: o índice começa em $i = 1$ (não em $i = 0$). Isso significa que o **primeiro ponto** ($t_0 = $ 06:00) **não entra na soma** — ele seria o direito do intervalo anterior, que não existe. O **último ponto** ($t_N$) entra.

É literalmente a mesma soma com os índices deslocados de 1.

### Exemplo numérico rápido

Usando o mesmo trecho de 06:00 até 08:00:

| Horário | Potência real |
|---|---:|
| 06:00 | $65{,}96 \text{ kW}$ |
| 07:00 | $100{,}00 \text{ kW}$ |
| 08:00 | $145{,}94 \text{ kW}$ |

Para a Soma de Riemann Direita, usamos as alturas do fim de cada intervalo:

- Intervalo 06:00–07:00 → altura $P(07:00) = 100{,}00$
- Intervalo 07:00–08:00 → altura $P(08:00) = 145{,}94$

Então:

$$E_{06-08}^{dir} \approx 100{,}00 \cdot 1 + 145{,}94 \cdot 1 = 245{,}94 \text{ kWh}$$

No mesmo trecho, a direita dá bem maior que a esquerda porque a curva está subindo.

> Fala curta: "A direita olha para o fim do intervalo. Quando a potência cresce, ela antecipa valores maiores."

### O que o gráfico mostra

![[lab_riemann_direita_60min.png]]

Com Δt = 60 min: **2179,68 kWh** — erro de −42,46 kWh (−1,9% vs referência).

O que observar:
- Os degraus ficam **adiantados em relação à curva real** — o retângulo já assume a altura do ponto direito antes de chegar lá
- Na manhã (fase crescente): retângulos ficam **acima** da curva → superestimação
- Na tarde (fase decrescente): retângulos ficam **abaixo** → subestimação
- Visualmente é o "negativo" da Esquerda: onde a Esquerda erra para baixo, a Direita erra para cima

### Comparação Esquerda vs Direita

| Δt = 60 min | Energia Gerada |
|---|---|
| Riemann Esquerda | 2180,81 kWh |
| Riemann Direita | 2179,68 kWh |
| Diferença entre elas | 1,13 kWh |

Os dois erros são quase iguais em módulo e de sinais opostos — por isso a **média** deles seria uma boa aproximação. Isso é exatamente o que a Regra dos Trapézios faz.

---

## 3. Regra dos Trapézios

### O que ela assume sobre a função

Entre $t_i$ e $t_{i+1}$, a função varia **linearmente** — é uma reta conectando os dois pontos. O resultado geométrico é um trapézio (duas bases paralelas diferentes + lados paralelos ao eixo y).

A área de um trapézio com bases $P(t_i)$ e $P(t_{i+1})$ e altura $\Delta t$ é:

$$A_{trapezio} = \frac{P(t_i) + P(t_{i+1})}{2} \cdot \Delta t$$

### A fórmula destrinchada — passo a passo

Somando todos os $N$ trapézios:

$$E \approx \sum_{i=0}^{N-1} \frac{P(t_i) + P(t_{i+1})}{2} \cdot \Delta t$$

Expandindo cada termo:

$$E \approx \frac{\Delta t}{2} \Bigl[ \bigl(P(t_0)+P(t_1)\bigr) + \bigl(P(t_1)+P(t_2)\bigr) + \bigl(P(t_2)+P(t_3)\bigr) + \ldots \Bigr]$$

Agora observe que $P(t_1)$ aparece **duas vezes** (no fim do 1º trapézio e no início do 2º), $P(t_2)$ aparece duas vezes, e assim por diante. Só $P(t_0)$ e $P(t_N)$ aparecem uma vez cada:

$$E \approx \frac{\Delta t}{2} \Bigl[ P(t_0) + 2P(t_1) + 2P(t_2) + \ldots + 2P(t_{N-1}) + P(t_N) \Bigr]$$

**Por que o 2?** Cada ponto interno participa de dois trapézios — ele é o topo direito do trapézio anterior e o topo esquerdo do próximo. Por isso sua contribuição conta duas vezes.

**Conexão com Riemann:** A Regra dos Trapézios é **exatamente a média** entre Riemann Esquerda e Riemann Direita:

$$\text{Trapézio} = \frac{\text{Riemann Esquerda} + \text{Riemann Direita}}{2} = \frac{2180{,}81 + 2179{,}68}{2} = 2180{,}24 \text{ kWh} \checkmark$$

### Exemplo numérico rápido

No mesmo trecho 06:00–08:00:

| Intervalo | Cálculo do trapézio | Área |
|---|---:|---:|
| 06:00–07:00 | $\frac{65{,}96 + 100{,}00}{2}\times 1$ | $82{,}98 \text{ kWh}$ |
| 07:00–08:00 | $\frac{100{,}00 + 145{,}94}{2}\times 1$ | $122{,}97 \text{ kWh}$ |
| **Total** |  | **$205{,}95 \text{ kWh}$** |

Perceba a relação:

$$\frac{165{,}96 + 245{,}94}{2} = 205{,}95 \text{ kWh}$$

Ou seja, nesse trecho, o Trapézio é literalmente a média entre a Soma de Riemann Esquerda e a Soma de Riemann Direita.

> Fala curta: "O trapézio pega o valor inicial e o valor final e assume uma reta entre eles."

### O que o gráfico mostra

![[lab_trapezio_60min.png]]

Com Δt = 60 min: **2180,24 kWh** — erro de −41,90 kWh (−1,9% vs referência).

O que observar:
- As **retas azuis inclinadas** conectam os 13 pontos amostrados — cada segmento de reta é o topo de um trapézio
- As **barras verticais azuis** em cada ponto amostrado são as "paredes" do trapézio
- A área preenchida = soma dos 12 trapézios
- A diferença entre a reta e a curva real é pequena mas visível: a curva do sol é levemente côncava para baixo no pico (12:00–13:00) — a reta fica ligeiramente abaixo dela nesse trecho

Com Δt = 5 min, as retas ficam tão curtas que se tornam indistinguíveis da curva. Resultado: **2222,14 kWh** (referência).

---

## 4. Regra de Simpson (1/3)

### O problema que Simpson resolve

O Trapézio conecta dois pontos com uma reta. Mas a curva de potência solar não é reta — ela tem uma curvatura natural (sobe devagar de manhã, acelera, desacelera no pico, desce à tarde). Uma reta entre dois pontos quaisquer fica sempre um pouco aquém ou além da curva real.

```
Potência
  |      * ← ponto real da curva (acima da reta)
  |    *   *
  |  *       *  ← reta do Trapézio (fica abaixo)
  | *           *
  +──────────────→ tempo
    t_i         t_{i+1}
```

Para capturar essa curvatura, Simpson usa uma **parábola** — a próxima forma após a reta. Uma parábola pode curvar para cima ou para baixo, acompanhando melhor a forma da função.

### O princípio: 3 pontos definem uma parábola

Em geometria, dois pontos definem uma reta. Três pontos (não colineares) definem exatamente uma parábola. Simpson usa esse fato: **pega 3 pontos consecutivos e traça a parábola que passa por todos os três**.

Por isso Simpson trabalha com **pares de intervalos** — precisa de 3 pontos para cada parábola:

```
Parábola 1:  t_0 ─── t_1 ─── t_2   (usa 06:00, 07:00, 08:00)
Parábola 2:  t_2 ─── t_3 ─── t_4   (usa 08:00, 09:00, 10:00)
Parábola 3:  t_4 ─── t_5 ─── t_6   (usa 10:00, 11:00, 12:00)
...
```

Os pontos de junção (08:00, 10:00, 12:00...) pertencem às duas parábolas adjacentes.

---

### A fórmula de uma parábola: de onde vem o 1, 4, 1?

Dados 3 pontos igualmente espaçados com espaçamento $h$:

$$a = P(t_0), \quad b = P(t_1), \quad c = P(t_2)$$

A área sob a parábola que passa por esses 3 pontos é:

$$A = \frac{h}{3} \cdot (a + 4b + c)$$

**Por que o centro $b$ recebe peso 4 e não peso 2 (como no Trapézio)?**

Pense assim: no Trapézio, o ponto central não existe — você só conecta os dois extremos com uma reta. Em Simpson, o ponto central define **onde a curva curva**. Se $b$ for maior do que a média de $a$ e $c$, a parábola vai "estufar" para cima, adicionando área extra. Se for menor, a parábola "afunda".

O fator 4 vem da integração algébrica da parábola — matematicamente, quando você integra $P(t) = At^2 + Bt + C$ entre $t_0$ e $t_2$, o ponto central influencia a integral 4 vezes mais do que cada extremo (porque ele determina o coeficiente quadrático $A$ que controla a curvatura).

**Verificação numérica com os dados reais** — Triplet 1: 06:00, 07:00, 08:00:

$$a = 65{,}96 \text{ kW}, \quad b = 100{,}00 \text{ kW}, \quad c = 145{,}94 \text{ kW}, \quad h = 1 \text{ h}$$

$$A_{parabola} = \frac{1}{3} \cdot (65{,}96 + 4 \times 100{,}00 + 145{,}94) = \frac{1}{3} \cdot (65{,}96 + 400{,}00 + 145{,}94) = \frac{611{,}90}{3} = 203{,}97 \text{ kWh}$$

Compare com o que o **Trapézio** daria para os mesmos 2 intervalos:

$$\text{Trap. 06–07} = \frac{65{,}96 + 100{,}00}{2} \times 1 = 82{,}98 \text{ kWh}$$

$$\text{Trap. 07–08} = \frac{100{,}00 + 145{,}94}{2} \times 1 = 122{,}97 \text{ kWh}$$

$$\text{Total Trapézio} = 82{,}98 + 122{,}97 = 205{,}95 \text{ kWh}$$

Diferença: Simpson dá 203,97 kWh, Trapézio dá 205,95 kWh — uma diferença de 1,98 kWh nesse trecho de 2 horas. Isso porque a curva entre 06:00 e 08:00 é côncava para cima (aceleração da manhã), e a parábola captura essa curvatura melhor do que a reta.

---

### Como construir o padrão 1, 4, 2, 4, 2, ..., 4, 1

Agora vamos encadear todas as parábolas. Com 13 pontos (12 intervalos), temos **6 parábolas**:

**Parábola 1** cobre $t_0, t_1, t_2$:
$$A_1 = \frac{h}{3}(1 \cdot P_0 + 4 \cdot P_1 + 1 \cdot P_2)$$

**Parábola 2** cobre $t_2, t_3, t_4$:
$$A_2 = \frac{h}{3}(1 \cdot P_2 + 4 \cdot P_3 + 1 \cdot P_4)$$

Somando $A_1 + A_2$:
$$A_1 + A_2 = \frac{h}{3}(P_0 + 4P_1 + \underbrace{P_2 + P_2}_{= 2P_2} + 4P_3 + P_4)$$

$P_2$ aparece duas vezes — uma como extremidade direita da Parábola 1, outra como extremidade esquerda da Parábola 2. Por isso ele fica com coeficiente **2**.

Continuando para todas as 6 parábolas, o padrão que emerge é:

$$E \approx \frac{h}{3} \Bigl[ \underbrace{1}_{P_0} \cdot P_0 + \underbrace{4}_{centro} \cdot P_1 + \underbrace{2}_{junção} \cdot P_2 + \underbrace{4}_{centro} \cdot P_3 + \underbrace{2}_{junção} \cdot P_4 + \ldots + \underbrace{4}_{centro} \cdot P_{11} + \underbrace{1}_{P_{12}} \cdot P_{12} \Bigr]$$

Resumindo a lógica dos coeficientes:
- **1** → extremidades absolutas (só aparecem em uma parábola)
- **4** → centros de parábola (ímpares: $t_1, t_3, t_5, \ldots$) — definem a curvatura de cada arco
- **2** → junções entre parábolas (pares internos: $t_2, t_4, t_6, \ldots$) — aparecem em duas parábolas

---

### Exemplo completo com os 13 pontos reais

**Dados — Inversor 01, 01/01/2025, Δt = 1 hora:**

| $i$ | Hora | $P_i$ (kW) | Coef. | $\text{Coef.} \times P_i$ |
|-----|------|-----------|-------|--------------------------|
| 0 | 06:00 | 65,96 | **1** | 65,96 |
| 1 | 07:00 | 100,00 | **4** | 400,00 |
| 2 | 08:00 | 145,94 | **2** | 291,88 |
| 3 | 09:00 | 197,14 | **4** | 788,56 |
| 4 | 10:00 | 245,05 | **2** | 490,10 |
| 5 | 11:00 | 252,98 | **4** | 1011,92 |
| 6 | 12:00 | 252,97 | **2** | 505,94 |
| 7 | 13:00 | 253,04 | **4** | 1012,16 |
| 8 | 14:00 | 234,25 | **2** | 468,50 |
| 9 | 15:00 | 187,41 | **4** | 749,64 |
| 10 | 16:00 | 147,59 | **2** | 295,18 |
| 11 | 17:00 | 98,46 | **4** | 393,84 |
| 12 | 18:00 | 64,84 | **1** | 64,84 |
| | | | **Soma** | **6538,52** |

$$E \approx \frac{1}{3} \times 6538{,}52 = \mathbf{2179{,}51 \text{ kWh}}$$

O dashboard mostra **2179,53 kWh** — a diferença de 0,02 é apenas arredondamento.

---

### As 6 parábolas individualmente

Cada triplet é uma parábola separada. Calculando a área de cada uma:

| Parábola | Intervalo | $a$ | $b$ | $c$ | $a + 4b + c$ | Área (÷3) |
|----------|-----------|-----|-----|-----|-------------|-----------|
| 1 | 06–07–08 | 65,96 | 100,00 | 145,94 | 611,90 | **203,97 kWh** |
| 2 | 08–09–10 | 145,94 | 197,14 | 245,05 | 1179,55 | **393,18 kWh** |
| 3 | 10–11–12 | 245,05 | 252,98 | 252,97 | 1509,94 | **503,31 kWh** |
| 4 | 12–13–14 | 252,97 | 253,04 | 234,25 | 1499,38 | **499,79 kWh** |
| 5 | 14–15–16 | 234,25 | 187,41 | 147,59 | 1131,48 | **377,16 kWh** |
| 6 | 16–17–18 | 147,59 | 98,46 | 64,84 | 606,27 | **202,09 kWh** |
| | | | | **Total** | | **2179,51 kWh** |

Observe a Parábola 3 (10:00–11:00–12:00): o centro $b = 252{,}98$ é praticamente igual ao extremo direito $c = 252{,}97$ — o inversor estava saturado, a curva é quase flat. A parábola "sente" isso e quase não curva. O Trapézio nesse trecho daria resultado muito similar.

---

### O que o gráfico mostra

![[lab_simpson_60min.png]]

Com Δt = 60 min: **2179,53 kWh** — erro de −42,62 kWh (−1,9% vs referência).

O que observar:
- A curva **roxa** conecta os 13 pontos com arcos suaves — cada arco é uma parábola cobrindo 2 horas
- Compare com o Trapézio: a curva roxa tem "barriga" levemente diferente em alguns trechos (principalmente 06–08 e 16–18, onde a curvatura é maior)
- No trecho do clipping (10:00–14:00), as duas curvas são quase idênticas — os 4 pontos têm valores muito próximos (245–253 kW), então tanto reta quanto parábola ficam parecidas
- A grande vantagem do Simpson aparece quando o Δt é grande — ele mantém precisão mesmo com poucos pontos

---

### Por que Simpson é mais preciso que Trapézio: o teste definitivo

O Trapézio é **exato para funções lineares** (se a curva for uma reta, não erra nada).

Simpson é **exato para funções polinomiais até grau 3** (cúbicas). Isso parece surpreendente — você usa uma parábola (grau 2) mas captura funções de grau 3 sem erro. Isso acontece porque os erros de grau 3 se cancelam simetricamente no par de intervalos.

Na prática, isso significa: para a curva senoidal suave da produção solar, Simpson erra muito menos do que Trapézio quando o intervalo é grande. A taxa de queda do erro ao reduzir Δt é:

- Trapézio: se dividir Δt por 2, o erro cai por **4** ($\propto \Delta t^2$)
- Simpson: se dividir Δt por 2, o erro cai por **16** ($\propto \Delta t^4$)

### E se o número de intervalos for ímpar?

Simpson puro exige **número par de intervalos** (para poder formar os pares). Com 13 pontos → 12 intervalos → par → funciona perfeitamente aqui.

Se tivéssemos 14 pontos → 13 intervalos → ímpar → o código aplica Simpson nos primeiros 12 intervalos e o **Trapézio no último intervalo** restante, garantindo que nenhum ponto seja desperdiçado.

---

## 5. O que acontece quando Δt diminui

### Trapézio: de 60 min para 5 min

![[lab_trapezio_5min.png]]

Com Δt = 5 min (151 pontos): **2222,14 kWh** — "Resolução Máxima", sem delta calculado.

Os 151 trapézios são tão finos que a área preenchida é visualmente idêntica à curva real. Isso demonstra geometricamente o teorema central da integração numérica:

$$\lim_{\Delta t \to 0} \sum_{i=0}^{N-1} \frac{P(t_i) + P(t_{i+1})}{2} \cdot \Delta t = \int_{t_{inicio}}^{t_{fim}} P(t)\, dt$$

### Riemann Esquerda: de 60 min para 5 min

![[lab_riemann_esquerda_5min.png]]

Com Δt = 5 min: **2222,77 kWh** — também converge para a referência. Os degraus ficam tão pequenos que o efeito de "atraso" da Esquerda se torna imperceptível.

---

## 6. Comparativo com dados reais — 01/01/2025

| Método | Δt | E. Gerada (kWh) | Erro vs ref. |
|---|---|---|---|
| Riemann Esquerda | 60 min | 2180,81 | −41,34 (−1,9%) |
| Riemann Direita | 60 min | 2179,68 | −42,46 (−1,9%) |
| Trapézios | 60 min | 2180,24 | −41,90 (−1,9%) |
| Simpson (1/3) | 60 min | 2179,53 | −42,62 (−1,9%) |
| Trapézios | 5 min | **2222,14** | referência |

> A 60 min todos os métodos têm erro de ~1,9% porque o principal limitante não é o método em si, mas a **resolução da amostragem** — uma hora é um intervalo largo demais para uma curva que varia ~30 kW por hora. A distinção real entre métodos aparece na Tabela de Erros (seção abaixo do gráfico no Lab), que mostra os erros lado a lado para o Δt selecionado.

---

## 7. Onde isso aparece no código

No código, a ideia matemática aparece quase literalmente.

### Regra dos Trapézios

Arquivo de referência: `src/calculos/integracao.py`

```python
def integrar_trapezio(valores, dx):
    y = np.array(valores, dtype=float)
    soma = y[0] + 2.0 * np.sum(y[1:-1]) + y[-1]
    return float((dx / 2.0) * soma)
```

Tradução matemática:

$$E \approx \frac{\Delta t}{2}[P_0 + 2P_1 + 2P_2 + \ldots + 2P_{N-1} + P_N]$$

O código faz exatamente isso:

| Código | Significado matemático |
|---|---|
| `y[0]` | primeiro ponto, coeficiente 1 |
| `2.0 * np.sum(y[1:-1])` | todos os pontos internos, coeficiente 2 |
| `y[-1]` | último ponto, coeficiente 1 |
| `(dx / 2.0) * soma` | multiplica pela largura $\Delta t$ e pela fórmula do trapézio |

### Clipping ponto a ponto

Arquivo de referência: `src/calculos/clipping.py`

```python
dados['irradiancia_excedente'] = (
    dados['irradiance'] - dados['irradiancia_ref_saturacao']
).clip(lower=0)

dados['potencia_perdida'] = np.where(
    dados['clipping_valido'],
    dados['irradiancia_excedente'] * dados['coef_angular'],
    0.0
)

tempo_horas = INTERVALO_DADOS_MINUTOS / 60.0
dados['energia_perdida_kwh'] = dados['potencia_perdida'] * tempo_horas
```

Tradução matemática:

$$G_{excedente}(t_i)=\max(0,\;G(t_i)-G_{ref})$$

$$P_{perdida}(t_i)=G_{excedente}(t_i)\cdot k$$

$$E_{clip}\approx\sum_i P_{perdida}(t_i)\Delta t$$

> Fala curta: "O código não está fazendo mágica. Ele só transforma a integral em uma soma ponto a ponto."

---

## 8. Perguntas que podem aparecer

### Por que usar integração numérica se já temos dados?

Porque os dados são pontos de potência. Energia não é o ponto em si; energia é o acúmulo desses pontos ao longo do tempo. A integração numérica é o processo de transformar a série de potências em energia.

### Por que o resultado é kWh?

Porque cada fatia faz:

$$\text{kW} \times \text{h} = \text{kWh}$$

Se esquecer isso, basta olhar para os eixos do gráfico: eixo vertical em kW e eixo horizontal em horas.

### Por que o Trapézio é uma boa referência?

Porque os dados chegam em alta resolução, de 5 em 5 minutos. Com intervalos pequenos, a reta entre dois pontos consecutivos fica muito próxima da curva real.

### Simpson é sempre melhor?

Não necessariamente. Simpson é muito bom para curvas suaves, mas exige pares de intervalos e pode não ser ideal em curvas com quebras bruscas, ruído ou descontinuidades. Para telemetria real, o Trapézio costuma ser robusto e simples.

### Por que os métodos com Δt = 60 min ficaram todos parecidos?

Porque o principal erro nessa comparação é a perda de resolução. Uma hora é um intervalo grande demais para uma curva solar que muda rápido de manhã e no fim da tarde. O método importa, mas a qualidade da amostragem também importa muito.

### Onde exatamente entra o Cálculo 1?

Entra na ideia de integral definida:

$$\int_{a}^{b} f(x)\,dx$$

No projeto, a função é potência ao longo do tempo:

$$\int_{t_{inicio}}^{t_{fim}} P(t)\,dt$$

E como não temos a fórmula contínua de $P(t)$, aproximamos por somas.

---

## 9. Resumo intuitivo

| Método | O que faz entre dois pontos | Quando erra |
|---|---|---|
| Riemann Esquerda | Congela o valor do ponto esquerdo | Sempre que a função muda de valor no intervalo |
| Riemann Direita | Congela o valor do ponto direito | Sempre que a função muda de valor no intervalo |
| Trapézios | Traça uma reta entre os dois pontos | Quando a curva tem curvatura (côncava/convexa) |
| Simpson | Traça uma parábola por 3 pontos | Quando a curva tem variações de ordem 3+ |

A taxa com que o erro diminui ao reduzir Δt:

| Método | Ordem do erro |
|---|---|
| Riemann | $O(\Delta t)$ — erro cai linearmente |
| Trapézios | $O(\Delta t^2)$ — erro cai quadraticamente |
| Simpson | $O(\Delta t^4)$ — erro cai à 4ª potência |

Ou seja: se você reduzir Δt pela metade, o erro de Riemann cai 2×, o de Trapézio cai 4×, e o de Simpson cai **16×**.
