# Metodologia de Cálculo da Régua (Irradiância de Referência) Baseada em Saturação Real

## 1. Introdução

Este documento descreve detalhadamente o método para calcular a irradiância de referência (régua) usada no cálculo de clipping do sistema. A régua é um valor crítico que determina quando um inversor solar está operando em regime de saturação e, consequentemente, quando há perda de energia por clipping.

### 1.1. Objetivo do Método

O método tem como objetivo construir uma **régua robusta e física** baseada exclusivamente nos momentos reais em que o inversor atinge sua potência mínima de saturação (≥ 249,205 kW). Esta régua será usada para:

- Validar clipping
- Calcular irradiância excedente
- Estimar potência perdida
- Calcular energia perdida total

### 1.2. Princípios Fundamentais

O método é baseado em três princípios fundamentais:

1. **Fisicidade**: Usa apenas dados reais de saturação observada, não extrapolações ou modelos teóricos
2. **Robustez**: Resiste a variabilidade meteorológica, nuvens intermitentes, falhas de equipamento e dados ruidosos
3. **Simplicidade**: Algoritmo direto e observável, sem heurísticas complexas

---

## 2. Parâmetros Técnicos

Os seguintes parâmetros são utilizados no método (definidos em `config.py`):

| Parâmetro | Valor | Descrição |
|-----------|-------|-----------|
| `POTENCIA_NOMINAL` | 253 kW | Potência nominal do inversor |
| `POTENCIA_MINIMA` | 249.205 kW | Potência mínima de saturação (98.5% da nominal) |
| `PERCENTUAL_MINIMO` | 98.5% | Percentual mínimo para considerar saturação |
| `TOLERANCIA` | 0.15 kW | Tolerância para detecção de saturação |
| `MIN_VARIATION` | -0.15 kW | Variação mínima aceitável entre amostras |
| `MAX_VARIATION` | 0.15 kW | Variação máxima aceitável entre amostras |
| `INTERVALO_DADOS_MINUTOS` | 5 min | Intervalo entre medições |
| Limite mínimo irradiância | 600 W/m² | Valor mínimo para considerar dia com sol |

---

## 3. Fundamentação Física e Matemática

### 3.1. Conceito de Saturação Real

Quando um inversor solar atinge sua potência máxima, ele **satura**. Isso significa que, mesmo que a irradiância solar continue aumentando, a potência gerada permanece constante (limitada pela capacidade do inversor).

**Momento de saturação real**: Quando `active_power ≥ POTENCIA_MINIMA` (249.205 kW)

Matematicamente, podemos representar a relação entre potência e irradiância como:

```
P(irradiancia) = {
    k × irradiancia,     se irradiancia < irradiancia_ref
    POTENCIA_NOMINAL,    se irradiancia ≥ irradiancia_ref
}
```

Onde:
- `k` é o coeficiente angular (kW/(W/m²))
- `irradiancia_ref` é a régua (irradiância de referência)
- `POTENCIA_NOMINAL` é a potência máxima do inversor (253 kW)

### 3.2. Por Que Usar Saturação Real?

1. **Observável**: Podemos medir diretamente quando o inversor satura
2. **Físico**: Baseado em comportamento real do equipamento, não em modelos teóricos
3. **Robusto**: Não depende de regressões que podem falhar em dias com poucos dados
4. **Consistente**: Funciona mesmo em dias com nuvens intermitentes

### 3.3. Por Que Exigir 3 Pontos Consecutivos?

Para evitar **falsos positivos** causados por:
- Ruído momentâneo nos sensores
- Picos transitórios de potência
- Falhas de medição

Exigir 3 pontos consecutivos (15 minutos de estabilidade) garante que a saturação é **real e estável**.

**Justificativa matemática**: A probabilidade de 3 medições consecutivas serem falsos positivos devido a ruído é muito menor que a probabilidade de um único ponto ser falso positivo. Se assumirmos que cada medição tem uma probabilidade `p` de ser ruído, a probabilidade de 3 consecutivas serem ruído é `p³`, que é significativamente menor.

