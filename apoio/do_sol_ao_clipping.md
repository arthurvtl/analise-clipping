# Do Sol ao Clipping — Variáveis e Processo

> Contexto: estagio em empresa de energia solar, area de dados. A demanda era calcular as perdas por **clipping** nas usinas fotovoltaicas.

---

## 1. O Sol manda energia → Irradiância

O sol emite energia medida como **irradiância solar** — unidade **W/m²** (Watts por metro quadrado). Um sensor chamado **piranômetro**, instalado na usina, registra esse valor a cada 5 minutos.

- Dia nublado: ~200 W/m²
- Pico solar (meio-dia limpo): ~1000 W/m²

**Variável:** `irradiance` → **W/m²**

---

## 2. Os Painéis captam e os Inversores convertem

Os painéis captam a irradiância e geram energia elétrica em **Corrente Contínua (CC)**. Essa energia passa pelos **inversores**, que convertem para **Corrente Alternada (CA)** — o formato da rede elétrica.

A saída do inversor é registrada como **potência ativa**:

**Variável:** `active_power` → **kW**

Cada inversor tem um teto físico — a **potência nominal máxima**:

| Parâmetro            | Valor                           |
| -------------------- | ------------------------------- |
| Potência Nominal     | **253 kW**                      |
| Limiar de Saturação  | **249,2 kW** (98,5% da nominal) |
| Intervalo de medição | **5 minutos**                   |

> **Por que 249,2 kW e não 253 kW?** Na prática, inversores sofrem pequenas variações por ruído elétrico, temperatura e tolerância dos sensores — nunca sustentam exatamente o valor nominal de forma estável. Usar 98,5% da nominal como limiar evita que um pico momentâneo seja confundido com saturação real. A perda começa quando a irradiância seria capaz de gerar **acima** desse limiar, mas o inversor trava a saída no teto.

---

## 3. Da Potência para a Energia

Potência (`kW`) e energia (`kWh`) são coisas diferentes:

- **Potência** é uma taxa instantânea — quanto está sendo gerado *agora*
- **Energia** é o acúmulo dessa potência ao longo do tempo

Para uma potência constante seria simples:

$$E = P \times \Delta t$$

Mas a potência muda o tempo todo ao longo do dia. Para cobrir o dia inteiro, a energia é a **soma contínua** de infinitas fatias infinitesimais de tempo:

$$E = \int_{t_1}^{t_2} P(t)\, dt$$

Geometricamente: a energia é a **área sob a curva** de potência no gráfico. Eixo X = tempo (h), eixo Y = potência (kW), área resultante = kW · h = **kWh**.

### Na prática: integração numérica

Os dados chegam discretos — uma leitura a cada **Δt = 5 min = 5/60 h ≈ 0,0833 h**. Não existe curva contínua, só pontos. Então aproximamos a área com a **Regra dos Trapézios**:

$$E \approx \frac{\Delta t}{2} \cdot \sum_{i=0}^{N-1} \left(P_i + P_{i+1}\right)$$

O que essa fórmula diz: para cada par de leituras consecutivas, calcula a área do trapézio formado entre elas e soma tudo.

**Exemplo com 3 leituras:**

| Horário | Potência |
|---------|----------|
| 10:00   | 200 kW   |
| 10:05   | 240 kW   |
| 10:10   | 250 kW   |

Dois trapézios:
- Entre 10:00 e 10:05: $\frac{5/60}{2} \times (200 + 240) = 0{,}0417 \times 440 = 18{,}33 \text{ kWh}$
- Entre 10:05 e 10:10: $\frac{5/60}{2} \times (240 + 250) = 0{,}0417 \times 490 = 20{,}42 \text{ kWh}$

$$E_{total} \approx 18{,}33 + 20{,}42 = 38{,}75 \text{ kWh}$$

---

## 4. O Clipping

No pico solar, a irradiância pode subir ao ponto em que os painéis conseguiriam gerar mais do que o teto do inversor. Quando isso acontece, o inversor **corta a saída no limite de 253 kW** — esse corte é o **clipping**.

```
Potência                Curva teórica (sem limite)
(kW)                   /‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾‾\
          ─────────────  ░░░░ CLIPPING ░░░░░  ─────────────
                        |___________________|
                         Curva real (platô)
                        ──────────────────────────> tempo
```

A **área hachurada** é a energia que a usina deixou de gerar.

