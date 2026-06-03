"""
Módulo para Cálculo da Régua de Saturação
==========================================
Identifica a irradiância de referência baseada em SATURAÇÃO REAL dos inversores.

CONCEITO DE SATURAÇÃO:
- Quando active_power >= 249.205 kW (98.5% do nominal), o inversor está saturado
- A irradiância nesse momento é a "régua" que define o limiar de clipping
- Exige 3 pontos consecutivos para confirmar saturação real (evita ruído)

MÉTODO:
1. Para cada dia, localiza o primeiro momento de saturação confirmada
2. Coleta a irradiância desse momento
3. Usa MEDIANA de vários dias para obter régua final (robusta contra outliers)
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

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def filtrar_ruido_inicial(dataframe_dia):
    """
    Remove pontos com dados anômalos antes de analisar saturação.
    
    Critérios de remoção:
    - Potência negativa
    - Irradiância negativa
    - Variação brusca entre amostras (fora do intervalo ±0.15 kW)
    """
    dados = dataframe_dia.copy()
    tamanho_inicial = len(dados)
    
    # Remove potências e irradiâncias negativas
    dados = dados[dados['active_power'] >= 0]
    dados = dados[dados['irradiance'] >= 0]
    
    # Remove variações bruscas de potência (spikes)
    if len(dados) > 1:
        dados = dados.sort_values('date_time')
        dados['delta_potencia'] = dados['active_power'].diff()
        
        mascara_variacao_ok = (
            (dados['delta_potencia'].isna()) |  # Mantém primeiro ponto
            ((dados['delta_potencia'] >= MIN_VARIATION) & 
             (dados['delta_potencia'] <= MAX_VARIATION))
        )
        dados = dados[mascara_variacao_ok]
        dados = dados.drop('delta_potencia', axis=1)
    
    # Remove valores nulos
    dados = dados.dropna(subset=['irradiance', 'active_power'])
    
    pontos_removidos = tamanho_inicial - len(dados)
    if pontos_removidos > 0:
        logger.debug(f"Filtragem: {pontos_removidos} pontos removidos de {tamanho_inicial}")
    
    return dados


def identificar_saturacao_real_dia(dataframe_dia):
    """
    Encontra o primeiro momento de saturação REAL do dia.
    
    Saturação real = 3 pontos consecutivos com active_power >= POTENCIA_MINIMA
    Retorna a irradiância do primeiro ponto da sequência.
    """
    if dataframe_dia.empty:
        return None
    
    dados = dataframe_dia.sort_values('date_time').reset_index(drop=True)
    
    # Procura sequência de 3 pontos consecutivos em saturação
    for i in range(len(dados) - 2):
        sequencia = dados.iloc[i:i+3]
        
        if all(sequencia['active_power'] >= POTENCIA_MINIMA):
            # Saturação confirmada! Retorna irradiância do primeiro ponto
            irradiancia_saturacao = sequencia.iloc[0]['irradiance']
            logger.debug(f"Saturação confirmada: irradiância={irradiancia_saturacao:.2f} W/m²")
            return irradiancia_saturacao
    
    return None


def filtrar_outliers_iqr(valores):
    """
    Remove outliers usando método IQR (Interquartile Range).
    Mantém apenas valores entre Q1-1.5*IQR e Q3+1.5*IQR.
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
        logger.debug(f"IQR: {outliers_removidos} outliers removidos")
    
    return valores_filtrados.tolist()


