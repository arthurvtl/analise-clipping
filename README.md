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
- [Metodologia de Cálculo](#metodologia-de-cálculo)
- [Uso da Interface](#uso-da-interface)
- [Troubleshooting](#troubleshooting)

---

## Sobre o Sistema

Este sistema foi desenvolvido para calcular e visualizar perdas por clipping em inversores solares. O clipping ocorre quando a irradiância solar excede a capacidade do inversor de converter toda a energia disponível, resultando em perda de geração.

### Principais Características:

- Método baseado em Saturação Real - Usa apenas momentos observados de saturação do inversor
- Robustez - Resiste a variabilidade meteorológica, nuvens intermitentes e falhas de equipamento
- Simplicidade - Algoritmo direto e observável, sem heurísticas complexas
- Análise diária e mensal de clipping
- Cálculos por inversor, skid e total da usina
- Visualizações interativas com PyEcharts
- Interface web amigável com Streamlit
- Integração com banco de dados PostgreSQL
- Código 100% em português BR

---

## Funcionalidades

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

### Visualizações:

- Gráficos de barras comparativos
- Séries temporais de potência e irradiância
- Rankings de inversores por perda
- Distribuição de perdas
- Comparativos entre skids

---

## Estrutura do Projeto

```
sistema_analise_clipping/
├── app.py                                    # Aplicação Streamlit principal
├── config.py                                  # Configurações e parâmetros técnicos
├── requirements.txt                          # Dependências Python
├── README.md                                 # Este arquivo
├── metodologia_regua_saturacao_clipping.md  # Documentação completa da metodologia
├── database/
│   ├── __init__.py
│   ├── conexao.py                            # Gerenciamento de conexões SQLAlchemy
│   └── consultas.py                          # Queries do banco de dados
├── calculos/
│   ├── __init__.py
│   ├── janela_analise.py                     # Identificação da janela de análise
│   ├── regua_saturacao.py                    # Cálculo da régua baseado em saturação real
│   ├── irradiancia_referencia.py             # Interface para cálculo da régua
│   ├── energia.py                            # Cálculo de energia (método dos trapézios)
│   └── clipping.py                           # Cálculo de clipping ponto a ponto
└── visualizacoes/
    ├── __init__.py
    └── graficos.py                           # Gráficos interativos PyEcharts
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

Consulte: **[metodologia_regua_saturacao_clipping.md](metodologia_regua_saturacao_clipping.md)**

---

## Uso da Interface

### Sidebar (Barra Lateral)

1. **Seleção de Usina**: Escolha a usina a ser analisada
2. **Seleção de Período**: Escolha o ano e mês dos dados
3. **Tipo de Visualização**: Escolha entre análise diária ou mensal
4. **Filtros Adicionais**: 
   - Filtrar por inversor específico
   - Filtrar por skid específico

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

- **calculos/**: Lógica de negócio e cálculos científicos
  - `regua_saturacao.py`: Cálculo da régua baseado em saturação real
  - `irradiancia_referencia.py`: Interface para cálculo da régua
  - `clipping.py`: Cálculo ponto a ponto de energia perdida
  - `energia.py`: Integração numérica (trapézios)
  - `janela_analise.py`: Identificação de janela temporal

- **visualizacoes/**: Camada de apresentação (gráficos PyEcharts)
  - `graficos.py`: Funções para criação de gráficos interativos

- **app.py**: Controlador principal (interface Streamlit)

### Boas Práticas Implementadas

- Código em português BR
- Docstrings completas em todas as funções
- Tratamento de erros e exceções
- Logging estruturado
- Separação de responsabilidades
- Código limpo e legível
- Validação automática de dados

---

**Documento criado em**: 2025  
**Versão**: 3.0  
**Autor**: Sistema SAA - ATI
