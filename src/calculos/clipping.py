"""
Módulo para Cálculo de Clipping (Energia Perdida)
==================================================
Calcula a energia que foi perdida quando o inversor atingiu saturação.

CONCEITO DE CLIPPING:
- Quando irradiância > régua de saturação, o inversor "corta" a energia excedente
- Essa energia cortada é a "energia perdida por clipping"
- Afeta diretamente a eficiência e receita da usina solar

ALGORITMO:
1. Para cada ponto de tempo, verifica se há excedente de irradiância
2. Excedente = irradiância atual - irradiância de saturação (régua)
3. Potência perdida = excedente × coef_angular
4. Energia perdida = potência perdida × tempo (5 min convertido em horas)
"""

import logging
import pandas as pd
import numpy as np
from config import (
    POTENCIA_NOMINAL, 
    POTENCIA_MINIMA, 
    INTERVALO_DADOS_MINUTOS,
    LOG_LEVEL, 
    LOG_FORMAT
)
from calculos.energia import calcular_energia_gerada

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def calcular_energia_perdida(dataframe_medicoes, parametros_regua):
    """
    Calcula energia perdida por clipping usando régua de saturação.
    
    Algoritmo ponto-a-ponto:
    1. Excedente = irradiância - régua (só positivo conta)
    2. Valida: só calcula se potência >= POTENCIA_MINIMA (inversor gerando)
    3. Potência perdida = excedente × coeficiente angular
    4. Energia perdida = potência × (5 min / 60 min)
    
    Args:
        dataframe_medicoes: DataFrame com active_power, irradiance, equipment_id
        parametros_regua: Dict de calcular_irradiancia_referencia_diaria()
        
    Returns:
        float: Energia perdida total em kWh
    """
    try:
        if dataframe_medicoes.empty:
            logger.warning("DataFrame vazio para cálculo de energia perdida.")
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
            logger.error("Parâmetros de régua são obrigatórios.")
            return 0.0

        from calculos.irradiancia_referencia import obter_parametro_regressao
        
        # Obtém régua e coeficiente para cada linha
        equipamentos = dados['equipment_id'].unique()
        datas = dados['data'].unique()
        
        # Otimização: se apenas um equipamento/dia, usa valores únicos
        if len(equipamentos) == 1 and len(datas) == 1:
            equip_id = equipamentos[0]
            data = datas[0]
            
            irradiancia_saturacao = obter_parametro_regressao(
                parametros_regua, equip_id, data, 'irradiancia_ref_saturacao'
            )
            coef_angular = obter_parametro_regressao(
                parametros_regua, equip_id, data, 'coef_angular'
            )
            
            dados['irradiancia_ref_saturacao'] = irradiancia_saturacao
            dados['coef_angular'] = coef_angular
        else:
            # Caso genérico: aplica para cada linha
            dados['irradiancia_ref_saturacao'] = dados.apply(
                lambda row: obter_parametro_regressao(
                    parametros_regua, row['equipment_id'], row['data'], 
                    'irradiancia_ref_saturacao'
                ),
                axis=1
            )
            dados['coef_angular'] = dados.apply(
                lambda row: obter_parametro_regressao(
                    parametros_regua, row['equipment_id'], row['data'], 
                    'coef_angular'
                ),
                axis=1
            )
        
        # Calcula excedente de irradiância (só positivo conta)
        dados['irradiancia_excedente'] = dados['irradiance'] - dados['irradiancia_ref_saturacao']
        dados['irradiancia_excedente'] = dados['irradiancia_excedente'].clip(lower=0)
        
        # Validação: só calcula clipping se inversor está gerando em saturação
        dados['clipping_valido'] = (
            (dados['active_power'] >= POTENCIA_MINIMA) & 
            (dados['irradiance'] >= dados['irradiancia_ref_saturacao'])
        )
        
        # Potência perdida = excedente × coeficiente
        dados['potencia_perdida'] = np.where(
            dados['clipping_valido'],
            dados['irradiancia_excedente'] * dados['coef_angular'],
            0.0
        )
        
        # Energia = potência × tempo (5 min = 1/12 hora)
        tempo_horas = INTERVALO_DADOS_MINUTOS / 60.0
        dados['energia_perdida_kwh'] = dados['potencia_perdida'] * tempo_horas
        
        energia_total_perdida = dados['energia_perdida_kwh'].sum()
        
        logger.debug(f"Energia perdida: {energia_total_perdida:.2f} kWh")
        return energia_total_perdida
    
    except Exception as e:
        logger.error(f"Erro ao calcular energia perdida: {e}")
        raise