def calcular_regua_inversor(dataframe_completo, equipment_id, dias_minimos=1):
    """
    Calcula a régua (irradiância de referência) para um inversor específico.
    
    Processo:
    1. Para cada dia, identifica saturação real e coleta irradiância
    2. Remove valores < 600 W/m² (dias nublados)
    3. Remove outliers com IQR
    4. Retorna MEDIANA das irradiâncias válidas
    
    Returns:
        dict: {
            'irradiancia_ref_inversor': float (régua final),
            'irradiancias_saturacao_dia': dict {data: irradiancia},
            'num_dias_com_saturacao': int,
            'num_dias_total': int
        }
    """
    dados_inversor = dataframe_completo[dataframe_completo['equipment_id'] == equipment_id].copy()
    
    if dados_inversor.empty:
        logger.warning(f"Nenhum dado para equipment_id={equipment_id}")
        return {
            'irradiancia_ref_inversor': 0.0,
            'irradiancias_saturacao_dia': {},
            'num_dias_com_saturacao': 0,
            'num_dias_total': 0
        }
    
    # Garante coluna de data
    if 'data' not in dados_inversor.columns:
        dados_inversor['data'] = pd.to_datetime(dados_inversor['date_time']).dt.date
    
    # Coleta irradiância de saturação de cada dia
    irradiancias_por_dia = {}
    
    for data in dados_inversor['data'].unique():
        dados_dia = dados_inversor[dados_inversor['data'] == data].copy()
        dados_dia_filtrado = filtrar_ruido_inicial(dados_dia)
        
        if dados_dia_filtrado.empty:
            continue
        
        irradiancia = identificar_saturacao_real_dia(dados_dia_filtrado)
        if irradiancia is not None:
            irradiancias_por_dia[data] = irradiancia
    
    num_dias_total = len(dados_inversor['data'].unique())
    num_dias_com_saturacao = len(irradiancias_por_dia)
    
    if num_dias_com_saturacao < dias_minimos:
        logger.warning(f"Inversor {equipment_id}: apenas {num_dias_com_saturacao} dias com saturação")
        return {
            'irradiancia_ref_inversor': 0.0,
            'irradiancias_saturacao_dia': irradiancias_por_dia,
            'num_dias_com_saturacao': num_dias_com_saturacao,
            'num_dias_total': num_dias_total
        }
    
    # Filtra valores baixos (dias nublados não servem como referência)
    valores_irradiancia = [v for v in irradiancias_por_dia.values() if v >= 600]
    
    if not valores_irradiancia:
        logger.warning(f"Inversor {equipment_id}: nenhuma irradiância >= 600 W/m²")
        return {
            'irradiancia_ref_inversor': 0.0,
            'irradiancias_saturacao_dia': irradiancias_por_dia,
            'num_dias_com_saturacao': num_dias_com_saturacao,
            'num_dias_total': num_dias_total
        }
    
    # Remove outliers e calcula mediana
    valores_filtrados = filtrar_outliers_iqr(valores_irradiancia)
    
    if not valores_filtrados:
        logger.warning(f"Inversor {equipment_id}: todos valores foram outliers")
        return {
            'irradiancia_ref_inversor': 0.0,
            'irradiancias_saturacao_dia': irradiancias_por_dia,
            'num_dias_com_saturacao': num_dias_com_saturacao,
            'num_dias_total': num_dias_total
        }
    
    # Régua final = mediana (robusta contra outliers)
    regua_final = np.median(valores_filtrados)
    
    logger.info(f"Inversor {equipment_id}: régua = {regua_final:.2f} W/m² (mediana de {len(valores_filtrados)} dias)")
    
    return {
        'irradiancia_ref_inversor': float(regua_final),
        'irradiancias_saturacao_dia': irradiancias_por_dia,
        'num_dias_com_saturacao': num_dias_com_saturacao,
        'num_dias_total': num_dias_total
    }


def calcular_regua_skid(dataframe_completo, df_relacao_skid, skid_id=None, skid_name=None):
    """
    Calcula a régua para um skid (grupo de inversores).
    Usa mediana das réguas de cada inversor do skid.
    """
    # Identifica inversores do skid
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
        return {'irradiancia_ref_skid': 0.0, 'inversores': {}, 'num_inversores': 0}
    
    if not equipamentos_skid:
        logger.warning(f"Nenhum equipamento para skid {skid_id or skid_name}")
        return {'irradiancia_ref_skid': 0.0, 'inversores': {}, 'num_inversores': 0}
    
    # Calcula régua de cada inversor
    reguas_inversores = {}
    valores_regua = []
    
    for equipment_id in equipamentos_skid:
        resultado = calcular_regua_inversor(dataframe_completo, equipment_id)
        
        if resultado['irradiancia_ref_inversor'] > 0:
            reguas_inversores[equipment_id] = resultado
            valores_regua.append(resultado['irradiancia_ref_inversor'])
    
    if not valores_regua:
        logger.warning(f"Skid {skid_id or skid_name}: nenhuma régua válida")
        return {
            'irradiancia_ref_skid': 0.0,
            'inversores': reguas_inversores,
            'num_inversores': len(equipamentos_skid)
        }
    
    # Régua do skid = mediana das réguas dos inversores
    regua_skid = np.median(valores_regua)
    
    logger.info(f"Skid {skid_id or skid_name}: régua = {regua_skid:.2f} W/m² (mediana de {len(valores_regua)} inversores)")
    
    return {
        'irradiancia_ref_skid': float(regua_skid),
        'inversores': reguas_inversores,
        'num_inversores': len(equipamentos_skid)
    }


def calcular_reguas_todos_inversores(dataframe_completo):
    """Calcula a régua para todos os inversores no DataFrame."""
    reguas = {}
    
    for equipment_id in dataframe_completo['equipment_id'].unique():
        reguas[equipment_id] = calcular_regua_inversor(dataframe_completo, equipment_id)
    
    return reguas


def calcular_reguas_todos_skids(dataframe_completo, df_relacao_skid):
    """Calcula a régua para todos os skids."""
    reguas_skids = {}
    
    for skid_id in df_relacao_skid['skid_id'].unique():
        skid_name = df_relacao_skid[
            df_relacao_skid['skid_id'] == skid_id
        ]['skid_name'].iloc[0]
        
        reguas_skids[skid_id] = calcular_regua_skid(
            dataframe_completo, df_relacao_skid, skid_id=skid_id
        )
        reguas_skids[skid_id]['skid_name'] = skid_name
    
    return reguas_skids


def obter_regua_inversor(reguas_dict, equipment_id):
    """Obtém a régua de um inversor específico (0 se não encontrado)."""
    if equipment_id in reguas_dict:
        return reguas_dict[equipment_id].get('irradiancia_ref_inversor', 0.0)
    return 0.0


def obter_regua_skid(reguas_skids_dict, skid_id):
    """Obtém a régua de um skid específico (0 se não encontrado)."""
    if skid_id in reguas_skids_dict:
        return reguas_skids_dict[skid_id].get('irradiancia_ref_skid', 0.0)
    return 0.0
