

import logging
import pandas as pd
import numpy as np
from config import DELTA_T_HORAS, LOG_LEVEL, LOG_FORMAT

# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def calcular_energia_gerada(df, coluna_potencia='active_power'):
    """
    Calcula a energia gerada utilizando soma simples, SEM FILTROS.
    
    A fórmula utilizada é:
    E = Σ(P[i]) / 12
    
    Onde:
    - P[i] é a potência no instante i (todos os registros do dia, sem filtros)
    - 12 representa a conversão de 5 minutos para horas (60/5 = 12)
    - Valores null são tratados como 0
    
    IMPORTANTE: Esta função calcula energia gerada usando TODOS os dados,
    sem filtros de horário, sem janela de análise, sem réguas.
    Apenas soma todas as active_power e divide por 12.
    
    Args:
        df (pd.DataFrame): DataFrame com colunas obrigatórias:
                          - active_power (ou coluna_potencia): potência em kW
                          
        coluna_potencia (str): Nome da coluna com valores de potência. Default: 'active_power'
                          
    Returns:
        float: Energia total gerada em kWh
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para cálculo de energia.")
            return 0.0
        
        df = df.copy()
        
        # Tratar null como 0
        df[coluna_potencia] = df[coluna_potencia].fillna(0)
        
        # Garantir que a potência não é negativa (valores negativos viram 0)
        df[coluna_potencia] = df[coluna_potencia].clip(lower=0)
        
        # Soma simples de TODAS as potências (sem filtros)
        soma_potencias = df[coluna_potencia].sum()
        
        # Converter para energia (kWh)
        # Intervalo de 5 min = 1/12 horas
        energia_total = soma_potencias / 12.0
        
        logger.debug(f"Energia calculada (Soma Simples, sem filtros): {energia_total:.2f} kWh de {len(df)} registros")
        return energia_total
    
    except Exception as e:
        logger.error(f"Erro ao calcular energia gerada: {e}")
        raise


def calcular_energia_por_equipamento_dia(df):
    """
    Calcula a energia gerada por equipamento e por dia.
    
    Args:
        df (pd.DataFrame): DataFrame com dados de múltiplos equipamentos e dias
        
    Returns:
        pd.DataFrame: DataFrame com colunas:
                     - equipment_id: ID do equipamento
                     - data: data (date)
                     - energia_gerada_kwh: energia gerada em kWh
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para cálculo de energia por equipamento/dia.")
            return pd.DataFrame(columns=['equipment_id', 'data', 'energia_gerada_kwh'])
        
        # Garantir que temos a coluna de data
        df = df.copy()
        if 'data' not in df.columns:
            df['data'] = pd.to_datetime(df['date_time']).dt.date
        
        resultados = []
        
        # Processar por equipamento
        for equipment_id in df['equipment_id'].unique():
            mascara_equipment = df['equipment_id'] == equipment_id
            dados_equipment = df[mascara_equipment]
            
            # Processar por dia
            for data in dados_equipment['data'].unique():
                mascara_dia = dados_equipment['data'] == data
                dados_dia = dados_equipment[mascara_dia].copy()
                
                # Calcular energia para este dia
                energia = calcular_energia_gerada(dados_dia)
                
                resultados.append({
                    'equipment_id': equipment_id,
                    'data': data,
                    'energia_gerada_kwh': energia
                })
        
        df_resultado = pd.DataFrame(resultados)
        logger.info(f"Energia calculada por equipamento/dia: {len(df_resultado)} registros.")
        return df_resultado
    
    except Exception as e:
        logger.error(f"Erro ao calcular energia por equipamento/dia: {e}")
        raise


def calcular_energia_total_dia(df):
    """
    Calcula a energia total gerada por dia (todos os equipamentos).
    
    Args:
        df (pd.DataFrame): DataFrame com dados de múltiplos equipamentos
        
    Returns:
        pd.DataFrame: DataFrame com colunas:
                     - data: data (date)
                     - energia_gerada_kwh: energia total gerada em kWh
    """
    try:
        # Primeiro calcular por equipamento/dia
        df_por_equipment = calcular_energia_por_equipamento_dia(df)
        
        # Depois agregar por dia
        df_total = df_por_equipment.groupby('data').agg({
            'energia_gerada_kwh': 'sum'
        }).reset_index()
        
        logger.info(f"Energia total por dia calculada: {len(df_total)} dias.")
        return df_total
    
    except Exception as e:
        logger.error(f"Erro ao calcular energia total por dia: {e}")
        raise
