# Roteiro da Apresentação — Clipping Solar & Integral Definida

> **Slides:** `IFES/CALC 1/Integral/apresentacao/index.html`
> **Dashboard:** `http://localhost:8080/sistema_web/` (rodar antes da aula)
> **Obsidian:** deixar aberto na nota [[Métodos de Integração Numérica]] para destrinchar as fórmulas ao vivo
> **Tempo estimado:** 18–22 minutos

---

## Antes de começar

- Abrir o terminal na pasta `IFES/CALC 1/Integral/` e rodar: `python3 -m http.server 8080`
- Deixar os slides e o dashboard já carregados em abas do navegador
- Deixar o Obsidian aberto no vault em segundo plano

---

## Slide 1 — Título

**O que mostrar:** slide de abertura com o título.

**O que dizer:**
> "Vou apresentar um problema real que surgiu durante meu estágio em uma empresa de energia solar. O objetivo é mostrar como a Integral Definida — que estamos estudando em Cálculo 1 — está sendo usada em software profissional para calcular energia perdida em usinas fotovoltaicas."

**Ponto-chave:** não é exercício de livro, é um sistema que roda em produção.

---

## Slide 2 — Contexto

**O que mostrar:** cartões de contexto (estágio + conexão com Cálculo 1).

**O que dizer:**
> "No estágio, a demanda era calcular o *clipping* — um fenômeno onde o inversor solar perde energia porque o sol gera mais do que ele consegue converter. A pergunta era: quanta energia estamos perdendo? E a resposta, como veremos, é uma integral."

**Ponto-chave:** o problema veio primeiro, a matemática veio depois como solução.

---

## Slide 3 — Irradiância

**O que mostrar:** slide com a variável `irradiance` e os valores típicos.

**O que dizer:**
> "Tudo começa com o sol. A energia solar chega à superfície medida em W/m² — watts por metro quadrado. Um sensor chamado piranômetro faz essa leitura a cada 5 minutos e grava no banco de dados. No dia 01/01/2025, o sensor registrou 1004,79 W/m² às 12:00 — valor bem próximo do pico teórico de 1000 W/m²."

**Ponto-chave:** apresentar W/m² como a unidade de *taxa de energia por área*, assim como kW é *taxa de potência*.

---

## Slide 4 — Inversores e active_power

**O que mostrar:** diagrama de fluxo e a variável `active_power`.

**O que dizer:**
> "Aqui eu quero mostrar o caminho físico da energia até virar dado. Primeiro temos a irradiância, `G(t)`, medida em W/m². No dia usado como exemplo, às 12:00 ela chegou a 1004,79 W/m². Essa radiação chega aos módulos, que geram corrente contínua. Os módulos são ligados em strings, que agrupam essa energia e levam até o inversor. O inversor converte corrente contínua em corrente alternada, registra a potência real como `active_power`, em kW, e envia isso para o sistema. Às 12:00, por exemplo, ele registrou 252,97 kW. O detalhe importante é que o inversor tem um teto físico de 253 kW. Então, se o sol permitir gerar acima disso, a curva real fica achatada e nasce o clipping."

**Ponto-chave:** neste slide aparecem os valores que entram na conta: `irradiance` em W/m², `active_power` em kW, intervalo de 5 minutos e teto de 253 kW.

---

## Slide 5 — Os dados / CSV

**O que mostrar:** tabela do CSV `dados_power.csv`.

**O que dizer:**
> "Esses são os dados com que trabalhamos. Cada linha é uma leitura de 5 minutos. As colunas mais importantes são três: `date_time` — quando aconteceu; `active_power` — o que o inversor entregou à rede; e `irradiance` — o quanto de sol havia naquele momento."

**Dica:** abrir o arquivo `dados/dados_power.csv` ao vivo no terminal ou numa planilha para mostrar que os dados são reais.

