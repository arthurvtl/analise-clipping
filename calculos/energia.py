"""
Módulo para Cálculo de Energia Gerada
=====================================
Calcula a energia total gerada pelos inversores usando soma de potências.
Fórmula: E = Σ(P[i]) / 12, onde 12 = 60min/5min (conversão para horas)
"""

import logging
import pandas as pd
from config import LOG_LEVEL, LOG_FORMAT

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def calcular_energia_gerada(dataframe_medicoes, coluna_potencia='active_power'):
    """
    Calcula a energia gerada usando soma simples de potências, SEM FILTROS.
    
    Fórmula: E = Σ(P[i]) / 12
    - P[i] = potência no instante i (kW)
    - 12 = fator de conversão (60min / 5min = 12 intervalos por hora)
    - Resultado em kWh
    
    IMPORTANTE: Esta função usa TODOS os dados do dia, sem filtros de horário,
    sem janela de análise, sem réguas. Apenas soma todas as potências.
    
    Args:
        dataframe_medicoes (pd.DataFrame): DataFrame com medições dos inversores
            Colunas obrigatórias:
            - active_power (ou coluna_potencia): potência em kW
                           
        coluna_potencia (str): Nome da coluna de potência. Default: 'active_power'
                           
    Returns:
        float: Energia total gerada em kWh
    """
    try:
        if dataframe_medicoes.empty:
            logger.warning("DataFrame vazio recebido para cálculo de energia.")
            return 0.0
        
        dados = dataframe_medicoes.copy()
        
        # Trata valores nulos como 0 (inversor desligado)
        dados[coluna_potencia] = dados[coluna_potencia].fillna(0)
        
        # Garante potência não-negativa (valores negativos viram 0)
        dados[coluna_potencia] = dados[coluna_potencia].clip(lower=0)
        
        # Soma todas as potências do período
        soma_potencias = dados[coluna_potencia].sum()
        
        # Converte para kWh: divide por 12 (intervalo de 5 min = 1/12 hora)
        energia_total_kwh = soma_potencias / 12.0
        
        logger.debug(f"Energia calculada: {energia_total_kwh:.2f} kWh de {len(dados)} registros")
        return energia_total_kwh
    
    except Exception as e:
        logger.error(f"Erro ao calcular energia gerada: {e}")
        raise