### Passo 1 — A relação linear entre irradiância e potência

Abaixo do limite de saturação, potência e irradiância são proporcionais:

$$P(t) = k \cdot G(t)$$

Onde $k$ é o coeficiente angular do inversor — quantos kW ele gera por W/m² de irradiância.

Para encontrar $k$, usamos o ponto exato de saturação: quando $G = G_{ref}$ (a régua), o inversor atinge exatamente $P_{nominal}$:

$$P_{nominal} = k \cdot G_{ref}$$

Isolando $k$:

$$k = \frac{P_{nominal}}{G_{ref}}$$

**Com números reais** (régua calculada = 925 W/m²):

$$k = \frac{253 \text{ kW}}{925 \text{ W/m}^2} = 0{,}2735 \text{ kW/(W/m}^2\text{)}$$

Isso significa: para cada 1 W/m² a mais de irradiância, o inversor poderia gerar 0,2735 kW a mais — se não tivesse teto.

### Passo 2 — Potência teórica vs. potência real

Com esse $k$, calcula-se o que o inversor **geraria sem limite** em qualquer instante:

$$P_{teorica}(t) = k \cdot G(t) = \frac{P_{nominal}}{G_{ref}} \cdot G(t)$$

**Exemplo:** em um instante com $G = 1000 \text{ W/m}^2$:

$$P_{teorica} = 0{,}2735 \times 1000 = 273{,}5 \text{ kW}$$

Mas o inversor está limitado a 253 kW. A potência que ele **não consegue entregar** nesse instante é:

$$P_{perdida} = P_{teorica} - P_{nominal} = 273{,}5 - 253 = 20{,}5 \text{ kW}$$

O $\max(0, \ldots)$ na fórmula garante que quando a irradiância está abaixo da régua (sem clipping), a perda é zero — não negativa:

$$P_{perdida}(t) = \max\!\left(0,\; \frac{P_{nominal}}{G_{ref}} \cdot G(t) - P_{nominal}\right)$$

### Passo 3 — Energia perdida naquele instante

Cada leitura representa 5 minutos. Converter potência em energia para esse intervalo:

$$E_{perdida} = P_{perdida} \times \Delta t = 20{,}5 \text{ kW} \times \frac{5}{60} \text{ h} = 20{,}5 \times 0{,}0833 = 1{,}71 \text{ kWh}$$

### Passo 4 — Energia total perdida no dia

Repete esse cálculo para todos os timestamps e soma — que é exatamente a integral:

$$E_{clipping} = \int_{t_{inicio}}^{t_{fim}} P_{perdida}(t)\, dt \approx \sum_{i=0}^{N-1} P_{perdida}(t_i) \cdot \Delta t$$

---

## 5. A Régua — de onde vem o $G_{ref}$?

A régua ($G_{ref}$) é a irradiância a partir da qual o inversor começa a saturar. Ela é o eixo central de todo o cálculo de clipping — se a régua estiver errada, tudo que vem depois fica errado também.

A régua **não vem do manual do fabricante**. Ela é calculada empiricamente, a partir dos dados reais de operação da usina.

---

### 5.1 — Por que não usar o valor do manual?

O manual diz que o inversor tem capacidade nominal de 253 kW. Mas isso não responde: *com quanto sol ele começa a saturar?*

Essa resposta depende de fatores específicos de cada instalação:
- A eficiência real dos painéis (que degrada com o tempo e com a temperatura)
- O cabeamento e as perdas elétrica do string ao inversor
- A orientação e o sombreamento local dos painéis

Dois inversores idênticos do mesmo fabricante, instalados em locais diferentes da mesma usina, podem ter réguas levemente diferentes. Por isso a régua precisa ser **medida, não assumida**.

---

### 5.2 — O algoritmo de cálculo

O processo usa os próprios dados de telemetria para "pegar o inversor no ato" de saturar:

**Etapa 1 — Varrer o histórico dia a dia**

Para cada dia e cada inversor, percorre-se a série temporal do `active_power` em ordem cronológica.

**Etapa 2 — Confirmar saturação real (3 pontos consecutivos)**

Cada leitura ocorre a cada 5 minutos. Uma única leitura alta pode ser ruído — oscilação elétrica momentânea, pico transitório, falha de sensor.

Exige-se que **3 leituras consecutivas** fiquem ≥ 249,2 kW. Isso equivale a 15 minutos estáveis no teto — confirmação de regime real de saturação.

