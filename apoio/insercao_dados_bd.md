# Documentacao - Insercao de Dados de Clipping no Banco de Dados

Este documento descreve o sistema de atualizacao das colunas de clipping nas tabelas `generation`, `generation_inverter` e `generation_skid`.

---

## Visao Geral

O sistema calcula dois valores principais relacionados ao clipping (perda de energia por saturacao do inversor):

1. **clipping_losses** (kWh): Energia perdida por clipping
2. **poa_irradiation_clipping** (Wh/m2): Irradiacao POA excedente acumulada

Esses valores sao calculados pelo sistema de analise e salvos no banco de dados para cada dia analisado.

---

## Arquivos Criados

### 1. database/logicas_insercoes.py

Contem as funcoes de preparacao de dados para insercao no banco.

#### Funcoes principais:

**calcular_poa_irradiation_clipping(dataframe_medicoes, parametros_regua)**

Calcula a irradiacao POA excedente em Wh/m2.

Algoritmo:
1. Para cada ponto de medicao (a cada 5 minutos), calcula a irradiancia excedente
2. Irradiancia excedente = irradiancia_atual - regua_saturacao
3. Converte para Wh/m2 multiplicando por (5/60) horas
4. Soma todos os pontos do periodo

```python
irradiancia_excedente = irradiance - regua_saturacao
irradiancia_excedente = max(0, irradiancia_excedente)  # so positivo conta
poa_irradiation_clipping = irradiancia_excedente * (5/60)  # W/m2 * horas = Wh/m2
```

**calcular_metricas_completas_para_bd(dataframe_filtrado, parametros_regua, dataframe_bruto)**

Calcula metricas completas por equipamento/dia para insercao no BD.

Retorna DataFrame com:
- equipment_id
- data
- clipping_losses (energia perdida em kWh)
- poa_irradiation_clipping (irradiacao excedente em Wh/m2)

**preparar_dados_inversor(df_metricas, power_station_id, relacao_skid)**

Prepara lista de registros para atualizacao na tabela generation_inverter.

Cada registro contem:
- power_station_id
- equipment_id
- date_time
- clipping_losses
- poa_irradiation_clipping

**preparar_dados_skid(df_metricas, power_station_id, relacao_skid)**

Prepara lista de registros para atualizacao na tabela generation_skid.

Cada registro contem:
- power_station_id
- equipment_id
- skid_id (obtido da relacao equipment-skid)
- date_time
- clipping_losses
- poa_irradiation_clipping

**preparar_dados_usina(df_metricas, power_station_id)**

Prepara lista de registros agregados para atualizacao na tabela generation.

Cada registro contem:
- power_station_id
- date_time
- clipping_losses (soma de todos os inversores)
- poa_irradiation_clipping (soma de todos os inversores)

---

### 2. database/insercao_dados_bd.py

Contem as queries SQL e funcoes de atualizacao no banco.

#### Funcoes principais:

**upsert_generation_inverter(lista_registros)**

Atualiza as colunas de clipping na tabela generation_inverter.

```sql
UPDATE generation_inverter 
SET clipping_losses = :clipping_losses,
    poa_irradiation_clipping = :poa_irradiation_clipping
WHERE power_station_id = :power_station_id 
  AND equipment_id = :equipment_id 
  AND date_time = :date_time
```

**upsert_generation_skid(lista_registros)**

Atualiza as colunas de clipping na tabela generation_skid.

```sql
UPDATE generation_skid 
SET clipping_losses = :clipping_losses,
    poa_irradiation_clipping = :poa_irradiation_clipping
WHERE power_station_id = :power_station_id 
  AND equipment_id = :equipment_id 
  AND date_time = :date_time
```

**upsert_generation(lista_registros)**

Atualiza as colunas de clipping na tabela generation.

```sql
UPDATE generation 
SET clipping_losses = :clipping_losses,
    poa_irradiation_clipping = :poa_irradiation_clipping
WHERE power_station_id = :power_station_id 
  AND date_time = :date_time
```

**executar_insercoes_clipping(...)**

Funcao principal que coordena todas as atualizacoes:

