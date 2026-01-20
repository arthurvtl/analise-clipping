"""
Módulo para Cálculo da Irradiância de Referência
=================================================
Interface de compatibilidade para o cálculo de régua baseado em saturação real.
Centraliza o acesso aos parâmetros de regressão (agora baseados em saturação).
"""

import logging
import pandas as pd
from config import POTENCIA_NOMINAL, LOG_LEVEL, LOG_FORMAT
from calculos.regua_saturacao import calcular_reguas_todos_inversores

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def calcular_parametros_regressao_diaria(dataframe_medicoes):
    """
    Calcula a régua para cada inversor usando saturação real.
    
    Args:
        dataframe_medicoes (pd.DataFrame): Dados com date_time, active_power, 
                                           irradiance, equipment_id
                           
    Returns:
        dict: {equipment_id: {data: {
            'irradiancia_ref_saturacao': float,
            'coef_angular': float,
            'num_dias_com_saturacao': int,
            ...
        }}}
    """
    try:
        if dataframe_medicoes.empty:
            logger.warning("DataFrame vazio para cálculo de régua.")
            return {}
        
        dados = dataframe_medicoes.copy()
        if 'data' not in dados.columns:
            dados['data'] = pd.to_datetime(dados['date_time']).dt.date
        
        # Calcula réguas usando método de saturação real
        reguas_inversores = calcular_reguas_todos_inversores(dados)
        
        # Monta dicionário de compatibilidade com código antigo
        parametros_dict = {}
        
        for equipment_id, dados_regua in reguas_inversores.items():
            parametros_dict[equipment_id] = {}
            
            irradiancia_ref = dados_regua['irradiancia_ref_inversor']
            
            # Coeficiente angular: quanto de potência cada W/m² gera
            coef_angular = POTENCIA_NOMINAL / irradiancia_ref if irradiancia_ref > 0 else 0.0
            
            # Aplica mesma régua para todos os dias do inversor
            for data in dados[dados['equipment_id'] == equipment_id]['data'].unique():
                parametros_dict[equipment_id][data] = {
                    'irradiancia_ref_saturacao': irradiancia_ref,
                    'irradiancia_ref_inversor': irradiancia_ref,
                    'coef_angular': coef_angular,
                    'coef_linear': 0.0,  # Não usado
                    'r_squared': 1.0,    # Não aplicável (não é regressão)
                    'num_pontos_usados': dados_regua['num_dias_com_saturacao'],
                    'num_dias_com_saturacao': dados_regua['num_dias_com_saturacao'],
                    'validacao_ok': irradiancia_ref > 0,
                    'avisos': [] if irradiancia_ref > 0 else ['Régua inválida']
                }
        
        total_combinacoes = sum(len(datas) for datas in parametros_dict.values())
        logger.info(f"Réguas calculadas: {len(parametros_dict)} inversores, {total_combinacoes} combinações")
        
        return parametros_dict
    
    except Exception as e:
        logger.error(f"Erro ao calcular réguas: {e}")
        raise


def obter_parametro_regressao(parametros_dict, equipment_id, data, parametro='irradiancia_ref_saturacao'):
    """
    Obtém um parâmetro específico da régua para um equipamento e data.
    
    Args:
        parametros_dict: Dicionário de calcular_parametros_regressao_diaria()
        equipment_id: ID do equipamento
        data: Data para buscar
        parametro: 'irradiancia_ref_saturacao', 'coef_angular', 'r_squared', etc.
                         
    Returns:
        float ou bool: Valor do parâmetro (0/False se não encontrado)
    """
    try:
        if equipment_id in parametros_dict:
            if data in parametros_dict[equipment_id]:
                dados = parametros_dict[equipment_id][data]
                return dados.get(parametro, 0 if parametro != 'validacao_ok' else False)
        
        return False if parametro == 'validacao_ok' else 0
        
    except Exception as e:
        logger.error(f"Erro ao obter parâmetro: {e}")
        return False if parametro == 'validacao_ok' else 0


# ==================== FUNÇÕES DE COMPATIBILIDADE ====================

def calcular_irradiancia_referencia_diaria(dataframe_medicoes):
    """Alias para calcular_parametros_regressao_diaria()."""
    logger.info("Calculando irradiância de referência (método saturação real)")
    return calcular_parametros_regressao_diaria(dataframe_medicoes)


def adicionar_coluna_irradiancia_referencia(dataframe_medicoes, parametros_dict):
    """
    Adiciona coluna 'irradiancia_referencia' ao DataFrame.
    """
    dados = dataframe_medicoes.copy()
    
    if 'data' not in dados.columns:
        dados['data'] = pd.to_datetime(dados['date_time']).dt.date
    
    # Adiciona régua de saturação como coluna
    dados['irradiancia_referencia'] = dados.apply(
        lambda row: obter_parametro_regressao(
            parametros_dict, 
            row['equipment_id'], 
            row['data'],
            'irradiancia_ref_saturacao'
        ),
        axis=1
    )
    
    logger.debug("Coluna irradiancia_referencia adicionada.")
    return dados