---

## 4. Algoritmo Passo a Passo

### 4.1. Filtragem Inicial por Ruído

**Objetivo**: Remover dados inválidos antes de analisar saturação.

**Processo Matemático**:

Para cada inversor e cada dia, calcular a variação de potência entre amostras consecutivas:

```
delta[i] = active_power[i] - active_power[i-1]
```

Descartar pontos onde:
- `delta[i] < MIN_VARIATION` ou `delta[i] > MAX_VARIATION`
- `active_power[i] < 0`
- `irradiance[i] < 0`

**Pseudocódigo**:

```
FUNÇÃO filtrar_ruido_inicial(df_dia):
    df_filtrado = df_dia.copy()
    
    PARA i DE 1 ATÉ len(df_dia) - 1:
        delta = df_dia['active_power'][i] - df_dia['active_power'][i-1]
        
        SE delta < MIN_VARIATION OU delta > MAX_VARIATION:
            REMOVER ponto i de df_filtrado
        SENÃO SE df_dia['active_power'][i] < 0:
            REMOVER ponto i de df_filtrado
        SENÃO SE df_dia['irradiance'][i] < 0:
            REMOVER ponto i de df_filtrado
    
    RETORNAR df_filtrado
```

**Resultado**: DataFrame filtrado com apenas dados válidos.

### 4.2. Identificação de Saturação Real

**Objetivo**: Encontrar o primeiro período do dia em que o inversor atinge saturação real.

**Processo Matemático**:

Para cada dia e cada inversor:
1. Percorrer registros sequencialmente (ordenados por `date_time`)
2. Quando `active_power[i] ≥ POTENCIA_MINIMA`, verificar os **3 pontos consecutivos seguintes**:
   - Se `active_power[i] ≥ POTENCIA_MINIMA` E
   - `active_power[i+1] ≥ POTENCIA_MINIMA` E
   - `active_power[i+2] ≥ POTENCIA_MINIMA`
   - Então: **saturação REAL confirmada**
3. Quando confirmado:
   - `irradiancia_saturacao_dia = irradiance[i]`
   - Registrar esse valor para o inversor naquele dia

**Pseudocódigo**:

```
FUNÇÃO identificar_saturacao_real_dia(df_dia):
    // Ordenar por tempo
    df_dia = df_dia.sort_values('date_time')
    
    // Procurar sequência de 3 pontos saturados
    PARA i DE 0 ATÉ len(df_dia) - 3:
        potencia_atual = df_dia['active_power'][i]
        potencia_prox1 = df_dia['active_power'][i+1]
        potencia_prox2 = df_dia['active_power'][i+2]
        
        SE potencia_atual >= POTENCIA_MINIMA E
           potencia_prox1 >= POTENCIA_MINIMA E
           potencia_prox2 >= POTENCIA_MINIMA:
            // Saturação REAL confirmada!
            irradiancia_sat = df_dia['irradiance'][i]
            RETORNAR irradiancia_sat
    
    RETORNAR None  // Nenhuma saturação real encontrada
```

**Resultado**: Dicionário `{equipment_id: {data: irradiancia_saturacao_dia}}`

### 4.3. Criação da Lista de Saturações

**Objetivo**: Coletar todas as irradiâncias de saturação ao longo de vários dias.

**Processo**:

Para cada inversor:
1. Criar lista: `irradiancias_saturacao = [irradiancia_saturacao_dia1, irradiancia_saturacao_dia2, ...]`
2. Filtrar:
   - Remover dias sem saturação real (valores None)
   - Remover valores abaixo de 600 W/m² (dias sem sol)
   - Remover outliers usando IQR (Interquartile Range)

**Filtragem de Outliers usando IQR**:

