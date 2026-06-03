"""
Módulo para Lógicas de Preparação de Dados para Inserção no BD
===============================================================
Prepara os dados calculados de clipping para inserção nas tabelas
generation, generation_inverter e generation_skid.

VALORES INSERIDOS:
- clipping_losses: Energia perdida por clipping (kWh)
- poa_irradiation_clipping: Irradiação POA excedente (Wh/m²)
"""

import logging
import pandas as pd
import numpy as np
from config import INTERVALO_DADOS_MINUTOS, LOG_LEVEL, LOG_FORMAT

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def calcular_poa_irradiation_clipping(dataframe_medicoes, parametros_regua):
    """
    Calcula a irradiação POA excedente (clipping) em Wh/m².
    
    Algoritmo:
    1. Para cada ponto, calcula irradiância excedente = irradiance - régua
    2. Converte para Wh/m² multiplicando por (5/60) horas
    3. Soma todos os pontos do período
    
    Args:
        dataframe_medicoes: DataFrame com irradiance, equipment_id, data
        parametros_regua: Dict com parâmetros da régua de saturação
        
    Returns:
        float: Irradiação POA excedente total em Wh/m²
    """
    try:
        if dataframe_medicoes.empty:
            return 0.0
        
        dados = dataframe_medicoes.copy()
        
        # Garante coluna de data
        if 'data' not in dados.columns:
            if 'date_time' in dados.columns:
                dados['data'] = pd.to_datetime(dados['date_time']).dt.date
            else:
                logger.error("DataFrame sem coluna 'data' ou 'date_time'.")
                return 0.0
        
        if parametros_regua is None:
            logger.warning("Parâmetros de régua não fornecidos.")
            return 0.0
        
        from calculos.irradiancia_referencia import obter_parametro_regressao
        
        equipamentos = dados['equipment_id'].unique()
        datas = dados['data'].unique()
        
        # Obtém régua para cada linha
        if len(equipamentos) == 1 and len(datas) == 1:
            equip_id = equipamentos[0]
            data = datas[0]
            irradiancia_saturacao = obter_parametro_regressao(
                parametros_regua, equip_id, data, 'irradiancia_ref_saturacao'
            )
            dados['irradiancia_ref_saturacao'] = irradiancia_saturacao
        else:
            dados['irradiancia_ref_saturacao'] = dados.apply(
                lambda row: obter_parametro_regressao(
                    parametros_regua, row['equipment_id'], row['data'],
                    'irradiancia_ref_saturacao'
                ),
                axis=1
            )
        
        # Calcula irradiância excedente (só positivo)
        dados['irradiancia_excedente'] = dados['irradiance'] - dados['irradiancia_ref_saturacao']
        dados['irradiancia_excedente'] = dados['irradiancia_excedente'].clip(lower=0)
        
        # Converte para Wh/m² (W/m² × horas)
        tempo_horas = INTERVALO_DADOS_MINUTOS / 60.0
        dados['poa_irradiation_clipping'] = dados['irradiancia_excedente'] * tempo_horas
        
        # Soma total
        poa_total = dados['poa_irradiation_clipping'].sum()
        
        return poa_total
    
    except Exception as e:
        logger.error(f"Erro ao calcular poa_irradiation_clipping: {e}")
        return 0.0


def calcular_metricas_completas_para_bd(dataframe_filtrado, parametros_regua, dataframe_bruto=None):
    """
    Calcula métricas completas por equipamento/dia para inserção no BD.
    
    Retorna DataFrame com:
    - equipment_id
    - data
    - clipping_losses (energia_perdida_kwh)
    - poa_irradiation_clipping (Wh/m²)
    
    Args:
        dataframe_filtrado: DataFrame com dados na janela de análise
        parametros_regua: Dict com parâmetros da régua
        dataframe_bruto: DataFrame com todos os dados (opcional)
        
    Returns:
        pd.DataFrame: Métricas por equipment_id e data
    """
    try:
        if dataframe_filtrado.empty:
            logger.warning("DataFrame vazio para métricas BD.")
            return pd.DataFrame()
        
        dados_filtrado = dataframe_filtrado.copy()
        if 'data' not in dados_filtrado.columns:
            dados_filtrado['data'] = pd.to_datetime(dados_filtrado['date_time']).dt.date
        
        from calculos.clipping import calcular_energia_perdida
        
        resultados = []
        equipamentos = dados_filtrado['equipment_id'].unique()
        
        for equipment_id in equipamentos:
            dados_equip = dados_filtrado[dados_filtrado['equipment_id'] == equipment_id]
            dias = dados_equip['data'].unique()
            
            for data in dias:
                dados_dia = dados_equip[dados_equip['data'] == data].copy()
                
                if dados_dia.empty:
                    continue
                
                # Calcula energia perdida (clipping_losses)
                energia_perdida = calcular_energia_perdida(dados_dia, parametros_regua)
                
                # Calcula irradiação POA excedente
                poa_clipping = calcular_poa_irradiation_clipping(dados_dia, parametros_regua)
                
                resultados.append({
                    'equipment_id': equipment_id,
                    'data': data,
                    'clipping_losses': round(energia_perdida, 6),
                    'poa_irradiation_clipping': round(poa_clipping, 6)
                })
        
        df_resultado = pd.DataFrame(resultados)
        logger.info(f"Métricas BD calculadas: {len(df_resultado)} registros.")
        return df_resultado
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas para BD: {e}")
        raise


