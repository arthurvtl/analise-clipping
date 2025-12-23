"""
Módulo para cálculo da régua (irradiância de referência) baseado EXCLUSIVAMENTE em saturação real.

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
from config import (
    POTENCIA_NOMINAL,
    POTENCIA_MINIMA,
    MIN_VARIATION,
    MAX_VARIATION,
    LOG_LEVEL,
    LOG_FORMAT
)

# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def filtrar_ruido_inicial(df):
    """
    Filtragem inicial por ruído antes de analisar saturação.
    
    Remove pontos onde:
    - active_power < 0
    - irradiance < 0
    - variação de potência entre amostras fora dos limites (MIN_VARIATION, MAX_VARIATION)
    
    Args:
        df (pd.DataFrame): DataFrame com colunas 'active_power' e 'irradiance'
        
    Returns:
        pd.DataFrame: DataFrame filtrado
    """
    df_filtrado = df.copy()
    tamanho_inicial = len(df_filtrado)
    
    # 1. Remover potências negativas
    df_filtrado = df_filtrado[df_filtrado['active_power'] >= 0]
    
    # 2. Remover irradiâncias negativas
    df_filtrado = df_filtrado[df_filtrado['irradiance'] >= 0]
    
    # 3. Remover variações bruscas de potência
    if len(df_filtrado) > 1:
        df_filtrado = df_filtrado.sort_values('date_time')
        df_filtrado['delta_potencia'] = df_filtrado['active_power'].diff()
        
        # Filtrar apenas variações dentro dos limites
        mascara_variacao_valida = (
            (df_filtrado['delta_potencia'].isna()) |  # Manter o primeiro ponto
            ((df_filtrado['delta_potencia'] >= MIN_VARIATION) & 
             (df_filtrado['delta_potencia'] <= MAX_VARIATION))
        )
        df_filtrado = df_filtrado[mascara_variacao_valida]
        df_filtrado = df_filtrado.drop('delta_potencia', axis=1)
    
    # 4. Remover valores nulos
    df_filtrado = df_filtrado.dropna(subset=['irradiance', 'active_power'])
    
    pontos_removidos = tamanho_inicial - len(df_filtrado)
    if pontos_removidos > 0:
        logger.debug(f"Filtragem de ruído: {pontos_removidos} pontos removidos de {tamanho_inicial}")
    
    return df_filtrado


def identificar_saturacao_real_dia(df_dia):
    """
    Identifica o primeiro período de saturação real do dia.
    
    Saturação REAL = sequência de pelo menos 3 pontos consecutivos onde:
    - active_power >= POTENCIA_MINIMA
    
    Args:
        df_dia (pd.DataFrame): DataFrame de UM inversor e UM dia, ordenado por date_time
        
    Returns:
        float ou None: Irradiância do primeiro ponto da sequência de saturação confirmada,
                      ou None se não houver saturação real
    """
    if df_dia.empty:
        return None
    
    # Garantir ordenação por tempo
    df_dia = df_dia.sort_values('date_time').reset_index(drop=True)
    
    # Percorrer sequencialmente procurando sequência de 3 pontos saturados
    for i in range(len(df_dia) - 2):
        # Verificar se os próximos 3 pontos estão todos em saturação
        pontos_sequencia = df_dia.iloc[i:i+3]
        
        if all(pontos_sequencia['active_power'] >= POTENCIA_MINIMA):
            # Saturação REAL confirmada!
            # Retornar irradiância do primeiro ponto da sequência
            irradiancia_saturacao = pontos_sequencia.iloc[0]['irradiance']
            
            logger.debug(
                f"Saturação real confirmada: {len(pontos_sequencia)} pontos consecutivos, "
                f"irradiância={irradiancia_saturacao:.2f} W/m²"
            )
            
            return irradiancia_saturacao
    
    # Nenhuma sequência de 3 pontos encontrada
    return None


def filtrar_outliers_iqr(valores):
    """
    Remove outliers usando o método IQR (Interquartile Range).
    
    Args:
        valores (array-like): Lista de valores
        
    Returns:
        array: Valores sem outliers
    """
    if len(valores) < 4:
        return valores
    
    valores_array = np.array(valores)
    q1 = np.percentile(valores_array, 25)
    q3 = np.percentile(valores_array, 75)
    iqr = q3 - q1
    
    limite_inferior = q1 - 1.5 * iqr
    limite_superior = q3 + 1.5 * iqr
    
    valores_filtrados = valores_array[
        (valores_array >= limite_inferior) & (valores_array <= limite_superior)
    ]
    
    outliers_removidos = len(valores_array) - len(valores_filtrados)
    if outliers_removidos > 0:
        logger.debug(f"Filtragem IQR: {outliers_removidos} outliers removidos de {len(valores_array)}")
    
    return valores_filtrados.tolist()


def calcular_regua_inversor(df, equipment_id, dias_minimos=1):
    """
    Calcula a régua (irradiância de referência) para um inversor específico.
    
    Processo:
    1. Para cada dia, identifica saturação real e coleta irradiância
    2. Filtra valores abaixo de 600 W/m² (dias sem sol)
    3. Remove outliers usando IQR
    4. Calcula MEDIANA das irradiâncias de saturação
    
    Args:
        df (pd.DataFrame): DataFrame com dados do inversor (pode ter vários dias)
        equipment_id (int): ID do equipamento/inversor
        dias_minimos (int): Número mínimo de dias com saturação (padrão: 1)
        
    Returns:
        dict: {
            'irradiancia_ref_inversor': float (mediana),
            'irradiancias_saturacao_dia': dict {data: irradiancia},
            'num_dias_com_saturacao': int,
            'num_dias_total': int
        }
    """
    # Filtrar dados do inversor
    df_inversor = df[df['equipment_id'] == equipment_id].copy()
    
    if df_inversor.empty:
        logger.warning(f"Nenhum dado encontrado para equipment_id={equipment_id}")
        return {
            'irradiancia_ref_inversor': 0.0,
            'irradiancias_saturacao_dia': {},
            'num_dias_com_saturacao': 0,
            'num_dias_total': 0
        }
    
    # Garantir coluna de data
    if 'data' not in df_inversor.columns:
        df_inversor['data'] = pd.to_datetime(df_inversor['date_time']).dt.date
    
    # Coletar irradiâncias de saturação por dia
    irradiancias_saturacao_dia = {}
    
    for data in df_inversor['data'].unique():
        df_dia = df_inversor[df_inversor['data'] == data].copy()
        
        # Filtrar ruído inicial
        df_dia_filtrado = filtrar_ruido_inicial(df_dia)
        
        if df_dia_filtrado.empty:
            continue
        
        # Identificar saturação real
        irradiancia_sat = identificar_saturacao_real_dia(df_dia_filtrado)
        
        if irradiancia_sat is not None:
            irradiancias_saturacao_dia[data] = irradiancia_sat
    
    num_dias_total = len(df_inversor['data'].unique())
    num_dias_com_saturacao = len(irradiancias_saturacao_dia)
    
    if num_dias_com_saturacao < dias_minimos:
        logger.warning(
            f"Inversor {equipment_id}: Apenas {num_dias_com_saturacao} dias com saturação "
            f"(mínimo: {dias_minimos})"
        )
        return {
            'irradiancia_ref_inversor': 0.0,
            'irradiancias_saturacao_dia': irradiancias_saturacao_dia,
            'num_dias_com_saturacao': num_dias_com_saturacao,
            'num_dias_total': num_dias_total
        }
    
    # Extrair valores de irradiância
    valores_irradiancia = list(irradiancias_saturacao_dia.values())
    
    # Filtrar valores abaixo de 600 W/m² (dias sem sol)
    valores_irradiancia = [v for v in valores_irradiancia if v >= 600]
    
    if not valores_irradiancia:
        logger.warning(f"Inversor {equipment_id}: Nenhuma irradiância válida (>= 600 W/m²)")
        return {
            'irradiancia_ref_inversor': 0.0,
            'irradiancias_saturacao_dia': irradiancias_saturacao_dia,
            'num_dias_com_saturacao': num_dias_com_saturacao,
            'num_dias_total': num_dias_total
        }
    
    # Remover outliers usando IQR
    valores_filtrados = filtrar_outliers_iqr(valores_irradiancia)
    
    if not valores_filtrados:
        logger.warning(f"Inversor {equipment_id}: Todos os valores foram removidos como outliers")
        return {
            'irradiancia_ref_inversor': 0.0,
            'irradiancias_saturacao_dia': irradiancias_saturacao_dia,
            'num_dias_com_saturacao': num_dias_com_saturacao,
            'num_dias_total': num_dias_total
        }
    
    # Calcular MEDIANA (robusta contra outliers)
    irradiancia_ref = np.median(valores_filtrados)
    
    logger.info(
        f"Inversor {equipment_id}: Régua calculada = {irradiancia_ref:.2f} W/m² "
        f"(mediana de {len(valores_filtrados)} dias com saturação)"
    )
    
    return {
        'irradiancia_ref_inversor': float(irradiancia_ref),
        'irradiancias_saturacao_dia': irradiancias_saturacao_dia,
        'num_dias_com_saturacao': num_dias_com_saturacao,
        'num_dias_total': num_dias_total
    }


def calcular_regua_skid(df, df_relacao_skid, skid_id=None, skid_name=None):
    """
    Calcula a régua (irradiância de referência) para um skid específico.
    
    Processo:
    1. Calcula régua para cada inversor do skid
    2. Consolida usando MEDIANA das medianas dos inversores
    
    Args:
        df (pd.DataFrame): DataFrame com dados de todos os inversores
        df_relacao_skid (pd.DataFrame): DataFrame com relação equipment_id -> skid_id/skid_name
        skid_id (int, optional): ID do skid (se fornecido, filtra por ele)
        skid_name (str, optional): Nome do skid (se fornecido, filtra por ele)
        
    Returns:
        dict: {
            'irradiancia_ref_skid': float (mediana das medianas),
            'inversores': dict {equipment_id: {'irradiancia_ref_inversor': float, ...}},
            'num_inversores': int
        }
    """
    # Filtrar inversores do skid
    if skid_id is not None:
        equipamentos_skid = df_relacao_skid[
            df_relacao_skid['skid_id'] == skid_id
        ]['equipment_id'].tolist()
    elif skid_name is not None:
        equipamentos_skid = df_relacao_skid[
            df_relacao_skid['skid_name'] == skid_name
        ]['equipment_id'].tolist()
    else:
        logger.error("skid_id ou skid_name deve ser fornecido")
        return {
            'irradiancia_ref_skid': 0.0,
            'inversores': {},
            'num_inversores': 0
        }
    
    if not equipamentos_skid:
        logger.warning(f"Nenhum equipamento encontrado para skid_id={skid_id}, skid_name={skid_name}")
        return {
            'irradiancia_ref_skid': 0.0,
            'inversores': {},
            'num_inversores': 0
        }
    
    # Calcular régua para cada inversor
    reguas_inversores = {}
    valores_regua = []
    
    for equipment_id in equipamentos_skid:
        resultado = calcular_regua_inversor(df, equipment_id)
        
        if resultado['irradiancia_ref_inversor'] > 0:
            reguas_inversores[equipment_id] = resultado
            valores_regua.append(resultado['irradiancia_ref_inversor'])
    
    if not valores_regua:
        logger.warning(f"Skid {skid_id or skid_name}: Nenhum inversor com régua válida")
        return {
            'irradiancia_ref_skid': 0.0,
            'inversores': reguas_inversores,
            'num_inversores': len(equipamentos_skid)
        }
    
    # Calcular MEDIANA das medianas dos inversores
    irradiancia_ref_skid = np.median(valores_regua)
    
    logger.info(
        f"Skid {skid_id or skid_name}: Régua calculada = {irradiancia_ref_skid:.2f} W/m² "
        f"(mediana de {len(valores_regua)} inversores)"
    )
    
    return {
        'irradiancia_ref_skid': float(irradiancia_ref_skid),
        'inversores': reguas_inversores,
        'num_inversores': len(equipamentos_skid)
    }


def calcular_reguas_todos_inversores(df):
    """
    Calcula a régua para todos os inversores no DataFrame.
    
    Args:
        df (pd.DataFrame): DataFrame com dados de todos os inversores
        
    Returns:
        dict: {
            equipment_id: {
                'irradiancia_ref_inversor': float,
                'irradiancias_saturacao_dia': dict,
                'num_dias_com_saturacao': int,
                'num_dias_total': int
            }
        }
    """
    reguas = {}
    
    for equipment_id in df['equipment_id'].unique():
        reguas[equipment_id] = calcular_regua_inversor(df, equipment_id)
    
    return reguas


def calcular_reguas_todos_skids(df, df_relacao_skid):
    """
    Calcula a régua para todos os skids no DataFrame.
    
    Args:
        df (pd.DataFrame): DataFrame com dados de todos os inversores
        df_relacao_skid (pd.DataFrame): DataFrame com relação equipment_id -> skid_id/skid_name
        
    Returns:
        dict: {
            skid_id: {
                'irradiancia_ref_skid': float,
                'inversores': dict,
                'num_inversores': int
            }
        }
    """
    reguas_skids = {}
    
    for skid_id in df_relacao_skid['skid_id'].unique():
        skid_name = df_relacao_skid[
            df_relacao_skid['skid_id'] == skid_id
        ]['skid_name'].iloc[0]
        
        reguas_skids[skid_id] = calcular_regua_skid(
            df, df_relacao_skid, skid_id=skid_id
        )
        reguas_skids[skid_id]['skid_name'] = skid_name
    
    return reguas_skids


def obter_regua_inversor(reguas_dict, equipment_id):
    """
    Obtém a régua de um inversor específico.
    
    Args:
        reguas_dict (dict): Dicionário retornado por calcular_reguas_todos_inversores()
        equipment_id (int): ID do equipamento
        
    Returns:
        float: Irradiância de referência do inversor, ou 0 se não encontrado
    """
    if equipment_id in reguas_dict:
        return reguas_dict[equipment_id].get('irradiancia_ref_inversor', 0.0)
    return 0.0


def obter_regua_skid(reguas_skids_dict, skid_id):
    """
    Obtém a régua de um skid específico.
    
    Args:
        reguas_skids_dict (dict): Dicionário retornado por calcular_reguas_todos_skids()
        skid_id (int): ID do skid
        
    Returns:
        float: Irradiância de referência do skid, ou 0 se não encontrado
    """
    if skid_id in reguas_skids_dict:
        return reguas_skids_dict[skid_id].get('irradiancia_ref_skid', 0.0)
    return 0.0

