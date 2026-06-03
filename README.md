# Sistema de Análise de Clipping para Inversores Solares

Sistema completo desenvolvido em Python para análise de perdas por clipping em inversores solares de usinas fotovoltaicas.

---

## Sumário

- [Sobre o Sistema](#sobre-o-sistema)
- [Funcionalidades](#funcionalidades)
- [Estrutura do Projeto](#estrutura-do-projeto)
- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Configuração](#configuração)
- [Como Executar](#como-executar)
- [Uso como Módulo Python](#uso-como-módulo-python)
- [Metodologia de Cálculo](#metodologia-de-cálculo)
- [Sistema de Inserção no Banco de Dados](#sistema-de-inserção-no-banco-de-dados)
- [Uso da Interface](#uso-da-interface)
- [Troubleshooting](#troubleshooting)

---

## Sobre o Sistema

Este sistema foi desenvolvido para calcular e visualizar perdas por clipping em inversores solares. O clipping ocorre quando a irradiância solar excede a capacidade do inversor de converter toda a energia disponível, resultando em perda de geração.

### Cálculos Realizados:

1. **Janela de Análise**: Identificação automática do período de análise (início quando potência >= 249.205 kW, fim às 18h30)

2. **Régua Baseada em Saturação Real**: 
   - Identifica momentos reais em que o inversor atinge saturação (active_power >= 249.205 kW)
   - Exige sequência de 3 pontos consecutivos para confirmar saturação real
   - Coleta irradiâncias de saturação ao longo de vários dias
   - Usa MEDIANA para calcular a régua final (robusta contra outliers)
   - Consolida por inversor e depois por skid usando mediana

3. **Energia Gerada**: Integração numérica por método dos trapézios

4. **Energia Perdida por Clipping**: Cálculo ponto a ponto baseado em excedente de irradiância
   - Para cada timestamp: `Excedente = Irradiância - Régua`
   - Coef. angular = `POTENCIA_NOMINAL / Régua`
   - Potência perdida = `Excedente × Coef. angular`
   - Energia perdida = `Potência_perdida × tempo`

5. **Métricas Agregadas**: Por inversor, skid, dia e mês

6. **Inserção Automática no Banco de Dados**: 
   - Atualiza automaticamente as colunas `clipping_losses` e `poa_irradiation_clipping` nas tabelas `generation`, `generation_inverter` e `generation_skid`
   - Executado automaticamente após o cálculo das métricas

7. **Módulo de Processamento Modularizado**: 
   - Função orquestradora independente de interface gráfica
   - Permite integração com outros sistemas (ex: C++)
   - Pode ser usado via linha de comando ou importado como módulo Python

### Visualizações:

- Gráficos de barras comparativos
- Séries temporais de potência e irradiância
- Rankings de inversores por perda
- Distribuição de perdas
- Comparativos entre skids

---

## Estrutura do Projeto

O repositório está estruturado de forma modular e limpa, separando o código-fonte, dados fictícios, scripts de utilidades, documentações e o frontend web:

```
Integral/
├── dados/                      # Banco de dados fictício em formato CSV
│   ├── dados_power.csv         # Medições de irradiância e potência solar (135 mil linhas)
│   └── relacao_skid.csv        # Mapeamento de inversores para Skids
├── apoio/                      # Documentações detalhadas, cálculos e contexto do projeto
│   ├── do_sol_ao_clipping.md                   # Explicação das variáveis físicas e o fenômeno de saturação
│   ├── metodos_integracao_numerica.md          # Teoria e prática das integrações por Riemann, Trapézio e Simpson
│   ├── roteiro_apresentacao.md                 # Roteiro passo a passo sugerido para a apresentação acadêmica
│   ├── relacao_clipping_integral.md            # Explicação do vínculo acadêmico com Cálculo 1
│   ├── metodologia_regua_saturacao_clipping.md  # Guia físico/matemático da régua de clipping
│   └── insercao_dados_bd.md                    # Manual do sistema de gravação em banco relacional
├── scripts/                    # Scripts utilitários e de geração
│   ├── gerar_dados_ficticios.py  # Gerador determinístico de dados de geração solar
│   └── extracao_dados.py       # Extrator CLI de dados processados para JSON
├── sistema_web/                # Interface Stack 2 (HTML5 / CSS / Vanilla JS / ECharts)
│   ├── index.html              # Layout do dashboard responsivo com fórmulas MathJax
│   ├── css/
│   │   └── style.css           # Estilo visual moderno com efeito glassmorphism e cores HSL
│   └── js/
│       └── app.js              # Algoritmos de integração (Riemann, Trapézios, Simpson) e renderizadores
├── src/                        # Código-fonte Python principal do backend/dashboard
│   ├── config.py               # Definições técnicas (potências nominais, limiares, logging)
│   ├── calculos/               # Biblioteca de cálculos de clipping e integrações numéricas
│   │   ├── integracao.py       # Algoritmos Riemann (Esq/Dir/Méd), Trapézios e Simpson 1/3
│   │   ├── clipping.py         # Cálculo do clipping físico ponto a ponto
│   │   ├── regua_saturacao.py  # Algoritmo de identificação de saturação robusto via Mediana
│   │   ├── janela_analise.py   # Delimitador automático da janela produtiva diária
│   │   └── energia.py          # Cálculo básico de potência integrada
│   ├── core/                   # Pipeline central e orquestração do sistema
│   │   └── processamento.py    # Orquestrador independente de interface
│   ├── database/               # Camada de comunicação com o banco de dados
│   │   ├── conexao.py          # Gerenciamento de conexões via SQLAlchemy
│   │   ├── consultas.py        # Queries de seleção de dados de telemetria
│   │   └── insercao_dados_bd.py # Sistema automático de escrita em lote
│   └── visualizacoes/          # Biblioteca de visualização gráfica
│       └── graficos.py         # Renderizadores de gráficos usando PyEcharts
├── app.py                      # Dashboard principal (Streamlit conectado ao Banco)
├── app_demo.py                 # Dashboard offline (Streamlit lendo CSVs locais)
├── requirements.txt            # Dependências Python do ecossistema
└── README.md                   # Este arquivo de documentação guia
```

---

## Requisitos

### Software Necessário:

- **Python 3.8 ou superior**
- **PostgreSQL** (com o banco de dados já configurado)
- **pip** (gerenciador de pacotes Python)

### Dependências Python:

Todas listadas em `requirements.txt`:
- `streamlit` - Interface web
- `pandas` - Manipulação de dados
- `sqlalchemy` - ORM para banco de dados
- `psycopg2-binary` - Driver PostgreSQL
- `pyecharts` - Gráficos interativos
- `numpy` - Cálculos numéricos
- `python-dateutil` - Manipulação de datas

---

## Instalação

### 1. Clone ou navegue até o diretório do projeto:

```bash
cd sistema_analise_clipping
```

### 2. Crie um ambiente virtual (recomendado):

**Linux/Mac:**
```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows:**
```bash
python -m venv venv
venv\Scripts\activate
```

### 3. Instale as dependências:

```bash
pip install -r requirements.txt
```

---

## Configuração

### Banco de Dados

Edite o arquivo `config.py` e configure a URL de conexão com o banco de dados:

```python
DATABASE_URL = "postgresql+psycopg2://usuario:senha@host:porta/nome_banco"
```

**Exemplo:**
```python
DATABASE_URL = "postgresql+psycopg2://postgres:senha123@localhost:5432/ATI_IVI_Backup"
```

### Parâmetros Técnicos do Inversor

Os parâmetros técnicos dos inversores são configurados em `config.py`:

```python
# ==================== PARÂMETROS TÉCNICOS DOS INVERSORES ====================
POTENCIA_NOMINAL = 253        # kW
POTENCIA_MINIMA = 249.205     # kW (98.5% da nominal)
PERCENTUAL_MINIMO = 98.5      # %
TOLERANCIA = 0.15             # kW
MIN_VARIATION = -0.15        # kW
MAX_VARIATION = 0.15          # kW

# ==================== PARÂMETROS DE ANÁLISE ====================
HORARIO_FIM_ANALISE = "18:30:00"  # Fim fixo da janela de análise
INTERVALO_DADOS_MINUTOS = 5        # Intervalo entre medições em minutos
```

**Importante:** Não altere esses valores sem entender o impacto no cálculo da régua.

### Configuração de Logging

Para ajustar o nível de logging, edite em `config.py`:

```python
LOG_LEVEL = "INFO"  # Opções: DEBUG, INFO, WARNING, ERROR, CRITICAL
```

---

## Como Executar

### 1. Ative o ambiente virtual (se estiver usando):

**Linux/Mac:**
```bash
source venv/bin/activate
```

**Windows:**
```bash
venv\Scripts\activate
```

### 2. Execute a aplicação Streamlit:

```bash
streamlit run app.py
```

### 3. Acesse no navegador:

A aplicação será aberta automaticamente. Se não abrir, acesse:
```
http://localhost:8501
```

### 4. Para parar a aplicação:

Pressione `Ctrl + C` no terminal.

---

## Uso como Módulo Python

O sistema pode ser usado como módulo Python independente da interface Streamlit, permitindo integração com outros sistemas (ex: C++, APIs REST, scripts automatizados).

### Função Principal: `processar_clipping()`

```python
from datetime import date
from core.processamento import processar_clipping

# Processa clipping para um período específico
resultado = processar_clipping(
    id_usina=5,
    data_inicio=date(2025, 3, 1),
    data_fim=date(2025, 3, 15),
    salvar_bd=True  # Se True, salva automaticamente no banco
)

# Verifica se foi bem sucedido
if resultado.sucesso:
    # Acessa as métricas calculadas
    metricas_totais = resultado.metricas_totais
    metricas_por_inversor = resultado.metricas_por_inversor
    metricas_por_skid = resultado.metricas_por_skid
    
    # Exemplo: calcular energia perdida total
    energia_perdida_total = metricas_totais['energia_perdida_kwh'].sum()
    print(f"Energia perdida total: {energia_perdida_total:.2f} kWh")
    
    # Verifica resultado da inserção no banco
    if resultado.resultado_bd:
        print(f"Registros atualizados: {resultado.resultado_bd['generation']}")
else:
    print(f"Erro: {resultado.erro}")
```

### Obter Resumo dos Resultados

```python
from core.processamento import processar_clipping, obter_resumo

resultado = processar_clipping(id_usina=5, data_inicio=date(2025, 3, 1), data_fim=date(2025, 3, 15))
resumo = obter_resumo(resultado)

print(resumo)
# {
#     'sucesso': True,
#     'periodo': {'dias_analisados': 15},
#     'totais': {
#         'energia_gerada_kwh': 302218.24,
#         'energia_perdida_kwh': 23834.40,
#         'percentual_perda': 7.89,
#         'irradiancia_media_wm2': 770.44
#     },
#     'inversores': {'quantidade': 10, 'registros': 150},
#     'banco_dados': {
#         'registros_inverter': 150,
#         'registros_skid': 150,
#         'registros_generation': 15
#     }
# }
```

### Uso via Linha de Comando

```bash
# Navegue até o diretório do projeto
cd sistema_analise_clipping

# Execute o processamento
python core/processamento.py <id_usina> <data_inicio> <data_fim>

# Exemplo:
python core/processamento.py 5 2025-03-01 2025-03-15
```

### Estrutura do Resultado

O objeto `ResultadoProcessamento` contém:

| Atributo | Tipo | Descrição |
|----------|------|-----------|
| `sucesso` | bool | Se o processamento foi bem sucedido |
| `erro` | str | Mensagem de erro (se houver) |
| `metricas_por_inversor` | DataFrame | Métricas por inversor/dia |
| `metricas_por_skid` | DataFrame | Métricas por skid/dia |
| `metricas_totais` | DataFrame | Métricas totais/dia |
| `dados_janela` | DataFrame | Dados processados na janela de análise |
| `dados_brutos` | DataFrame | Dados brutos carregados do banco |
| `parametros_regua` | dict | Parâmetros da régua de saturação |
| `relacao_skid` | DataFrame | Relação equipment-skid |
| `resultado_bd` | dict | Resultado das inserções no banco |

### Integração com Outros Sistemas

O módulo foi projetado para facilitar integração:

- **C++**: Chame o script Python via subprocess ou use Python embedding
- **APIs REST**: Crie endpoints que chamam `processar_clipping()`
- **Scripts Automatizados**: Use em cron jobs ou tarefas agendadas
- **Jupyter Notebooks**: Importe e use diretamente em análises

**Exemplo de integração C++ (subprocess):**

```cpp
#include <cstdlib>
#include <string>

std::string comando = "python core/processamento.py 5 2025-03-01 2025-03-15";
int resultado = std::system(comando.c_str());
```

---

## Metodologia de Cálculo

### MÉTODO: Régua Baseada em Saturação Real

O sistema utiliza um **método físico e robusto** baseado exclusivamente nos momentos reais em que o inversor atinge saturação.

#### 1. Janela de Análise

Para cada dia e inversor:
- **Início**: Primeiro momento em que a potência ativa atinge >= 249.205 kW (98.5% do nominal)
- **Fim**: 18h30 (fixo)

#### 2. Filtragem Inicial por Ruído

Antes de analisar saturação, remove-se:
- Pontos com potência negativa
- Pontos com irradiância negativa
- Variações bruscas de potência (delta < -0.15 kW ou > 0.15 kW)

#### 3. Identificação de Saturação Real

Para cada dia e inversor:
- Percorre registros sequencialmente
- Quando `active_power >= POTENCIA_MINIMA`, verifica os **3 pontos consecutivos seguintes**
- Se todos `>= POTENCIA_MINIMA` → **saturação REAL confirmada**
- Registra a irradiância do primeiro ponto da sequência

**Por que 3 pontos?** Para evitar falsos positivos causados por ruído momentâneo ou picos transitórios.

#### 4. Cálculo da Régua do Inversor

Para cada inversor:
- Coleta todas as irradiâncias de saturação ao longo de vários dias
- Filtra valores abaixo de 600 W/m² (dias sem sol)
- Remove outliers usando IQR (Interquartile Range)
- Calcula **MEDIANA** das irradiâncias de saturação

**Por que mediana?** É robusta contra outliers e não é influenciada por um dia atípico.

#### 5. Consolidação por SKID

Para os inversores do mesmo skid:
- Coleta todas as réguas dos inversores
- Calcula **MEDIANA** das medianas

**Resultado:** `irradiancia_ref_skid` - **RÉGUA FINAL**

#### 6. Cálculo de Clipping Ponto a Ponto

Para **cada timestamp**:

```python
# 1. Calcular excedente de irradiância
irradiancia_excedente = max(0, irradiancia - irradiancia_ref_skid)

# 2. Calcular coeficiente angular
coef_angular = POTENCIA_NOMINAL / irradiancia_ref_skid

# 3. Converter em potência perdida
potencia_perdida = irradiancia_excedente × coef_angular

# 4. Converter em energia perdida
energia_perdida_kWh = potencia_perdida × (5/60)  # Para intervalo de 5 min
```

**Energia Total Perdida:**
```
E_total_perdida = Σ(energia_perdida_kWh)
```

#### 7. Energia Gerada

Utiliza o **método dos trapézios** para integração numérica da potência ativa:

```
E = Σ[(P[i] + P[i+1])/2 × Δt]
```

Onde:
- `P[i]` = Potência no instante i (kW)
- `Δt` = 5/60 horas (intervalo de 5 minutos)
- `E` = Energia em kWh

#### 8. Agregações

O sistema calcula métricas em diversos níveis:
- **Por Inversor/Dia**: Métricas individuais de cada inversor em cada dia
- **Por Skid/Dia**: Agregação de inversores dentro de cada skid
- **Total/Dia**: Soma de todos os inversores por dia
- **Mensal**: Agregação de todas as métricas diárias para o mês

### Documentação Completa

Para entender a metodologia em profundidade, incluindo:
- Explicação física do método
- Algoritmo passo a passo completo
- Pseudocódigo
- Exemplos numéricos detalhados
- Validações e verificações

Consulte: **[metodologia_regua_saturacao_clipping.md](apoio/metodologia_regua_saturacao_clipping.md)**

---

## Sistema de Inserção no Banco de Dados

O sistema atualiza automaticamente as colunas de clipping nas tabelas do banco de dados após o cálculo das métricas.

### Tabelas Atualizadas

| Tabela | Colunas Atualizadas | Chave de Busca |
|--------|---------------------|----------------|
| `generation_inverter` | `clipping_losses`, `poa_irradiation_clipping` | `(power_station_id, equipment_id, date_time)` |
| `generation_skid` | `clipping_losses`, `poa_irradiation_clipping` | `(power_station_id, equipment_id, date_time)` |
| `generation` | `clipping_losses`, `poa_irradiation_clipping` | `(power_station_id, date_time)` |

### Valores Calculados

**clipping_losses (kWh)**: Energia perdida por clipping
- Calculada ponto a ponto usando excedente de irradiância
- Soma de todos os pontos do dia

**poa_irradiation_clipping (Wh/m²)**: Irradiação POA excedente acumulada
- Calculada como: `irradiancia_excedente × (5/60)` para cada ponto
- Soma de todos os pontos do dia

### Funcionamento Automático

Quando você clica em "Carregar Dados" no Streamlit:

1. Sistema calcula todas as métricas de clipping
2. Prepara dados para cada tabela (inversor, skid, total)
3. Executa UPDATE nas 3 tabelas automaticamente
4. Exibe mensagem de sucesso com quantidade de registros atualizados

### Configuração do Banco de Dados

**Importante**: Antes de usar, é necessário criar a constraint UNIQUE na tabela `generation_inverter`:

```sql
ALTER TABLE generation_inverter 
ADD CONSTRAINT unique_gen_inverter_daytime 
UNIQUE (power_station_id, equipment_id, date_time);
```

**Nota**: O sistema faz apenas UPDATE, não INSERT. Os registros devem existir previamente nas tabelas (criados por outro sistema).

### Documentação Completa

Para detalhes técnicos completos sobre o sistema de inserção, consulte: **[insercao_dados_bd.md](apoio/insercao_dados_bd.md)**

---

## Uso da Interface

### Sidebar (Barra Lateral)

1. **Seleção de Usina**: Escolha a usina a ser analisada
2. **Seleção de Período**: Escolha o ano e mês dos dados
3. **Período de Análise**: Selecione data início e data fim
   - Permite escolher qualquer range dentro do mês (1 dia, 15 dias, mês inteiro, etc.)
   - O sistema automaticamente detecta se é análise de 1 dia (gráfico de barras) ou múltiplos dias (gráfico de linhas)
4. **Filtros Adicionais**: 
   - Filtrar por inversor específico
   - Filtrar por skid específico
5. **Carregar Dados**: Botão para processar e visualizar os dados
   - Automaticamente salva os resultados no banco de dados após o cálculo

### Área Principal

#### Cards de Métricas Resumidas
Exibe visão geral dos principais indicadores:
- **Energia Gerada Total**
- **Energia Perdida Total**
- **Irradiância Média**
- **Percentual de Perda**

#### Tabs de Análise

1. **Análise por Inversor**
   - Gráficos de energia por inversor
   - Tabela detalhada com todas as métricas
   - Irradiância de referência (régua) por inversor

2. **Análise por Skid**
   - Comparativo de energia gerada entre skids
   - Comparativo de energia perdida entre skids
   - Tabela detalhada

3. **Análise Total**
   - Visão consolidada da usina
   - Série temporal de potência e irradiância
   - Métricas totais

4. **Rankings e Comparativos**
   - Top 10 inversores com maior perda
   - Distribuição de perdas (gráfico de pizza)
   - Análises comparativas

---

## Troubleshooting

### Erro de Conexão com Banco de Dados

**Sintomas:**
- Mensagem de erro ao tentar carregar dados
- "Não foi possível conectar ao banco de dados"

**Soluções:**
1. Verifique se o PostgreSQL está rodando
2. Confirme as credenciais em `config.py`
3. Teste a conexão manualmente:
   ```bash
   psql -h localhost -U postgres -d ATI_IVI_Backup
   ```
4. Verifique se o banco de dados existe e contém as tabelas necessárias

### Erro ao Importar Módulos

**Sintomas:**
- `ModuleNotFoundError: No module named 'X'`
- Erro ao executar `streamlit run app.py`

**Soluções:**
1. Certifique-se de estar no diretório correto
2. Verifique se o ambiente virtual está ativado
3. Reinstale as dependências:
   ```bash
   pip install -r requirements.txt --upgrade
   ```

### Aplicação Não Abre no Navegador

**Sintomas:**
- Streamlit inicia mas o navegador não abre automaticamente

**Soluções:**
1. Verifique se a porta 8501 está disponível
2. Tente especificar outra porta:
   ```bash
   streamlit run app.py --server.port 8502
   ```
3. Acesse manualmente: `http://localhost:8501`

### Nenhum Dado Disponível

**Sintomas:**
- Mensagem "Nenhum dado disponível para o período selecionado"

**Soluções:**
1. Verifique se há dados no banco para o período selecionado
2. Confirme que as tabelas seguem o padrão: `power_{id_usina}_{ano}_{mes}`
3. Verifique os logs no terminal para mais detalhes

### Régua Calculada como Zero

**Sintomas:**
- Irradiância de referência aparece como 0
- Clipping sempre zero

**Causas Possíveis:**
1. Nenhum dia com saturação real detectada
2. Poucos dias com saturação (< 3 dias)
3. Todos os valores foram removidos como outliers

**Soluções:**
1. Verifique se há inversores atingindo `POTENCIA_MINIMA` (249.205 kW)
2. Aumente o período de análise (use mais dias)
3. Verifique os logs para identificar o problema específico

### Erro ao Salvar no Banco de Dados

**Sintomas:**
- Mensagem "Erro ao salvar no banco"
- Erro de constraint UNIQUE ou NOT NULL

**Soluções:**

1. **Constraint UNIQUE não existe**:
   ```sql
   ALTER TABLE generation_inverter 
   ADD CONSTRAINT unique_gen_inverter_daytime 
   UNIQUE (power_station_id, equipment_id, date_time);
   ```

2. **Registros duplicados** (antes de criar constraint):
   ```sql
   DELETE FROM generation_inverter a
   USING generation_inverter b
   WHERE a.id < b.id
     AND a.power_station_id = b.power_station_id
     AND a.equipment_id = b.equipment_id
     AND a.date_time = b.date_time;
   ```

3. **Registros não existem**: O sistema faz apenas UPDATE. Certifique-se de que os registros existem nas tabelas antes de processar.

4. **Colunas não existem**: Verifique se as colunas `clipping_losses` e `poa_irradiation_clipping` existem nas 3 tabelas.

---

## Logs e Debugging

O sistema gera logs em tempo real para facilitar o debug. Os logs são exibidos no terminal onde a aplicação está sendo executada.

### Níveis de Log

Para ajustar o nível de logging, edite em `config.py`:

```python
LOG_LEVEL = "INFO"  # Opções: DEBUG, INFO, WARNING, ERROR, CRITICAL
```

- **DEBUG**: Informações detalhadas para diagnóstico
- **INFO**: Informações gerais sobre o processamento
- **WARNING**: Avisos sobre problemas não críticos
- **ERROR**: Erros que impedem o funcionamento
- **CRITICAL**: Erros críticos que podem causar falha do sistema

### Informações dos Logs

Os logs incluem:
- Número de registros processados
- Réguas calculadas por inversor
- Número de dias com saturação detectada
- Avisos sobre dados insuficientes
- Erros de conexão ou processamento

---

## Desenvolvimento

### Estrutura Modular

O sistema foi desenvolvido com arquitetura modular para facilitar manutenção e expansão:

- **database/**: Camada de acesso a dados (PostgreSQL)
  - `conexao.py`: Gerenciamento de conexões SQLAlchemy
  - `consultas.py`: Queries do banco de dados
  - `logicas_insercoes.py`: Lógicas de preparação de dados para inserção no BD
  - `insercao_dados_bd.py`: Queries de UPDATE no banco de dados

- **calculos/**: Lógica de negócio e cálculos científicos
  - `regua_saturacao.py`: Cálculo da régua baseado em saturação real
  - `irradiancia_referencia.py`: Interface para cálculo da régua
  - `clipping.py`: Cálculo ponto a ponto de energia perdida
  - `energia.py`: Integração numérica (trapézios)
  - `janela_analise.py`: Identificação de janela temporal

- **visualizacoes/**: Camada de apresentação (gráficos PyEcharts)
  - `graficos.py`: Funções para criação de gráficos interativos

- **core/**: Módulo de processamento independente de interface
  - `processamento.py`: Função orquestradora principal para processamento de clipping

- **app.py**: Controlador principal (interface Streamlit)

### Arquitetura de Processamento

O sistema segue uma arquitetura em camadas:

```
Interface (Streamlit) → Core (processamento.py) → Cálculos → Database
```

A camada `core/processamento.py` pode ser usada independentemente da interface Streamlit, permitindo integração com outros sistemas.