```
Q1 = primeiro_quartil(irradiancias_saturacao)
Q3 = terceiro_quartil(irradiancias_saturacao)
IQR = Q3 - Q1

limite_inferior = Q1 - 1.5 × IQR
limite_superior = Q3 + 1.5 × IQR

irradiancias_filtradas = [v PARA v EM irradiancias_saturacao 
                          SE limite_inferior <= v <= limite_superior]
```

**Pseudocódigo**:

```
FUNÇÃO filtrar_outliers_iqr(valores):
    SE len(valores) < 4:
        RETORNAR valores  // Não há dados suficientes para IQR
    
    Q1 = percentil(valores, 25)
    Q3 = percentil(valores, 75)
    IQR = Q3 - Q1
    
    limite_inferior = Q1 - 1.5 × IQR
    limite_superior = Q3 + 1.5 × IQR
    
    valores_filtrados = []
    PARA CADA v EM valores:
        SE limite_inferior <= v <= limite_superior:
            valores_filtrados.append(v)
    
    RETORNAR valores_filtrados
```

**Resultado**: Lista filtrada de irradiâncias de saturação válidas.

### 4.4. Cálculo da Régua do Inversor

**Objetivo**: Calcular a irradiância de referência para um inversor específico.

**Processo Matemático**:

1. Coletar todas as `irradiancia_saturacao_dia` de **vários dias** (idealmente últimos 30 dias)
2. Filtrar valores abaixo de 600 W/m² (dias sem sol)
3. Remover outliers usando IQR (Interquartile Range)
4. Usar **MEDIANA** (não média) das irradiâncias de saturação:

```
irradiancia_ref_inversor = mediana(irradiancias_saturacao_filtradas)
```

**Cálculo da Mediana**:

Se `n = len(irradiancias_saturacao_filtradas)` é ímpar:
```
mediana = irradiancias_saturacao_filtradas[(n-1)/2]
```

Se `n` é par:
```
mediana = (irradiancias_saturacao_filtradas[n/2 - 1] + irradiancias_saturacao_filtradas[n/2]) / 2
```

**IMPORTANTE**: 
- A régua é calculada **UMA VEZ** usando dados de vários dias
- A mesma régua é aplicada a **TODOS os dias** do inversor
- Não é recalculada por dia - é um valor único e estável

**Por que mediana?**
- Ignora valores extremos (outliers)
- É robusta contra falhas de inversores
- Não é influenciada por um dia atípico
- Representa melhor o valor "típico" de saturação

Matematicamente, a mediana é mais robusta que a média porque:

```
média = (1/n) × Σ(xi)          // Sensível a outliers
mediana = valor_central        // Não é afetada por valores extremos
```

**Pseudocódigo Completo**:

```
FUNÇÃO calcular_regua_inversor(df, equipment_id):
    // 1. Filtrar dados do inversor
    df_inversor = df[df['equipment_id'] == equipment_id]
    
    // 2. Coletar irradiâncias de saturação por dia
    irradiancias_saturacao_dia = {}
    
    PARA CADA data EM df_inversor['data'].unique():
        df_dia = df_inversor[df_inversor['data'] == data]
        
        // Filtrar ruído inicial
        df_dia_filtrado = filtrar_ruido_inicial(df_dia)
        
        // Identificar saturação real
        irradiancia_sat = identificar_saturacao_real_dia(df_dia_filtrado)
        
        SE irradiancia_sat != None:
            irradiancias_saturacao_dia[data] = irradiancia_sat
    
    // 3. Filtrar valores inválidos
    valores_irradiancia = list(irradiancias_saturacao_dia.values())
    valores_irradiancia = [v PARA v EM valores_irradiancia SE v >= 600]  // Remover dias sem sol
    
    // 4. Remover outliers usando IQR
    valores_filtrados = filtrar_outliers_iqr(valores_irradiancia)
    
    // 5. Validar se há dados suficientes
    SE len(valores_filtrados) == 0:
        RETORNAR 0  // Nenhum dado válido
    
    // 6. Calcular MEDIANA
    valores_filtrados_ordenados = ordenar(valores_filtrados)
    n = len(valores_filtrados_ordenados)
    
    SE n % 2 == 1:  // Ímpar
        irradiancia_ref = valores_filtrados_ordenados[(n-1)/2]
    SENÃO:  // Par
        idx1 = (n/2) - 1
        idx2 = n/2
        irradiancia_ref = (valores_filtrados_ordenados[idx1] + valores_filtrados_ordenados[idx2]) / 2
    
    RETORNAR irradiancia_ref
```