def calcular_metricas_por_equipamento_dia(dataframe_filtrado, parametros_regua, dataframe_bruto=None):
    """
    Calcula métricas agregadas por equipamento e dia.
    
    IMPORTANTE:
    - Energia GERADA usa dataframe_bruto (todos os dados do dia, sem filtros)
    - Energia PERDIDA usa dataframe_filtrado (dados na janela de análise)
    
    Returns:
        pd.DataFrame: Métricas com colunas equipment_id, data, energia_gerada_kwh,
                      energia_perdida_kwh, percentual_perda, etc.
    """
    try:
        if dataframe_filtrado.empty:
            logger.warning("DataFrame vazio para métricas.")
            return pd.DataFrame()
        
        dados_filtrado = dataframe_filtrado.copy()
        if 'data' not in dados_filtrado.columns:
            dados_filtrado['data'] = pd.to_datetime(dados_filtrado['date_time']).dt.date
        
        # Prepara dados brutos se fornecidos
        dados_bruto = None
        if dataframe_bruto is not None and not dataframe_bruto.empty:
            dados_bruto = dataframe_bruto.copy()
            if 'data' not in dados_bruto.columns:
                dados_bruto['data'] = pd.to_datetime(dados_bruto['date_time']).dt.date
        
        from calculos.irradiancia_referencia import obter_parametro_regressao
        
        resultados = []
        
        # Determina equipamentos e dias a processar
        if dados_bruto is not None and not dados_bruto.empty:
            equipamentos = dados_bruto['equipment_id'].unique()
        else:
            equipamentos = dados_filtrado['equipment_id'].unique()
        
        for equipment_id in equipamentos:
            # Dados filtrados (para energia perdida)
            dados_equip_filtrado = dados_filtrado[dados_filtrado['equipment_id'] == equipment_id]
            
            # Dados brutos (para energia gerada)
            dados_equip_bruto = None
            if dados_bruto is not None and not dados_bruto.empty:
                dados_equip_bruto = dados_bruto[dados_bruto['equipment_id'] == equipment_id]
            
            # Determina dias a processar
            if dados_equip_bruto is not None and not dados_equip_bruto.empty:
                dias = dados_equip_bruto['data'].unique()
            else:
                dias = dados_equip_filtrado['data'].unique()
            
            for data in dias:
                # Dados filtrados do dia
                dados_dia_filtrado = dados_equip_filtrado[dados_equip_filtrado['data'] == data].copy()
                
                # Dados brutos do dia
                dados_dia_bruto = None
                if dados_equip_bruto is not None and not dados_equip_bruto.empty:
                    dados_dia_bruto = dados_equip_bruto[dados_equip_bruto['data'] == data].copy()
                
                # Energia gerada: usa dados BRUTOS (sem filtros)
                if dados_dia_bruto is not None and not dados_dia_bruto.empty:
                    energia_gerada = calcular_energia_gerada(dados_dia_bruto)
                elif not dados_dia_filtrado.empty:
                    energia_gerada = calcular_energia_gerada(dados_dia_filtrado)
                else:
                    energia_gerada = 0.0
                
                # Métricas do dia filtrado
                if not dados_dia_filtrado.empty:
                    irradiancia_media = dados_dia_filtrado['irradiance'].mean()
                    potencia_media = dados_dia_filtrado['active_power'].mean()
                    energia_perdida = calcular_energia_perdida(dados_dia_filtrado, parametros_regua)
                else:
                    irradiancia_media = 0.0
                    potencia_media = 0.0
                    energia_perdida = 0.0
                
                # Percentual de perda
                percentual_perda = (energia_perdida / energia_gerada * 100) if energia_gerada > 0 else 0.0
                
                # Parâmetros da régua
                irrad_sat = obter_parametro_regressao(
                    parametros_regua, equipment_id, data, 'irradiancia_ref_saturacao'
                )
                r_squared = obter_parametro_regressao(
                    parametros_regua, equipment_id, data, 'r_squared'
                )
                
                resultados.append({
                    'equipment_id': equipment_id,
                    'data': data,
                    'irradiancia_media_wm2': irradiancia_media,
                    'potencia_media_kw': potencia_media,
                    'energia_gerada_kwh': energia_gerada,
                    'energia_perdida_kwh': energia_perdida,
                    'percentual_perda': percentual_perda,
                    'irradiancia_ref_saturacao': irrad_sat,
                    'r_squared': r_squared
                })
        
        df_resultado = pd.DataFrame(resultados)
        logger.info(f"Métricas por equipamento/dia: {len(df_resultado)} registros.")
        return df_resultado
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas por equipamento/dia: {e}")
        raise


def calcular_metricas_total_dia(dataframe_filtrado, parametros_regua, dataframe_bruto=None):
    """
    Calcula métricas totais por dia (agrega todos os equipamentos).
    """
    try:
        # Calcula por equipamento primeiro
        df_por_equip = calcular_metricas_por_equipamento_dia(
            dataframe_filtrado, parametros_regua, dataframe_bruto
        )
        
        # Agrega por dia
        df_total = df_por_equip.groupby('data').agg({
            'irradiancia_media_wm2': 'mean',
            'potencia_media_kw': 'sum',
            'energia_gerada_kwh': 'sum',
            'energia_perdida_kwh': 'sum',
            'irradiancia_ref_saturacao': 'mean',
            'r_squared': 'mean'
        }).reset_index()
        
        # Recalcula percentual
        df_total['percentual_perda'] = (
            df_total['energia_perdida_kwh'] / df_total['energia_gerada_kwh'] * 100
        ).fillna(0)
        
        logger.info(f"Métricas totais por dia: {len(df_total)} dias.")
        return df_total
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas totais: {e}")
        raise