```
active_power ao longo do dia:
...  210  230  248  251  252  250  251  249  230  ...
                     ↑    ↑    ↑
              3 consecutivos ≥ 249,2 kW
              → SATURAÇÃO REAL confirmada
              → registra irradiance[i] como candidato à régua
```

> Se a chance de um pico ser ruído é $p$, a chance de 3 consecutivos serem todos ruído é $p^3$ — significativamente menor.

**Etapa 3 — Coletar os candidatos ao longo de vários dias**

Ao fim de 30 dias, por exemplo, temos até 30 valores de irradiância candidatos para aquele inversor:

| Dia | Irradiância na saturação (W/m²) |
|-----|---------------------------------|
| 01/03 | 920 |
| 02/03 | 935 |
| 03/03 | 910 |
| 04/03 | 950 |
| 05/03 | 925 |
| ... | ... |

**Etapa 4 — Remover outliers pelo IQR**

Antes de calcular a régua, remove-se valores anômalos. A ferramenta usada é o **Intervalo Interquartil (IQR)**.

**O que são quartis?**

Imagine que você tem os candidatos à régua de 30 dias ordenados do menor para o maior. Os **quartis** dividem essa lista em 4 partes iguais de 25%:

```
|---25%---|---25%---|---25%---|---25%---|
↑         ↑                   ↑
mín       Q1        Q2        Q3       máx
         (25%)    (mediana)  (75%)
```

- **Q1 (1º quartil):** o valor que separa os 25% menores do restante
- **Q2 (2º quartil):** a mediana — separa os 50% menores dos 50% maiores
- **Q3 (3º quartil):** o valor que separa os 75% menores do restante

O **IQR** é simplesmente a distância entre Q3 e Q1 — o tamanho do "miolo" central:

$$IQR = Q_3 - Q_1$$

**Exemplo com os 5 valores:** $[910,\ 920,\ 925,\ 935,\ 950]$

- $Q_1 = 920$ (valor na posição 25% da lista)
- $Q_3 = 935$ (valor na posição 75% da lista)
- $IQR = 935 - 920 = 15$

**Por que o IQR e não o desvio padrão?**

O desvio padrão usa a média — e a média já é sensível a outliers. O IQR usa apenas os quartis, que são posicionais, e por isso é robusto: um valor extremo no fim da lista não move Q1 nem Q3.

**Calculando os limites de corte**

A regra padrão (Tukey, 1977) define os limites como 1,5× o IQR além de cada quartil:

$$\text{Limite inferior} = Q_1 - 1{,}5 \times IQR = 920 - 1{,}5 \times 15 = 897{,}5 \text{ W/m}^2$$

$$\text{Limite superior} = Q_3 + 1{,}5 \times IQR = 935 + 1{,}5 \times 15 = 957{,}5 \text{ W/m}^2$$

Qualquer valor fora de $[897{,}5\ ;\ 957{,}5]$ é descartado.

**Mas por que remover? O que acontece se deixar o 1100 dentro?**

Suponha que em vez de 5 dias limpos, temos 5 dias onde um deles teve problema no sensor e registrou 1100 W/m² no momento da saturação. Nossa lista seria:

$$[910,\ 920,\ 925,\ 935,\ 1100]$$

O IQR detecta que 1100 está fora do limite superior (957,5) e o descarta. A lista fica:

$$[910,\ 920,\ 925,\ 935] \quad \Rightarrow \quad G_{ref} = \frac{920 + 925}{2} = 922{,}5 \text{ W/m}^2$$

**Agora veja o que aconteceria se não descartássemos:**

Com o 1100 dentro, a mediana da lista $[910,\ 920,\ 925,\ 935,\ 1100]$ seria:

$$G_{ref\ (com\ 1100)} = 925 \text{ W/m}^2$$

Ok, nesse caso a mediana não mudou muito — porque a mediana é robusta por natureza. Mas o problema real aparece quando temos **mais dias com problema**. Imagine 10 dias, sendo 3 com leituras ruins:

| Dia | Irradiância (W/m²) | Status |
|-----|--------------------|--------|
| 01  | 918 | OK |
| 02  | 922 | OK |
| 03  | 928 | OK |
| 04  | 931 | OK |
| 05  | 925 | OK |
| 06  | 926 | OK |
| 07  | 934 | OK |
| 08  | 1085 | **sensor com pico** |
| 09  | 1092 | **sensor com pico** |
| 10  | 1078 | **sensor com pico** |

