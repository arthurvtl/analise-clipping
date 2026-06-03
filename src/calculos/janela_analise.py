"""
Módulo para Identificação da Janela de Análise
==============================================
Define o período diário onde a análise de clipping é válida:
- INÍCIO: Primeiro momento em que potência >= 249.205 kW (saturação)
- FIM: Fixo às 18:30 (após esse horário, irradiância insuficiente para clipping)
"""

import logging
import pandas as pd
from config import POTENCIA_MINIMA, HORARIO_FIM_ANALISE, LOG_LEVEL, LOG_FORMAT

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def identificar_janela_analise(dataframe_medicoes):
    """
    Filtra os dados para manter apenas os registros dentro da janela de análise.
    
    Regras:
    1. INÍCIO: Primeiro momento do dia onde active_power >= POTENCIA_MINIMA
    2. FIM: Fixo às 18:30:00 (HORARIO_FIM_ANALISE)
    
    Args:
        dataframe_medicoes (pd.DataFrame): DataFrame com colunas:
            - date_time: timestamp das medições
            - active_power: potência ativa em kW
            - equipment_id: ID do inversor
                           
    Returns:
        pd.DataFrame: DataFrame filtrado contendo apenas dados dentro da janela
    """
    try:
        if dataframe_medicoes.empty:
            logger.warning("DataFrame vazio recebido para identificação de janela.")
            return dataframe_medicoes
        
        dados = dataframe_medicoes.copy()
        dados['date_time'] = pd.to_datetime(dados['date_time'])
        
        # Ordena por equipamento e tempo (necessário para processamento sequencial)
        dados = dados.sort_values(by=['equipment_id', 'date_time'])
        
        # Extrai data e hora para filtros
        dados['data'] = dados['date_time'].dt.date
        dados['hora'] = dados['date_time'].dt.time
        
        hora_fim = pd.to_datetime(HORARIO_FIM_ANALISE).time()
        
        dados_na_janela = []
        
        # Processa cada inversor separadamente
        for equipment_id in dados['equipment_id'].unique():
            dados_inversor = dados[dados['equipment_id'] == equipment_id]
            
            # Processa cada dia do inversor
            for data in dados_inversor['data'].unique():
                dados_dia = dados_inversor[dados_inversor['data'] == data].copy()
                
                # Encontra o primeiro momento em que atingiu saturação
                dados_saturacao = dados_dia[dados_dia['active_power'] >= POTENCIA_MINIMA]
                
                if not dados_saturacao.empty:
                    horario_inicio = dados_saturacao['date_time'].min()
                    
                    # Recorta: desde a primeira saturação até 18:30
                    mascara_janela = (
                        (dados_dia['date_time'] >= horario_inicio) &
                        (dados_dia['hora'] <= hora_fim)
                    )
                    dados_janela = dados_dia[mascara_janela].copy()
                    
                    if not dados_janela.empty:
                        dados_janela['dentro_janela'] = True
                        dados_na_janela.append(dados_janela)
        
        if not dados_na_janela:
            logger.warning("Nenhum dado restou após aplicação da janela temporal.")
            return pd.DataFrame(columns=dataframe_medicoes.columns)
            
        resultado = pd.concat(dados_na_janela)
        
        # Remove colunas auxiliares
        resultado = resultado.drop(columns=['data', 'hora'], errors='ignore')
        
        registros_originais = len(dataframe_medicoes)
        registros_filtrados = len(resultado)
        percentual = 100 * registros_filtrados / registros_originais if registros_originais > 0 else 0
        
        logger.info(f"Janela aplicada: {registros_filtrados}/{registros_originais} registros ({percentual:.1f}%)")
        
        return resultado
    
    except Exception as e:
        logger.error(f"Erro ao identificar janela de análise: {e}")
        raise


def adicionar_marcadores_dia(dataframe_medicoes):
    """
    Adiciona colunas auxiliares para análises diárias.
    
    Args:
        dataframe_medicoes (pd.DataFrame): DataFrame com coluna date_time
        
    Returns:
        pd.DataFrame: DataFrame com colunas adicionais:
            - data: apenas a data (sem hora)
            - dia, mes, ano: componentes separados
    """
    try:
        dados = dataframe_medicoes.copy()
        dados['data'] = dados['date_time'].dt.date
        dados['dia'] = dados['date_time'].dt.day
        dados['mes'] = dados['date_time'].dt.month
        dados['ano'] = dados['date_time'].dt.year
        
        logger.debug("Marcadores de dia adicionados ao DataFrame.")
        return dados
    except Exception as e:
        logger.error(f"Erro ao adicionar marcadores de dia: {e}")
        raise
