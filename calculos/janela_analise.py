
"""
Módulo para identificação da janela de análise.
A janela começa quando a potência atinge o mínimo (249.205 kW) e termina às 18h30.
"""

import logging
import pandas as pd
from datetime import time
from config import POTENCIA_MINIMA, HORARIO_FIM_ANALISE, MIN_VARIATION, MAX_VARIATION, LOG_LEVEL, LOG_FORMAT

# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def aplicar_filtro_joelho(df):
    """
    Aplica o filtro do "Joelho" nos dados.
    
    Critérios:
    1. Potência >= POTENCIA_MINIMA (249.205 kW)
    2. Variação (Atual - Anterior) entre MIN_VARIATION (-0.15) e MAX_VARIATION (0.15)
    
    Args:
        df: DataFrame com dados de UM equipamento e UM dia (ordenado por tempo)
        
    Returns:
        pd.DataFrame: Apenas as linhas que satisfazem o critério do joelho.
    """
    # Calcular variação (diferença)
    # diff() calcula elemento atual - anterior
    df['variacao'] = df['active_power'].diff()
    
    # Aplicar filtro
    # Nota: A primeira linha terá variação NaN e será descartada, o que é correto
    # pois não podemos avaliar a variação sem o anterior.
    mask_joelho = (
        (df['active_power'] >= POTENCIA_MINIMA) &
        (df['variacao'] >= MIN_VARIATION) &
        (df['variacao'] <= MAX_VARIATION)
    )
    
    return df[mask_joelho].copy()


def identificar_janela_analise(df):
    """
    Identifica e filtra os dados dentro da janela de análise e aplica o filtro do joelho.
    
    Regras de Negócio:
    1. Início: Primeiro momento do dia onde active_power >= POTENCIA_MINIMA.
       (Tudo antes disso é descartado)
    2. Fim: Fixo às 18:30:00.
    3. Filtro de Validade (Joelho): Dentro desse período, apenas manter linhas onde:
       - active_power >= POTENCIA_MINIMA
       - -0.15 <= (active_power - anterior) <= 0.15
    
    Args:
        df (pd.DataFrame): DataFrame com colunas obrigatórias:
                          - date_time: timestamp dos dados
                          - active_power: potência ativa em kW
                          - equipment_id: ID do equipamento
                          
    Returns:
        pd.DataFrame: DataFrame filtrado contendo apenas os dados VÁLIDOS para análise.
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para identificação de janela.")
            return df
        
        # Garantir que date_time é datetime
        df = df.copy()
        df['date_time'] = pd.to_datetime(df['date_time'])
        
        # Ordenar por equipamento e tempo (crítico para o diff funcionar)
        df = df.sort_values(by=['equipment_id', 'date_time'])
        
        # Extrair data e hora
        df['data'] = df['date_time'].dt.date
        df['hora'] = df['date_time'].dt.time
        
        # Converter horário de fim para time object
        hora_fim = pd.to_datetime(HORARIO_FIM_ANALISE).time()
        
        dfs_validos = []
        
        # Processar por equipamento e por dia
        for equipment_id in df['equipment_id'].unique():
            mascara_equipment = df['equipment_id'] == equipment_id
            df_equip = df[mascara_equipment]
            
            for data in df_equip['data'].unique():
                mascara_dia = df_equip['data'] == data
                dados_dia = df_equip[mascara_dia].copy()
                
                # 1. Encontrar INÍCIO da análise (primeira vez que atinge a mínima)
                # Isso define o "corte inicial"
                dados_potencia_minima = dados_dia[dados_dia['active_power'] >= POTENCIA_MINIMA]
                
                if not dados_potencia_minima.empty:
                    horario_inicio = dados_potencia_minima['date_time'].min()
                    
                    # 2. Recortar Janela Temporal (Início detectado até 18:30)
                    # Nota: Pegamos o dados_dia original para aplicar o corte temporal
                    # para garantir que temos a sequência correta para o diff
                    mask_tempo = (
                        (dados_dia['date_time'] >= horario_inicio) &
                        (dados_dia['hora'] <= hora_fim)
                    )
                    dados_janela = dados_dia[mask_tempo].copy()
                    
                    if not dados_janela.empty:
                        # 3. Janela Temporal Definida
                        # NÃO aplicamos mais o filtro do joelho aqui para o DataFrame principal.
                        # O filtro do joelho será aplicado APENAS no cálculo de energia perdida.
                        # Para energia gerada, usamos todos os dados da janela.
                        
                        dados_janela['dentro_janela'] = True
                        dfs_validos.append(dados_janela)
        
        if not dfs_validos:
            logger.warning("Nenhum dado restou após aplicação da janela temporal.")
            return pd.DataFrame(columns=df.columns)
            
        # Concatenar todos os pedaços válidos
        df_final = pd.concat(dfs_validos)
        
        # Remover colunas auxiliares
        colunas_remover = ['data', 'hora']
        df_final = df_final.drop(columns=[c for c in colunas_remover if c in df_final.columns])
        
        registros_originais = len(df)
        registros_filtrados = len(df_final)
        logger.info(
            f"Janela Temporal aplicada: {registros_filtrados} de {registros_originais} "
            f"registros ({100*registros_filtrados/registros_originais:.1f}%) mantidos."
        )
        
        return df_final
    
    except Exception as e:
        logger.error(f"Erro ao identificar janela de análise: {e}")
        raise


def adicionar_marcadores_dia(df):
    """
    Adiciona colunas auxiliares para facilitar análises por dia.
    
    Args:
        df (pd.DataFrame): DataFrame com coluna date_time.
        
    Returns:
        pd.DataFrame: DataFrame com colunas adicionais:
                     - data: date (apenas a data, sem hora)
                     - dia: int (dia do mês)
                     - mes: int (mês)
                     - ano: int (ano)
    """
    try:
        df = df.copy()
        df['data'] = df['date_time'].dt.date
        df['dia'] = df['date_time'].dt.day
        df['mes'] = df['date_time'].dt.month
        df['ano'] = df['date_time'].dt.year
        
        logger.debug("Marcadores de dia adicionados ao DataFrame.")
        return df
    except Exception as e:
        logger.error(f"Erro ao adicionar marcadores de dia: {e}")
        raise
