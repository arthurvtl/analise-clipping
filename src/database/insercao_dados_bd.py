"""
Módulo para Inserção de Dados de Clipping no Banco de Dados
============================================================
Executa UPSERT (INSERT ou UPDATE) nas tabelas generation, 
generation_inverter e generation_skid.

TABELAS ATUALIZADAS:
- generation_inverter: clipping por inversor
- generation_skid: clipping por skid
- generation: clipping total da usina
"""

import logging
from sqlalchemy import text
from database.conexao import criar_engine
from config import LOG_LEVEL, LOG_FORMAT

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def upsert_generation_inverter(lista_registros):
    """
    Atualiza colunas de clipping na tabela generation_inverter.
    
    Campos atualizados:
    - clipping_losses (kWh)
    - poa_irradiation_clipping (Wh/m²)
    
    NOTA: Apenas UPDATE, não INSERT. Registros devem existir previamente.
    
    Args:
        lista_registros: Lista de dicts com power_station_id, equipment_id, 
                         date_time, clipping_losses, poa_irradiation_clipping
                         
    Returns:
        int: Número de registros atualizados
    """
    if not lista_registros:
        logger.info("Nenhum registro para atualizar em generation_inverter.")
        return 0
    
    query = text("""
        UPDATE generation_inverter 
        SET clipping_losses = :clipping_losses,
            poa_irradiation_clipping = :poa_irradiation_clipping
        WHERE power_station_id = :power_station_id 
          AND equipment_id = :equipment_id 
          AND date_time = :date_time
    """)
    
    try:
        engine = criar_engine()
        with engine.begin() as conexao:
            for registro in lista_registros:
                conexao.execute(query, registro)
        
        logger.info(f"UPSERT generation_inverter: {len(lista_registros)} registros processados.")
        return len(lista_registros)
    
    except Exception as e:
        logger.error(f"Erro no UPSERT generation_inverter: {e}")
        raise


def upsert_generation_skid(lista_registros):
    """
    Atualiza colunas de clipping na tabela generation_skid.
    
    Campos atualizados:
    - clipping_losses (kWh)
    - poa_irradiation_clipping (Wh/m²)
    
    NOTA: Apenas UPDATE, não INSERT. Registros devem existir previamente.
    
    Args:
        lista_registros: Lista de dicts com power_station_id, equipment_id, skid_id,
                         date_time, clipping_losses, poa_irradiation_clipping
                         
    Returns:
        int: Número de registros atualizados
    """
    if not lista_registros:
        logger.info("Nenhum registro para atualizar em generation_skid.")
        return 0
    
    query = text("""
        UPDATE generation_skid 
        SET clipping_losses = :clipping_losses,
            poa_irradiation_clipping = :poa_irradiation_clipping
        WHERE power_station_id = :power_station_id 
          AND equipment_id = :equipment_id 
          AND date_time = :date_time
    """)
    
    try:
        engine = criar_engine()
        with engine.begin() as conexao:
            for registro in lista_registros:
                conexao.execute(query, registro)
        
        logger.info(f"UPSERT generation_skid: {len(lista_registros)} registros processados.")
        return len(lista_registros)
    
    except Exception as e:
        logger.error(f"Erro no UPSERT generation_skid: {e}")
        raise


def upsert_generation(lista_registros):
    """
    Atualiza colunas de clipping na tabela generation.
    
    Campos atualizados:
    - clipping_losses (kWh)
    - poa_irradiation_clipping (Wh/m²)
    
    NOTA: Apenas UPDATE, não INSERT. Registros devem existir previamente.
    
    Args:
        lista_registros: Lista de dicts com power_station_id, date_time,
                         clipping_losses, poa_irradiation_clipping
                         
    Returns:
        int: Número de registros atualizados
    """
    if not lista_registros:
        logger.info("Nenhum registro para atualizar em generation.")
        return 0
    
    query = text("""
        UPDATE generation 
        SET clipping_losses = :clipping_losses,
            poa_irradiation_clipping = :poa_irradiation_clipping
        WHERE power_station_id = :power_station_id 
          AND date_time = :date_time
    """)
    
    try:
        engine = criar_engine()
        with engine.begin() as conexao:
            for registro in lista_registros:
                conexao.execute(query, registro)
        
        logger.info(f"UPSERT generation: {len(lista_registros)} registros processados.")
        return len(lista_registros)
    
    except Exception as e:
        logger.error(f"Erro no UPSERT generation: {e}")
        raise