```
Mostrar: dados/dados_power.csv
Colunas relevantes: date_time | active_power | irradiance
Linha ~4321: 2025-01-01 12:00:00 | 252.97 | 1004.79
```

**Ponto-chave:** só 3 colunas importam para o cálculo do clipping.

---

## Slide 6 — O Clipping

**O que mostrar:** diagrama ASCII + números reais do dia 01/01.

**O que dizer:**
> "O clipping acontece quando a irradiância sobe tanto que os painéis conseguiriam gerar acima de 253 kW — mas o inversor trava. No gráfico, a curva real tem um *platô* no teto enquanto a curva teórica continuaria subindo. A área entre elas — a área vermelha — é a energia que a usina deixou de faturar. No dia 01/01, o Inversor 01 perdeu 43,25 kWh só de clipping."

**Ponto-chave:** a pergunta agora é matemática — como calcular essa área?

---

## Slide 7 — Energia = Integral

**O que mostrar:** as duas contas onde a integral entra: energia gerada e energia perdida por clipping.

**O que dizer:**
> "Aqui é onde a integral entra de forma direta. Primeiro, para calcular a energia gerada: energia é potência acumulada no tempo, então integramos a curva real `active_power`. Segundo, para calcular o clipping: em cada instante existe uma potência perdida, que é a diferença entre o que seria possível gerar e o teto do inversor. A energia perdida é a integral dessa potência perdida ao longo do dia. Como os sensores só dão pontos de 5 em 5 minutos, o software aproxima essas áreas numericamente."

**Ponto-chave:** a apresentação não precisa demonstrar toda a fórmula ainda; basta fixar que as duas métricas importantes são áreas no gráfico.

*Se houver interesse, abrir o Obsidian em [[Métodos de Integração Numérica]] e mostrar a seção introdutória.*

---

## Slide 8 — O código que calcula as áreas

**O que mostrar:** dois "prints" do código: cálculo de energia gerada e cálculo de clipping.

**O que dizer:**
> "Aqui eu queria mostrar que não é só uma explicação teórica. No código, a energia gerada aparece como soma de trapézios: os pontos internos entram com peso 2, e no fim tudo é multiplicado por Δt/2. Para o clipping, o código primeiro calcula a irradiância excedente, transforma isso em potência perdida e depois multiplica pelo intervalo de tempo. Ou seja: a integral virou uma soma operacional dentro do sistema."

**Ponto-chave:** o código implementa a mesma ideia geométrica: somar pequenas áreas.

---

## Slide 9 — Como a integral vira kWh no dia 01/01

**O que mostrar:** cálculo numérico da energia gerada e da energia perdida por clipping.

**O que dizer:**
> "No caso real do Inversor 01, usamos 151 pontos entre 06:00 e 18:30. Para a energia gerada, a regra dos trapézios aproxima a área sob a curva real e dá 2222,14 kWh. Para o clipping, cada instante acima da régua gera uma potência perdida. Às 12:00, por exemplo, o excedente foi 68,09 W/m², que vira 18,4 kW perdidos. Como a leitura representa 5 minutos, isso dá 1,53 kWh naquele ponto. Repetindo esse raciocínio para todos os pontos do dia, a perda total fica em 43,25 kWh."

**Ponto-chave:** a unidade prova a interpretação: kW multiplicado por hora vira kWh.

---

## Slide 10 — A Régua

**O que mostrar:** os 4 passos do cálculo + valores reais da régua.

**O que dizer:**
> "Para calcular a potência perdida precisamos saber a partir de qual irradiância o inversor satura — chamamos isso de régua. Ela não vem do manual: é calculada empiricamente. Varremos o histórico diário, identificamos os momentos em que o inversor esteve 15 minutos seguidos no teto, registramos a irradiância de cada um desses momentos, e calculamos a mediana ao longo de vários dias. Para o Inversor 01, a régua ficou em 936,7 W/m²."

**Ponto-chave:** régua errada → todos os cálculos de clipping ficam distorcidos.