**Resultado**: `irradiancia_ref_inversor` (float, em W/m²) - **VALOR ÚNICO para o inversor**

### 4.5. Consolidação por SKID

**Objetivo**: Calcular a régua final para um skid (grupo de inversores).

**Processo Matemático**:

Para os inversores do mesmo skid:
1. Coletar todas as `irradiancia_ref_inversor`
2. Calcular mediana:

```
irradiancia_ref_skid = mediana([
    irradiancia_ref_inversor1,
    irradiancia_ref_inversor2,
    irradiancia_ref_inversor3,
    ...
])
```

**Por que mediana novamente?**
- Evita que um inversor defeituoso distorça o skid
- Evita que um MPPT ruim contagie a régua
- Evita que variações meteorológicas localizadas causem erro

**Pseudocódigo**:

```
FUNÇÃO calcular_regua_skid(df, df_relacao_skid, skid_id):
    // 1. Obter inversores do skid
    equipamentos_skid = df_relacao_skid[df_relacao_skid['skid_id'] == skid_id]['equipment_id']
    
    // 2. Calcular régua para cada inversor
    reguas_inversores = []
    PARA CADA equipment_id EM equipamentos_skid:
        regua = calcular_regua_inversor(df, equipment_id)
        SE regua > 0:
            reguas_inversores.append(regua)
    
    // 3. Validar se há réguas válidas
    SE len(reguas_inversores) == 0:
        RETORNAR 0
    
    // 4. Calcular mediana das medianas
    reguas_ordenadas = ordenar(reguas_inversores)
    n = len(reguas_ordenadas)
    
    SE n % 2 == 1:  // Ímpar
        irradiancia_ref_skid = reguas_ordenadas[(n-1)/2]
    SENÃO:  // Par
        idx1 = (n/2) - 1
        idx2 = n/2
        irradiancia_ref_skid = (reguas_ordenadas[idx1] + reguas_ordenadas[idx2]) / 2
    
    RETORNAR irradiancia_ref_skid
```

**Resultado**: `irradiancia_ref_skid` (float, em W/m²) - **RÉGUA FINAL**

---

## 5. Cálculo de Clipping e Energia Perdida

### 5.1. Cálculo de Irradiância Excedente

Para cada timestamp, calcular o excedente de irradiância:

```
irradiancia_excedente = max(0, irradiance - irradiancia_ref_skid)
```

O `max(0, ...)` garante que valores negativos sejam tratados como zero (sem clipping).

### 5.2. Cálculo do Coeficiente Angular

O coeficiente angular representa quantos kW de potência são gerados por cada W/m² de irradiância:

```
coef_angular = POTENCIA_NOMINAL / irradiancia_ref_skid
```

Unidade: kW/(W/m²)

**Justificativa física**: Se a potência nominal (253 kW) é atingida quando a irradiância é igual à régua, então a relação linear entre potência e irradiância abaixo da saturação é:

```
P = coef_angular × irradiancia
```

### 5.3. Cálculo de Potência Perdida

Para cada timestamp com irradiância excedente:

```
potencia_perdida = irradiancia_excedente × coef_angular
```

Unidade: kW

### 5.4. Cálculo de Energia Perdida

Para cada timestamp:

```
energia_perdida_kWh = potencia_perdida × (INTERVALO_DADOS_MINUTOS / 60)
```

