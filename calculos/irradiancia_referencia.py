"""
Módulo para cálculo da irradiância de referência (régua) usando MÉTODO BASEADO EM SATURAÇÃO REAL.

NOVO MÉTODO (Baseado em Saturação Real):
- Identifica momentos reais em que o inversor atinge saturação (active_power >= POTENCIA_MINIMA)
- Exige sequência de 3 pontos consecutivos em saturação para confirmar saturação real
- Coleta irradiância nesses momentos ao longo de vários dias
- Usa MEDIANA para calcular a régua final (robusta contra outliers)
- Consolida por inversor e depois por skid usando mediana

MÉTODO ANTERIOR REMOVIDO COMPLETAMENTE:
- ❌ Regressão linear OLS
- ❌ Percentis (P30, P70)
- ❌ Média simples entre primeira e última irradiância
- ❌ TOP-X%
- ❌ LOWESS, regressão, mediana da curva
- ❌ Cálculos baseados na curva diária
- ❌ Qualquer cálculo que gere uma régua derivada de 1 só dia
"""

import logging
import pandas as pd
import numpy as np
from datetime import date
from config import POTENCIA_NOMINAL, LOG_LEVEL, LOG_FORMAT
from calculos.regua_saturacao import (
    calcular_reguas_todos_inversores,
    calcular_reguas_todos_skids,
    obter_regua_inversor,
    obter_regua_skid
)

# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def calcular_parametros_regressao_diaria(df):
    """
    FUNÇÃO DE COMPATIBILIDADE - Agora usa o novo método baseado em saturação real.
    
    Calcula a régua (irradiância de referência) para cada inversor usando
    o método baseado exclusivamente em saturação real.
    
    Args:
        df (pd.DataFrame): DataFrame com colunas obrigatórias:
                          - date_time: timestamp dos dados
                          - active_power: potência ativa em kW
                          - irradiance: irradiância em W/m²
                          - equipment_id: ID do equipamento
                          
    Returns:
        dict: Dicionário aninhado com estrutura:
              {equipment_id: {data: {
                  'irradiancia_ref_saturacao': float,
                  'irradiancia_ref_inversor': float,
                  'coef_angular': float (calculado a partir da régua),
                  'num_dias_com_saturacao': int
              }}}
              
    Nota: A estrutura mantém compatibilidade com código antigo, mas agora
    usa apenas saturação real, não regressão.
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para cálculo de régua.")
            return {}
        
        # Garantir que temos a coluna de data
        df = df.copy()
        if 'data' not in df.columns:
            df['data'] = pd.to_datetime(df['date_time']).dt.date
        
        # Calcular réguas para todos os inversores
        reguas_inversores = calcular_reguas_todos_inversores(df)
        
        # Construir dicionário de compatibilidade
        parametros_dict = {}
        
        for equipment_id, dados_regua in reguas_inversores.items():
            parametros_dict[equipment_id] = {}
            
            irradiancia_ref = dados_regua['irradiancia_ref_inversor']
            
            # Calcular coef_angular a partir da régua
            # coef_angular = POTENCIA_NOMINAL / irradiancia_ref
            if irradiancia_ref > 0:
                coef_angular = POTENCIA_NOMINAL / irradiancia_ref
            else:
                coef_angular = 0.0
            
            # Para cada dia, usar a mesma régua do inversor
            # (a régua é calculada a partir de vários dias, não de um dia só)
            for data in df[df['equipment_id'] == equipment_id]['data'].unique():
                parametros_dict[equipment_id][data] = {
                    'irradiancia_ref_saturacao': irradiancia_ref,
                    'irradiancia_ref_inversor': irradiancia_ref,
                    'coef_angular': coef_angular,
                    'coef_linear': 0.0,  # Não usado no novo método
                    'r_squared': 1.0,  # Não aplicável (não é regressão)
                    'num_pontos_usados': dados_regua['num_dias_com_saturacao'],
                    'num_dias_com_saturacao': dados_regua['num_dias_com_saturacao'],
                    'validacao_ok': irradiancia_ref > 0,
                    'avisos': [] if irradiancia_ref > 0 else ['Régua inválida (zero)']
                }
        
        total_regressoes = sum(len(datas) for datas in parametros_dict.values())
        logger.info(
            f"Réguas calculadas (método saturação real): {len(parametros_dict)} inversores, "
            f"{total_regressoes} combinações inversor/dia."
        )
        
        return parametros_dict
    
    except Exception as e:
        logger.error(f"Erro ao calcular réguas: {e}")
        raise


def obter_parametro_regressao(parametros_dict, equipment_id, data, parametro='irradiancia_ref_saturacao'):
    """
    Obtém um parâmetro específico da régua para um equipamento e data.
    
    Args:
        parametros_dict (dict): Dicionário retornado por calcular_parametros_regressao_diaria()
        equipment_id (int): ID do equipamento
        data (date): Data para buscar o parâmetro
        parametro (str): Nome do parâmetro:
                        - 'irradiancia_ref_saturacao' (padrão)
                        - 'irradiancia_ref_inversor'
                        - 'coef_angular'
                        - 'coef_linear'
                        - 'r_squared'
                        - 'num_pontos_usados'
                        - 'num_dias_com_saturacao'
                        - 'validacao_ok'
                        
    Returns:
        float ou bool: Valor do parâmetro solicitado, ou 0/False se não encontrado
    """
    try:
        if equipment_id in parametros_dict:
            if data in parametros_dict[equipment_id]:
                dados = parametros_dict[equipment_id][data]
                return dados.get(parametro, 0 if parametro != 'validacao_ok' else False)
        
        # Retornar valor padrão se não encontrado
        if parametro == 'validacao_ok':
            return False
        return 0
        
    except Exception as e:
        logger.error(f"Erro ao obter parâmetro: {e}")
        if parametro == 'validacao_ok':
            return False
        return 0


def adicionar_coluna_irradiancia_saturacao(df, parametros_dict):
    """
    Adiciona uma coluna com a irradiância de saturação ao DataFrame.
    
    Esta é a régua (irradiância de referência) calculada pelo método
    baseado em saturação real.
    
    Args:
        df (pd.DataFrame): DataFrame com dados de equipamentos
        parametros_dict (dict): Dicionário com parâmetros de régua
        
    Returns:
        pd.DataFrame: DataFrame com coluna adicional 'irradiancia_ref_saturacao'
    """
    try:
        df = df.copy()
        
        # Garantir que temos a coluna de data
        if 'data' not in df.columns:
            df['data'] = pd.to_datetime(df['date_time']).dt.date
        
        # Criar coluna de irradiância de saturação
        df['irradiancia_ref_saturacao'] = df.apply(
            lambda row: obter_parametro_regressao(
                parametros_dict, 
                row['equipment_id'], 
                row['data'],
                'irradiancia_ref_saturacao'
            ),
            axis=1
        )
        
        logger.debug("Coluna de irradiância de saturação adicionada ao DataFrame.")
        return df
    
    except Exception as e:
        logger.error(f"Erro ao adicionar coluna de irradiância de saturação: {e}")
        raise


def adicionar_colunas_regressao(df, parametros_dict):
    """
    Adiciona todas as colunas relacionadas à régua ao DataFrame.
    
    Colunas adicionadas:
    - irradiancia_ref_saturacao: irradiância de saturação (W/m²)
    - coef_angular: coeficiente angular calculado (kW por W/m²)
    - coef_linear: sempre 0 (não usado no novo método)
    - r_squared: sempre 1.0 (não aplicável, não é regressão)
    
    Args:
        df (pd.DataFrame): DataFrame com dados de equipamentos
        parametros_dict (dict): Dicionário com parâmetros de régua
        
    Returns:
        pd.DataFrame: DataFrame com colunas adicionais
    """
    try:
        df = df.copy()
        
        # Garantir que temos a coluna de data
        if 'data' not in df.columns:
            df['data'] = pd.to_datetime(df['date_time']).dt.date
        
        # Adicionar cada parâmetro como coluna
        for parametro in ['irradiancia_ref_saturacao', 'coef_angular', 'coef_linear', 'r_squared']:
            df[parametro] = df.apply(
                lambda row: obter_parametro_regressao(
                    parametros_dict, 
                    row['equipment_id'], 
                    row['data'],
                    parametro
                ),
                axis=1
            )
        
        logger.debug("Colunas de régua adicionadas ao DataFrame.")
        return df
    
    except Exception as e:
        logger.error(f"Erro ao adicionar colunas de régua: {e}")
        raise


# ==================== COMPATIBILIDADE COM CÓDIGO ANTIGO ====================

def calcular_irradiancia_referencia_diaria(df):
    """
    FUNÇÃO DE COMPATIBILIDADE - Chama o novo método baseado em saturação real.
    
    Args:
        df (pd.DataFrame): DataFrame com dados de equipamentos
        
    Returns:
        dict: Dicionário com parâmetros de régua (nova estrutura)
    """
    logger.info("Calculando irradiância de referência usando MÉTODO BASEADO EM SATURAÇÃO REAL")
    return calcular_parametros_regressao_diaria(df)


def obter_irradiancia_referencia(parametros_dict, equipment_id, data, metrica='irradiancia_ref_saturacao'):
    """
    FUNÇÃO DE COMPATIBILIDADE - Adapta para o novo método.
    
    Args:
        parametros_dict (dict): Dicionário de parâmetros
        equipment_id (int): ID do equipamento
        data (date): Data
        metrica (str): Parâmetro a obter (padrão: 'irradiancia_ref_saturacao')
        
    Returns:
        float: Valor do parâmetro
    """
    # Mapear métricas antigas para o novo sistema
    mapeamento_metricas = {
        'mean': 'irradiancia_ref_saturacao',
        'p10': 'irradiancia_ref_saturacao',
        'p90': 'irradiancia_ref_saturacao',
        'p30': 'irradiancia_ref_saturacao',
        'irradiancia_ref_saturacao': 'irradiancia_ref_saturacao'
    }
    
    # Converter métrica antiga se necessário
    if metrica in mapeamento_metricas:
        metrica_nova = mapeamento_metricas[metrica]
        logger.debug(f"Convertendo métrica antiga '{metrica}' para '{metrica_nova}'")
        metrica = metrica_nova
    
    return obter_parametro_regressao(parametros_dict, equipment_id, data, metrica)


def adicionar_coluna_irradiancia_referencia(df, parametros_dict):
    """
    FUNÇÃO DE COMPATIBILIDADE - Chama o novo método.
    
    Adiciona coluna 'irradiancia_referencia' que agora contém
    irradiancia_ref_saturacao (régua baseada em saturação real).
    
    Args:
        df (pd.DataFrame): DataFrame com dados
        parametros_dict (dict): Dicionário de parâmetros
        
    Returns:
        pd.DataFrame: DataFrame com coluna adicionada
    """
    df = df.copy()
    
    # Garantir que temos a coluna de data
    if 'data' not in df.columns:
        df['data'] = pd.to_datetime(df['date_time']).dt.date
    
    # Criar coluna com irradiância de saturação
    df['irradiancia_referencia'] = df.apply(
        lambda row: obter_parametro_regressao(
            parametros_dict, 
            row['equipment_id'], 
            row['data'],
            'irradiancia_ref_saturacao'
        ),
        axis=1
    )
    
    logger.debug("Coluna de irradiância de referência (saturação real) adicionada ao DataFrame.")
    return df