*Se quiser aprofundar: abrir [[Do Sol ao Clipping]] seção 5 no Obsidian.*

---

## Slide 11 — Os 4 Métodos

**O que mostrar:** os 4 cards com forma geométrica + fórmula + ordem do erro.

**O que dizer:**
> "Com a régua calculada, precisamos integrar a curva de potência perdida. Temos 4 métodos. Riemann Esquerda e Direita usam retângulos — o erro é proporcional ao tamanho do intervalo. O Trapézio conecta os pontos com retas — o erro cai 4 vezes mais rápido ao reduzir o Δt. E Simpson usa parábolas por 3 pontos — o erro cai 16 vezes mais rápido. Com dados de 5 em 5 minutos, todos os métodos convergem. Mas se o sensor fosse mais lento, Simpson e Trapézio seriam muito superiores."

**Ponto-chave:** mostrar a tabela no rodapé — Riemann ≈ Trapézio ≈ Simpson a 60 min, todos com ~−1,9%.

---

## Slide 12 — Demo ao vivo

**O que fazer:** abrir o dashboard no navegador.

**Roteiro da demo:**
1. Abrir `http://localhost:8080/sistema_web/` → mostrar Aba "Lab de Cálculo 1"
2. Dia: 01/01/2025 | Inversor: 01
3. Selecionar **Soma de Riemann (Esquerda)**, Δt = 60 min
   - Mostrar os degraus largos, apontar onde subestima (manhã) e superestima (tarde)
4. Trocar para **Soma de Riemann (Direita)**
   - Mostrar que os degraus "viraram" — erro simétrico
5. Trocar para **Trapézios**, Δt = 60 min
   - Mostrar as retas inclinadas + paredes verticais
   - Mover o slider para **5 min** → mostrar convergência
6. Trocar para **Simpson**, Δt = 60 min
   - Apontar a curva roxa suave
7. Olhar a **Tabela de Erros** no rodapé da aba
   - Comparar os 4 métodos numericamente

**Ponto-chave:** a convergência visual quando Δt → 5 min é a demonstração geométrica do teorema da integral.

---

## Slide 13 — Conclusão

**O que mostrar:** os 3 cards de conclusão + os números reais centralizados.

**O que dizer:**
> "O clipping é um problema de calcular a área entre duas curvas — exatamente o que a integral definida faz. Os dados do sensor são discretos, então usamos integração numérica. E a escolha do método afeta a precisão: com 10 inversores e 135 mil pontos por mês, um método mais preciso significa um relatório mais confiável para a empresa. O Cálculo 1 não é abstrato — está rodando em software profissional agora mesmo."

---

## Perguntas esperadas

| Pergunta | Resposta curta |
|---|---|
| Por que 3 leituras para confirmar saturação? | Evita falsos positivos — ruído elétrico pode causar 1 leitura alta, mas raramente 3 consecutivas |
| Por que mediana e não média? | A mediana ignora outliers; um dia com sensor com pico não distorce o resultado |
| Simpson é sempre melhor? | Para curvas suaves sim. Para funções com descontinuidades, Trapézio pode ser mais estável |
| Por que Δt = 5 min e não menos? | Custo de infraestrutura — cada sensor envia dados por SCADA, frequência maior = mais banda |
| Esse sistema está em produção? | O modelo de cálculo sim. O dashboard foi desenvolvido como demonstração educacional com dados fictícios baseados no padrão real |

---

## Arquivos de apoio

| Arquivo | Usar quando |
|---|---|
| `dados/dados_power.csv` | Mostrar as variáveis — slide 5 |
| `dados/relacao_skid.csv` | Mostrar hierarquia inversor → skid (opcional) |
| `http://localhost:8080/sistema_web/` | Demo ao vivo — slide 10 |
| [[Do Sol ao Clipping]] | Aprofundar variáveis e régua |
| [[Métodos de Integração Numérica]] | Aprofundar fórmulas dos métodos |