Como `INTERVALO_DADOS_MINUTOS = 5`, temos:

```
energia_perdida_kWh = potencia_perdida × (5/60) = potencia_perdida / 12
```

Unidade: kWh

### 5.5. Energia Total Perdida

A energia total perdida por clipping em um período é a soma de todas as energias perdidas em cada timestamp:

```
E_total_perdida = Σ(energia_perdida_kWh[i]) PARA TODOS os timestamps i
```

**Pseudocódigo Completo**:

```
FUNÇÃO calcular_clipping_ponto_a_ponto(df, irradiancia_ref_skid):
    POTENCIA_NOMINAL = 253  // kW
    INTERVALO_HORAS = 5/60  // 5 minutos em horas
    
    // Calcular coeficiente angular
    coef_angular = POTENCIA_NOMINAL / irradiancia_ref_skid
    
    // Inicializar colunas
    df['irradiancia_excedente'] = 0.0
    df['potencia_perdida'] = 0.0
    df['energia_perdida_kWh'] = 0.0
    
    // Calcular para cada ponto
    PARA CADA linha EM df:
        irradiancia_atual = linha['irradiance']
        
        // Calcular excedente
        irradiancia_excedente = max(0, irradiancia_atual - irradiancia_ref_skid)
        linha['irradiancia_excedente'] = irradiancia_excedente
        
        SE irradiancia_excedente > 0:
            // Calcular potência perdida
            potencia_perdida = irradiancia_excedente × coef_angular
            linha['potencia_perdida'] = potencia_perdida
            
            // Calcular energia perdida
            energia_perdida = potencia_perdida × INTERVALO_HORAS
            linha['energia_perdida_kWh'] = energia_perdida
    
    // Calcular energia total perdida
    energia_total_perdida = soma(df['energia_perdida_kWh'])
    
    RETORNAR df, energia_total_perdida
```

---

## 6. Exemplos Numéricos Detalhados

### Exemplo 1: Cálculo da Régua de um Inversor

**Dados coletados ao longo de 5 dias:**

| Dia | Irradiância de Saturação (W/m²) |
|-----|----------------------------------|
| 01/03/2025 | 920 |
| 02/03/2025 | 935 |
| 03/03/2025 | 910 |
| 04/03/2025 | 950 |
| 05/03/2025 | 925 |

**Processo de Cálculo**:

1. **Filtrar valores < 600**: Todos válidos (920, 935, 910, 950, 925)

2. **Remover outliers usando IQR**:
   - Valores ordenados: [910, 920, 925, 935, 950]
   - Q1 = 920 (primeiro quartil)
   - Q3 = 935 (terceiro quartil)
   - IQR = 935 - 920 = 15
   - Limite inferior = 920 - 1.5 × 15 = 897.5
   - Limite superior = 935 + 1.5 × 15 = 957.5
   - Todos os valores estão dentro dos limites: nenhum outlier

3. **Calcular mediana**:
   - Valores ordenados: [910, 920, 925, 935, 950]
   - n = 5 (ímpar)
   - Mediana = valor na posição (5-1)/2 = posição 2
   - `irradiancia_ref_inversor = 925 W/m²`

**Resultado**: `irradiancia_ref_inversor = 925 W/m²`

**IMPORTANTE**: Esta régua (925 W/m²) é **ÚNICA** e será aplicada a **TODOS os dias** deste inversor. Não é recalculada por dia.

### Exemplo 2: Cálculo da Régua de um Skid

**Skid com 3 inversores:**

| Inversor | Irradiância de Referência (W/m²) |
|----------|-----------------------------------|
| Inv 1 | 925 |
| Inv 2 | 930 |
| Inv 3 | 920 |

**Processo de Cálculo**:

1. Valores ordenados: [920, 925, 930]
2. n = 3 (ímpar)
3. Mediana = valor na posição (3-1)/2 = posição 1
4. `irradiancia_ref_skid = 925 W/m²`