def executar_insercoes_clipping(power_station_id, df_metricas_inversor, df_metricas_skid, 
                                 df_metricas_total, relacao_skid, dados_filtrados=None, 
                                 parametros_regua=None):
    """
    Função principal que coordena todas as inserções de clipping no BD.
    
    Executa UPSERT em:
    1. generation_inverter (por inversor)
    2. generation_skid (por skid)
    3. generation (total da usina)
    
    Args:
        power_station_id: ID da usina
        df_metricas_inversor: DataFrame com métricas por inversor
        df_metricas_skid: DataFrame com métricas por skid
        df_metricas_total: DataFrame com métricas totais
        relacao_skid: DataFrame com relação equipment-skid
        dados_filtrados: DataFrame com dados filtrados (para calcular poa_irradiation_clipping)
        parametros_regua: Dict com parâmetros da régua (para calcular poa_irradiation_clipping)
        
    Returns:
        dict: Resumo das inserções {tabela: quantidade}
    """
    from database.logicas_insercoes import (
        calcular_metricas_completas_para_bd,
        preparar_dados_inversor,
        preparar_dados_skid,
        preparar_dados_usina
    )
    
    resultado = {
        'generation_inverter': 0,
        'generation_skid': 0,
        'generation': 0,
        'sucesso': True,
        'erro': None
    }
    
    try:
        logger.info(f"Iniciando inserções de clipping para usina {power_station_id}...")
        
        # Se temos dados_filtrados e parametros_regua, calcula métricas completas
        # incluindo poa_irradiation_clipping
        if dados_filtrados is not None and parametros_regua is not None:
            df_metricas_completas = calcular_metricas_completas_para_bd(
                dados_filtrados, parametros_regua
            )
            
            if not df_metricas_completas.empty:
                # Usa as métricas completas para inversores
                registros_inversor = preparar_dados_inversor(
                    df_metricas_completas, power_station_id, relacao_skid
                )
                
                # Prepara dados para skid
                registros_skid = preparar_dados_skid(
                    df_metricas_completas, power_station_id, relacao_skid
                )
                
                # Prepara dados para usina
                registros_usina = preparar_dados_usina(
                    df_metricas_completas, power_station_id
                )
            else:
                # Fallback: usa os DataFrames já calculados
                registros_inversor = preparar_dados_inversor(
                    df_metricas_inversor, power_station_id, relacao_skid
                )
                registros_skid = preparar_dados_skid(
                    df_metricas_inversor, power_station_id, relacao_skid
                )
                registros_usina = preparar_dados_usina(
                    df_metricas_total, power_station_id
                )
        else:
            # Usa os DataFrames já calculados (sem poa_irradiation_clipping)
            registros_inversor = preparar_dados_inversor(
                df_metricas_inversor, power_station_id, relacao_skid
            )
            registros_skid = preparar_dados_skid(
                df_metricas_inversor, power_station_id, relacao_skid
            )
            registros_usina = preparar_dados_usina(
                df_metricas_total, power_station_id
            )
        
        # Executa UPSERTs
        resultado['generation_inverter'] = upsert_generation_inverter(registros_inversor)
        resultado['generation_skid'] = upsert_generation_skid(registros_skid)
        resultado['generation'] = upsert_generation(registros_usina)
        
        total = (resultado['generation_inverter'] + 
                 resultado['generation_skid'] + 
                 resultado['generation'])
        
        logger.info(f"Inserções concluídas: {total} registros processados.")
        
    except Exception as e:
        resultado['sucesso'] = False
        resultado['erro'] = str(e)
        logger.error(f"Erro nas inserções de clipping: {e}")
    
    return resultado