1. Calcula metricas completas (incluindo poa_irradiation_clipping)
2. Prepara dados para cada tabela
3. Executa UPDATE em generation_inverter
4. Executa UPDATE em generation_skid
5. Executa UPDATE em generation
6. Retorna resumo das operacoes

---

## Integracao com o Sistema

A funcao de atualizacao e chamada automaticamente no arquivo `app.py` apos o calculo das metricas:

```python
from database.insercao_dados_bd import executar_insercoes_clipping

resultado_insercao = executar_insercoes_clipping(
    power_station_id=usina_selecionada,
    df_metricas_inversor=metricas_por_inversor,
    df_metricas_skid=metricas_por_skid,
    df_metricas_total=metricas_totais_dia,
    relacao_skid=relacao_skid,
    dados_filtrados=dados_filtrados,
    parametros_regua=parametros_regua
)
```

---

## Fluxo de Execucao

```
1. Usuario clica em "Carregar Dados"
         |
         v
2. Sistema carrega dados do banco (tabela power)
         |
         v
3. Aplica janela de analise e calcula regua de saturacao
         |
         v
4. Calcula metricas por inversor (energia gerada, perdida, etc)
         |
         v
5. Calcula poa_irradiation_clipping para cada inversor/dia
         |
         v
6. Prepara dados para cada tabela:
   - generation_inverter (por inversor)
   - generation_skid (por inversor com seu skid)
   - generation (total da usina)
         |
         v
7. Executa UPDATE nas 3 tabelas
         |
         v
8. Exibe mensagem de sucesso com quantidade de registros atualizados
```

---

## Formulas Utilizadas

### Energia Perdida (clipping_losses)

A energia perdida por clipping e calculada ponto a ponto:

```
irradiancia_excedente = irradiancia_atual - regua_saturacao
irradiancia_excedente = max(0, irradiancia_excedente)

potencia_perdida = irradiancia_excedente * coeficiente_angular

energia_perdida = potencia_perdida * (5/60)  # kW * horas = kWh

clipping_losses_dia = soma(energia_perdida)  # soma de todos os pontos do dia
```

### Irradiacao POA do Clipping (poa_irradiation_clipping)

A irradiacao POA excedente e calculada ponto a ponto:

```
irradiancia_excedente = irradiancia_atual - regua_saturacao
irradiancia_excedente = max(0, irradiancia_excedente)

poa_irradiation = irradiancia_excedente * (5/60)  # W/m2 * horas = Wh/m2

poa_irradiation_clipping_dia = soma(poa_irradiation)  # soma de todos os pontos do dia
```

---

## Tabelas do Banco de Dados

### generation_inverter

Armazena dados por inversor.

Colunas atualizadas:
- clipping_losses (double precision)
- poa_irradiation_clipping (double precision)

Chave de busca: (power_station_id, equipment_id, date_time)

### generation_skid

Armazena dados por inversor agrupado por skid.

Colunas atualizadas:
- clipping_losses (double precision)
- poa_irradiation_clipping (double precision)

Chave de busca: (power_station_id, equipment_id, date_time)

### generation

Armazena dados totais da usina.

Colunas atualizadas:
- clipping_losses (double precision)
- poa_irradiation_clipping (double precision)

Chave de busca: (power_station_id, date_time)

---

## Consideracoes Importantes

1. **Apenas UPDATE**: O sistema faz apenas UPDATE, nao INSERT. Os registros devem existir previamente nas tabelas (criados por outro sistema).

2. **Constraint UNIQUE**: Foi criada uma constraint UNIQUE na tabela generation_inverter para garantir unicidade:
   ```sql
   ALTER TABLE generation_inverter 
   ADD CONSTRAINT unique_gen_inverter_daytime 
   UNIQUE (power_station_id, equipment_id, date_time);
   ```

3. **Remocao de duplicatas**: Antes de criar a constraint, foi necessario remover registros duplicados:
   ```sql
   DELETE FROM generation_inverter a
   USING generation_inverter b
   WHERE a.id < b.id
     AND a.power_station_id = b.power_station_id
     AND a.equipment_id = b.equipment_id
     AND a.date_time = b.date_time;
   ```

4. **Unidades**:
   - clipping_losses: kWh (quilowatt-hora)
   - poa_irradiation_clipping: Wh/m2 (watt-hora por metro quadrado)