**Resultado**: `irradiancia_ref_skid = 925 W/m²`

### Exemplo 3: Cálculo de Clipping Ponto a Ponto

**Dados de um ponto específico:**
- `irradiance = 1000 W/m²`
- `irradiancia_ref_skid = 925 W/m²`
- `POTENCIA_NOMINAL = 253 kW`
- `INTERVALO_DADOS_MINUTOS = 5 min`

**Processo de Cálculo**:

1. **Calcular excedente**:
   ```
   irradiancia_excedente = max(0, 1000 - 925) = 75 W/m²
   ```

2. **Calcular coeficiente angular**:
   ```
   coef_angular = 253 / 925 = 0.2735 kW/(W/m²)
   ```

3. **Calcular potência perdida**:
   ```
   potencia_perdida = 75 × 0.2735 = 20.5125 kW
   ```

4. **Calcular energia perdida** (intervalo de 5 min):
   ```
   energia_perdida = 20.5125 × (5/60) = 20.5125 / 12 = 1.7094 kWh
   ```

**Resultado**: Neste ponto, há perda de **1.71 kWh** por clipping.

### Exemplo 4: Cálculo de Energia Total Perdida em um Dia

**Dados hipotéticos de um dia:**

| Timestamp | Irradiância (W/m²) | Irradiância Excedente (W/m²) | Potência Perdida (kW) | Energia Perdida (kWh) |
|-----------|-------------------|------------------------------|----------------------|----------------------|
| 10:00 | 950 | 25 | 6.84 | 0.57 |
| 10:05 | 980 | 55 | 15.04 | 1.25 |
| 10:10 | 1000 | 75 | 20.51 | 1.71 |
| 10:15 | 1020 | 95 | 25.98 | 2.17 |
| 10:20 | 1010 | 85 | 23.25 | 1.94 |
| 10:25 | 990 | 65 | 17.78 | 1.48 |
| 10:30 | 960 | 35 | 9.57 | 0.80 |

**Cálculo da Energia Total Perdida**:

```
E_total_perdida = 0.57 + 1.25 + 1.71 + 2.17 + 1.94 + 1.48 + 0.80
E_total_perdida = 9.92 kWh
```

**Resultado**: Neste período de 35 minutos, houve perda total de **9.92 kWh** por clipping.

---

## 7. Variáveis e Parâmetros

### 7.1. Variáveis Principais

| Variável | Tipo | Descrição | Unidade |
|----------|------|-----------|---------|
| `irradiancia_saturacao_dia` | float | Irradiância no momento de saturação real de um dia específico | W/m² |
| `irradiancia_ref_inversor` | float | Irradiância de referência (régua) de um inversor específico | W/m² |
| `irradiancia_ref_skid` | float | Irradiância de referência (régua) final de um skid | W/m² |
| `irradiancia_excedente` | float | Diferença entre irradiância atual e régua | W/m² |
| `potencia_perdida` | float | Potência perdida por clipping | kW |
| `energia_perdida_kWh` | float | Energia perdida por clipping | kWh |
| `coef_angular` | float | Coeficiente angular = POTENCIA_NOMINAL / irradiancia_ref_skid | kW/(W/m²) |

### 7.2. Parâmetros Técnicos

| Parâmetro | Valor | Descrição |
|-----------|-------|-----------|
| `POTENCIA_NOMINAL` | 253 kW | Potência nominal do inversor |
| `POTENCIA_MINIMA` | 249.205 kW | Potência mínima para considerar saturação (98.5% da nominal) |
| `MIN_VARIATION` | -0.15 kW | Variação mínima aceitável entre amostras consecutivas |
| `MAX_VARIATION` | 0.15 kW | Variação máxima aceitável entre amostras consecutivas |
| `INTERVALO_DADOS_MINUTOS` | 5 min | Intervalo entre medições |
| Limite mínimo irradiância | 600 W/m² | Valor mínimo para considerar dia com sol |