def preparar_dados_inversor(df_metricas, power_station_id, relacao_skid=None):
    """
    Prepara dados para inserção na tabela generation_inverter.
    
    Args:
        df_metricas: DataFrame com equipment_id, data, clipping_losses, poa_irradiation_clipping
        power_station_id: ID da usina
        relacao_skid: DataFrame com relação equipment-skid (opcional)
        
    Returns:
        list[dict]: Lista de registros prontos para UPSERT
    """
    try:
        if df_metricas.empty:
            return []
        
        registros = []
        
        for _, row in df_metricas.iterrows():
            # Converte data para datetime (início do dia)
            data_datetime = pd.Timestamp(row['data'])
            
            registro = {
                'power_station_id': int(power_station_id),
                'equipment_id': int(row['equipment_id']),
                'date_time': data_datetime,
                'clipping_losses': float(row.get('clipping_losses', row.get('energia_perdida_kwh', 0))),
                'poa_irradiation_clipping': float(row.get('poa_irradiation_clipping', 0))
            }
            registros.append(registro)
        
        logger.info(f"Dados inversor preparados: {len(registros)} registros.")
        return registros
    
    except Exception as e:
        logger.error(f"Erro ao preparar dados inversor: {e}")
        return []


def preparar_dados_skid(df_metricas, power_station_id, relacao_skid):
    """
    Prepara dados por equipment/skid para inserção na tabela generation_skid.
    Cada equipamento pertence a um skid, então mantemos o equipment_id.
    
    Args:
        df_metricas: DataFrame com equipment_id, data, clipping_losses, poa_irradiation_clipping
        power_station_id: ID da usina
        relacao_skid: DataFrame com relação equipment-skid
        
    Returns:
        list[dict]: Lista de registros prontos para UPSERT
    """
    try:
        if df_metricas.empty or relacao_skid is None:
            return []
        
        # Junta com relação de skids para obter o skid_id de cada equipment
        df_com_skid = df_metricas.merge(
            relacao_skid[['equipment_id', 'skid_id']],
            on='equipment_id',
            how='left'
        )
        
        # Remove registros sem skid
        df_com_skid = df_com_skid.dropna(subset=['skid_id'])
        
        if df_com_skid.empty:
            return []
        
        registros = []
        
        # Mantém dados por equipment_id (não agrega por skid)
        for _, row in df_com_skid.iterrows():
            data_datetime = pd.Timestamp(row['data'])
            
            # Pega clipping_losses de onde estiver disponível
            clipping = row.get('clipping_losses', row.get('energia_perdida_kwh', 0))
            
            registro = {
                'power_station_id': int(power_station_id),
                'equipment_id': int(row['equipment_id']),
                'skid_id': int(row['skid_id']),
                'date_time': data_datetime,
                'clipping_losses': float(clipping),
                'poa_irradiation_clipping': float(row.get('poa_irradiation_clipping', 0))
            }
            registros.append(registro)
        
        logger.info(f"Dados skid preparados: {len(registros)} registros.")
        return registros
    
    except Exception as e:
        logger.error(f"Erro ao preparar dados skid: {e}")
        return []


def preparar_dados_usina(df_metricas, power_station_id):
    """
    Prepara dados agregados totais para inserção na tabela generation.
    
    Args:
        df_metricas: DataFrame com data, clipping_losses, poa_irradiation_clipping
        power_station_id: ID da usina
        
    Returns:
        list[dict]: Lista de registros prontos para UPSERT
    """
    try:
        if df_metricas.empty:
            return []
        
        # Define colunas para agregação
        colunas_agg = {}
        if 'clipping_losses' in df_metricas.columns:
            colunas_agg['clipping_losses'] = 'sum'
        if 'energia_perdida_kwh' in df_metricas.columns:
            colunas_agg['energia_perdida_kwh'] = 'sum'
        if 'poa_irradiation_clipping' in df_metricas.columns:
            colunas_agg['poa_irradiation_clipping'] = 'sum'
        
        # Agrega por data (total da usina)
        df_total = df_metricas.groupby('data').agg(colunas_agg).reset_index()
        
        registros = []
        
        for _, row in df_total.iterrows():
            data_datetime = pd.Timestamp(row['data'])
            
            # Pega clipping_losses de onde estiver disponível
            clipping = row.get('clipping_losses', row.get('energia_perdida_kwh', 0))
            
            registro = {
                'power_station_id': int(power_station_id),
                'date_time': data_datetime,
                'clipping_losses': float(clipping),
                'poa_irradiation_clipping': float(row.get('poa_irradiation_clipping', 0))
            }
            registros.append(registro)
        
        logger.info(f"Dados usina preparados: {len(registros)} registros.")
        return registros
    
    except Exception as e:
        logger.error(f"Erro ao preparar dados usina: {e}")
        return []