def calcular_metricas_por_skid_dia(dataframe_filtrado, parametros_regua, df_relacao_skid, dataframe_bruto=None):
    """
    Calcula métricas agregadas por skid e dia.
    """
    try:
        # Calcula por equipamento primeiro
        df_metricas = calcular_metricas_por_equipamento_dia(
            dataframe_filtrado, parametros_regua, dataframe_bruto
        )
        
        # Junta com relação de skids
        df_com_skid = df_metricas.merge(
            df_relacao_skid[['equipment_id', 'skid_id', 'skid_name']], 
            on='equipment_id', 
            how='left'
        )
        
        # Agrega por skid e dia
        df_por_skid = df_com_skid.groupby(['skid_id', 'skid_name', 'data']).agg({
            'irradiancia_media_wm2': 'mean',
            'potencia_media_kw': 'sum',
            'energia_gerada_kwh': 'sum',
            'energia_perdida_kwh': 'sum',
            'irradiancia_ref_saturacao': 'mean',
            'r_squared': 'mean'
        }).reset_index()
        
        # Recalcula percentual
        df_por_skid['percentual_perda'] = (
            df_por_skid['energia_perdida_kwh'] / df_por_skid['energia_gerada_kwh'] * 100
        ).fillna(0)
        
        logger.info(f"Métricas por skid/dia: {len(df_por_skid)} registros.")
        return df_por_skid
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas por skid: {e}")
        raise


def calcular_metricas_mensais(df_metricas_diarias):
    """
    Agrega métricas diárias para cálculo mensal.
    """
    try:
        if df_metricas_diarias.empty:
            logger.warning("DataFrame vazio para métricas mensais.")
            return pd.DataFrame()
        
        # Colunas para excluir da agregação (são agregadas especificamente)
        colunas_metricas = [
            'data', 'irradiancia_media_wm2', 'potencia_media_kw', 
            'energia_gerada_kwh', 'energia_perdida_kwh', 'percentual_perda',
            'irradiancia_ref_saturacao', 'r_squared'
        ]
        colunas_group = [col for col in df_metricas_diarias.columns if col not in colunas_metricas]
        
        # Configuração de agregação
        agg_dict = {
            'irradiancia_media_wm2': 'mean',
            'potencia_media_kw': 'mean',
            'energia_gerada_kwh': 'sum',
            'energia_perdida_kwh': 'sum'
        }
        
        if 'irradiancia_ref_saturacao' in df_metricas_diarias.columns:
            agg_dict['irradiancia_ref_saturacao'] = 'mean'
        if 'r_squared' in df_metricas_diarias.columns:
            agg_dict['r_squared'] = 'mean'
        
        # Preserva identificadores
        if 'inversor_numero' in df_metricas_diarias.columns:
            if 'inversor_numero' in colunas_group:
                colunas_group.remove('inversor_numero')
            agg_dict['inversor_numero'] = 'first'
        
        if 'equipment_name' in df_metricas_diarias.columns:
            if 'equipment_name' in colunas_group:
                colunas_group.remove('equipment_name')
            agg_dict['equipment_name'] = 'first'
        
        if not colunas_group:
            # Sem colunas para agrupar: agrega tudo
            df_mensal = pd.DataFrame([{
                'irradiancia_media_wm2': df_metricas_diarias['irradiancia_media_wm2'].mean(),
                'potencia_media_kw': df_metricas_diarias['potencia_media_kw'].mean(),
                'energia_gerada_kwh': df_metricas_diarias['energia_gerada_kwh'].sum(),
                'energia_perdida_kwh': df_metricas_diarias['energia_perdida_kwh'].sum()
            }])
            
            if 'irradiancia_ref_saturacao' in df_metricas_diarias.columns:
                df_mensal['irradiancia_ref_saturacao'] = df_metricas_diarias['irradiancia_ref_saturacao'].mean()
            if 'r_squared' in df_metricas_diarias.columns:
                df_mensal['r_squared'] = df_metricas_diarias['r_squared'].mean()
            
            if 'inversor_numero' in df_metricas_diarias.columns:
                df_mensal['inversor_numero'] = df_metricas_diarias['inversor_numero'].iloc[0] if len(df_metricas_diarias) > 0 else None
            if 'equipment_name' in df_metricas_diarias.columns:
                df_mensal['equipment_name'] = df_metricas_diarias['equipment_name'].iloc[0] if len(df_metricas_diarias) > 0 else None
        else:
            df_mensal = df_metricas_diarias.groupby(colunas_group).agg(agg_dict).reset_index()
        
        # Recalcula percentual
        df_mensal['percentual_perda'] = (
            df_mensal['energia_perdida_kwh'] / df_mensal['energia_gerada_kwh'] * 100
        ).fillna(0)
        
        logger.info(f"Métricas mensais: {len(df_mensal)} registros.")
        return df_mensal
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas mensais: {e}")
        raise