---

## 8. Validações e Verificações

### 8.1. Validações Automáticas

O sistema realiza as seguintes validações:

1. **Filtragem de ruído**: Remove variações bruscas de potência
2. **Confirmação de saturação**: Exige 3 pontos consecutivos
3. **Filtragem de dias sem sol**: Remove valores < 600 W/m²
4. **Remoção de outliers**: Usa IQR para filtrar valores extremos
5. **Validação de régua**: Verifica se régua > 0 antes de usar

### 8.2. Verificações Recomendadas

Antes de usar a régua calculada, verificar:

1. **Número de dias com saturação**: Idealmente ≥ 10 dias
2. **Consistência entre inversores**: Réguas de inversores do mesmo skid devem ser similares
3. **Valores físicos**: Régua deve estar entre 600-1300 W/m²
4. **Histórico**: Comparar com réguas de meses anteriores

### 8.3. Tratamento de Casos Especiais

**Caso 1: Nenhum dia com saturação**
- Sistema retorna `irradiancia_ref = 0`
- Clipping será zero (correto, pois não há saturação)

**Caso 2: Poucos dias com saturação (< 3 dias)**
- Sistema calcula mediana mesmo assim
- Recomenda-se verificar manualmente

**Caso 3: Todos os valores removidos como outliers**
- Sistema retorna `irradiancia_ref = 0`
- Recomenda-se investigar dados

---

## 9. Fluxo Completo do Sistema

```
1. CARREGAR DADOS
   └─> Dados brutos do banco (active_power, irradiance, date_time, equipment_id)

2. IDENTIFICAR JANELA DE ANÁLISE
   └─> Início: Primeiro momento com active_power >= POTENCIA_MINIMA
   └─> Fim: 18:30:00

3. CALCULAR RÉGUA
   ├─> Para cada inversor:
   │   ├─> Filtrar ruído inicial
   │   ├─> Identificar saturação real (3 pontos consecutivos)
   │   ├─> Coletar irradiâncias de saturação por dia
   │   ├─> Filtrar outliers (IQR)
   │   └─> Calcular mediana → irradiancia_ref_inversor
   │
   └─> Para cada skid:
       ├─> Coletar irradiancia_ref_inversor de todos os inversores
       └─> Calcular mediana → irradiancia_ref_skid (RÉGUA FINAL)

4. CALCULAR CLIPPING
   ├─> Para cada ponto:
   │   ├─> irradiancia_excedente = max(0, irradiance - irradiancia_ref_skid)
   │   ├─> coef_angular = POTENCIA_NOMINAL / irradiancia_ref_skid
   │   ├─> potencia_perdida = irradiancia_excedente × coef_angular
   │   └─> energia_perdida = potencia_perdida × (5/60)
   │
   └─> Somar todas as energias perdidas → energia_perdida_total_kWh

5. GERAR GRÁFICOS E RELATÓRIOS
   └─> Visualizações, tabelas, métricas
```

---

## 10. Conclusão

O método baseado em saturação real representa uma abordagem física e robusta para calcular a régua de irradiância:

1. **Físico**: Baseado em comportamento real do equipamento
2. **Robusto**: Resiste a variabilidade e falhas usando mediana
3. **Simples**: Algoritmo direto e observável
4. **Confiável**: Não depende de regressões que podem falhar

A régua calculada por este método é a base para todos os cálculos de clipping do sistema, garantindo resultados precisos e confiáveis.

---

## 11. Referências

- Arquivo de implementação: `calculos/regua_saturacao.py`
- Arquivo de configuração: `config.py`
- Arquivo de cálculo de clipping: `calculos/clipping.py`
- Arquivo de interface: `calculos/irradiancia_referencia.py`

---

**Documento criado em**: 2025  
**Versão**: 1.0  
**Autor**: Sistema SAA - ATI