Sem o IQR, a mediana de $[918,\ 922,\ 925,\ 926,\ 928,\ 931,\ 934,\ 1078,\ 1085,\ 1092]$ seria:

$$G_{ref\ sem\ IQR} = \frac{928 + 931}{2} = 929{,}5 \text{ W/m}^2$$

Com o IQR, os três valores acima de ~970 são removidos, e a mediana dos 7 restantes:

$$G_{ref\ com\ IQR} = 926 \text{ W/m}^2$$

**Impacto no cálculo de clipping:**

Usando $P_{nominal} = 253$ kW e um instante com $G = 980$ W/m²:

Com régua errada (929,5): $\quad k = \frac{253}{929{,}5} = 0{,}2722$ → $P_{teorica} = 0{,}2722 \times 980 = 266{,}8$ kW → $P_{perdida} = 266{,}8 - 253 = 13{,}8$ kW

Com régua correta (926): $\quad k = \frac{253}{926} = 0{,}2731$ → $P_{teorica} = 0{,}2731 \times 980 = 267{,}6$ kW → $P_{perdida} = 267{,}6 - 253 = 14{,}6$ kW

Uma diferença de ~0,8 kW **em cada ponto do dia**. Multiplicado por centenas de pontos, por 10 inversores, por 30 dias — a distorção acumulada no relatório mensal de clipping seria significativa. Por isso o IQR existe: é uma camada de proteção antes de qualquer cálculo.

**Etapa 5 — Calcular a mediana**

Com os valores filtrados e ordenados, a régua final é a **mediana**:

$$G_{ref} = \text{mediana}\left(\{G_{sat,1},\ G_{sat,2},\ \ldots,\ G_{sat,n}\}\right)$$

Com os 5 valores do exemplo acima ordenados: $[910,\ 920,\ 925,\ 935,\ 950]$

$$G_{ref} = 925 \text{ W/m}^2 \quad \text{(valor central, n=5)}$$

---

### 5.3 — Por que mediana e não média?

A média seria:

$$\bar{G} = \frac{910 + 920 + 925 + 935 + 950}{5} = 928 \text{ W/m}^2$$

Próxima, mas sensível a outliers. Se em um dia atípico a irradiância registrada for 1100 W/m² (sensor com pico):

$$\bar{G}_{com\ outlier} = \frac{910 + 920 + 925 + 935 + 1100}{5} = 958 \text{ W/m}^2 \quad \text{(erro de +30 W/m²)}$$

$$G_{ref\ mediana} = 925 \text{ W/m}^2 \quad \text{(inalterada)}$$

Um erro de 30 W/m² na régua se propaga para todos os cálculos de clipping do período inteiro. A mediana isola esse problema.

---

### 5.4 — Da régua do inversor à régua do Skid

Cada inversor tem sua própria régua calculada individualmente. Mas no cálculo de clipping, a unidade de referência é o **Skid** (grupo de inversores que compartilham a mesma infraestrutura de painéis).

Para cada Skid, calcula-se a **mediana das réguas dos inversores que o compõem**:

$$G_{ref,skid} = \text{mediana}\!\left(\{G_{ref,inv_1},\ G_{ref,inv_2},\ G_{ref,inv_3}\}\right)$$

**Por que mediana de novo?** Um único inversor defeituoso com régua distorcida não contamina o Skid inteiro.

**Variável final:** `irradiancia_ref_skid` → **W/m²** — esse é o $G_{ref}$ que entra em todas as fórmulas de clipping.

---

## 6. Resumo das Variáveis

| Variável | Unidade | Descrição |
|---|---|---|
| `irradiance` | W/m² | Irradiância registrada pelo piranômetro |
| `active_power` | kW | Potência ativa saindo do inversor |
| `irradiancia_ref_skid` | W/m² | Régua de saturação do grupo de inversores |
| `potencia_perdida` | kW | Potência perdida por clipping em cada instante |
| `energia_gerada` | kWh | Integral da potência ativa no período |
| `energia_perdida` | kWh | Integral da potência perdida no período |

---

> **Conclusão:** o cálculo do clipping é, essencialmente, calcular a **área vermelha** do gráfico — o que matematicamente é uma integral definida.
