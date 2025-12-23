"""
Módulo para cálculo de clipping (energia perdida) usando RÉGUA BASEADA EM SATURAÇÃO REAL.

NOVO MÉTODO (Baseado em Saturação Real):
- Usa a régua (irradiancia_ref_skid) calculada exclusivamente a partir de saturação real
- Para cada ponto, calcula o excedente de irradiância acima da régua
- Converte excedente em potência perdida usando coef_angular = POTENCIA_NOMINAL / irradiancia_ref_skid
- Soma a energia perdida ao longo do dia

MÉTODO ANTERIOR REMOVIDO:
- ❌ Clipping ratio baseado em P10
- ❌ Cálculo baseado em percentis
- ❌ Regressão linear OLS
"""

import logging
import pandas as pd
import numpy as np
import os
from config import (
    POTENCIA_NOMINAL, 
    POTENCIA_MINIMA, 
    INTERVALO_DADOS_MINUTOS,
    LOG_LEVEL, 
    LOG_FORMAT,
    DEBUG_LOG_FILE
)
from calculos.energia import calcular_energia_gerada


# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


# Variável global para o logger do debugger
_debug_logger = None

# Variáveis globais para configuração do debugger
_DEBUG_USINA_ATUAL = None
_DEBUG_ANO_ATUAL = None
_DEBUG_MES_ATUAL = None

def configurar_debugger_usina(usina_id, ano, mes):
    """
    Configura o debugger para usar a usina, ano e mês que estão sendo processados.
    """
    global _DEBUG_USINA_ATUAL, _DEBUG_ANO_ATUAL, _DEBUG_MES_ATUAL
    _DEBUG_USINA_ATUAL = int(usina_id)
    _DEBUG_ANO_ATUAL = int(ano)
    _DEBUG_MES_ATUAL = int(mes)

def resetar_logger_debugger():
    """
    Reseta o logger do debugger para garantir que o arquivo seja sobrescrito.
    Deve ser chamado no início de cada nova execução (nova usina).
    """
    global _debug_logger
    _debug_logger = None

def obter_logger_debugger():
    """
    Cria e retorna um logger específico para o debugger que escreve em arquivo.
    O arquivo é sobrescrito a cada nova execução.
    """
    global _debug_logger
    
    if _debug_logger is not None:
        return _debug_logger
    
    _debug_logger = logging.getLogger('debugger_clipping')
    _debug_logger.setLevel(logging.DEBUG)
    
    # Remover handlers existentes para evitar duplicação
    _debug_logger.handlers = []
    
    # Criar handler de arquivo que sobrescreve o arquivo anterior
    try:
        # Garantir que o diretório existe
        log_dir = os.path.dirname(DEBUG_LOG_FILE) if os.path.dirname(DEBUG_LOG_FILE) else '.'
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)
        
        # Criar handler que sobrescreve o arquivo (mode='w')
        file_handler = logging.FileHandler(DEBUG_LOG_FILE, mode='w', encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        
        # Formato simples para o debugger (sem timestamp, apenas a mensagem)
        formatter = logging.Formatter('%(message)s')
        file_handler.setFormatter(formatter)
        
        _debug_logger.addHandler(file_handler)
        _debug_logger.propagate = False  # Não propagar para o logger raiz
        
        # Forçar flush imediato para garantir que os dados sejam escritos
        file_handler.flush()
        
    except Exception as e:
        logger.warning(f"Erro ao criar arquivo de log do debugger: {e}")
    
    return _debug_logger


def debug_print(mensagem, debug_logger=None):
    """
    Escreve mensagem apenas no arquivo de log do debugger (não imprime no terminal).
    """
    # Escrever apenas no arquivo de log
    if debug_logger is None:
        debug_logger = obter_logger_debugger()
    
    debug_logger.debug(mensagem)
    
    # Forçar flush em todos os handlers para garantir que os dados sejam escritos imediatamente
    for handler in debug_logger.handlers:
        if hasattr(handler, 'flush'):
            handler.flush()


def calcular_energia_perdida(df, parametros_regressao_dict=None):
    """
    Calcula a energia perdida por clipping usando o NOVO MÉTODO baseado em saturação real.
    
    ALGORITMO PONTO A PONTO:
    
    Para cada timestamp:
    1. Obter irradiancia_ref_saturacao (régua) calculada a partir de saturação real
    2. Calcular excedente: irradiancia_excedente = irradiancia - irradiancia_ref_saturacao
    3. Se excedente <= 0: sem clipping (potencia_perdida = 0)
    4. Se excedente > 0:
       - coef_angular = POTENCIA_NOMINAL / irradiancia_ref_saturacao
       - potencia_perdida = irradiancia_excedente * coef_angular
       - energia_perdida_kWh = potencia_perdida * (tempo_intervalo / 60)
    5. Somar todas as energias perdidas do dia
    
    Args:
        df (pd.DataFrame): DataFrame na janela de análise.
                          Colunas obrigatórias:
                          - active_power: potência ativa em kW
                          - irradiance: irradiância em W/m²
                          - equipment_id: ID do equipamento
                          - data: data da medição (opcional, pode ser derivada)
                          
        parametros_regressao_dict: (Obrigatório) Dicionário com parâmetros de régua.
                                   Estrutura: {equipment_id: {data: {
                                       'coef_angular': float,
                                       'irradiancia_ref_saturacao': float,
                                       ...
                                   }}}
                          
    Returns:
        float: Energia perdida total em kWh
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para cálculo de energia perdida.")
            return 0.0
        
        df = df.copy()
        
        # Garantir que temos equipment_id e data
        if 'data' not in df.columns:
            if 'date_time' in df.columns:
                df['data'] = pd.to_datetime(df['date_time']).dt.date
            else:
                logger.error("DataFrame sem coluna 'data' ou 'date_time'.")
                return 0.0
        
        # Verificar se recebemos os parâmetros de régua
        if parametros_regressao_dict is None:
            logger.error("Dicionário de parâmetros de régua é obrigatório para cálculo de clipping.")
            return 0.0

        # Importar função para obter parâmetros
        from calculos.irradiancia_referencia import obter_parametro_regressao
        
        # Obter parâmetros de regressão para cada linha
        equip_ids = df['equipment_id'].unique()
        datas = df['data'].unique()
        
        # Otimização: se for apenas um equipamento/dia, pegar valores únicos
        if len(equip_ids) == 1 and len(datas) == 1:
            equip_id = equip_ids[0]
            data = datas[0]
            
            irradiancia_sat = obter_parametro_regressao(
                parametros_regressao_dict, equip_id, data, 'irradiancia_ref_saturacao'
            )
            coef_angular = obter_parametro_regressao(
                parametros_regressao_dict, equip_id, data, 'coef_angular'
            )
            
            df['irradiancia_ref_saturacao'] = irradiancia_sat
            df['coef_angular'] = coef_angular
        else:
            # Caso genérico: aplicar para cada linha
            df['irradiancia_ref_saturacao'] = df.apply(
                lambda row: obter_parametro_regressao(
                    parametros_regressao_dict, row['equipment_id'], row['data'], 
                    'irradiancia_ref_saturacao'
                ),
                axis=1
            )
            df['coef_angular'] = df.apply(
                lambda row: obter_parametro_regressao(
                    parametros_regressao_dict, row['equipment_id'], row['data'], 
                    'coef_angular'
                ),
                axis=1
            )
        
        # Calcular excedente de irradiância
        # Excedente = Irradiância atual - Irradiância de saturação
        # Se negativo, não há excedente (clipping = 0)
        df['irradiancia_excedente'] = df['irradiance'] - df['irradiancia_ref_saturacao']
        df['irradiancia_excedente'] = df['irradiancia_excedente'].clip(lower=0)
        
        # VALIDAÇÃO CRÍTICA: Só calcular clipping se:
        # 1. Active Power >= POTENCIA_MINIMA (249.205 kW) - Inversor está gerando
        # 2. Irradiância >= Irradiância de Saturação - Há excedente de irradiância
        # Se active_power = 0 mas irradiância > 0, há problema no inversor (não é clipping!)
        df['validacao_clipping'] = (
            (df['active_power'] >= POTENCIA_MINIMA) & 
            (df['irradiance'] >= df['irradiancia_ref_saturacao'])
        )
        
        # Calcular potência perdida SOMENTE quando validação passar
        # Potência Perdida = Excedente de Irradiância * Coeficiente Angular
        df['potencia_perdida'] = np.where(
            df['validacao_clipping'],
            df['irradiancia_excedente'] * df['coef_angular'],
            0.0
        )
        
        # Calcular energia perdida por ponto
        # Energia (kWh) = Potência (kW) * Tempo (horas)
        # Para intervalo de 5 min: tempo = 5/60 = 1/12 horas
        tempo_horas = INTERVALO_DADOS_MINUTOS / 60.0
        df['energia_perdida_kWh'] = df['potencia_perdida'] * tempo_horas
        
        # Somar energia perdida total
        energia_perdida_total = df['energia_perdida_kWh'].sum()
        
        logger.debug(f"Energia perdida calculada (Método Saturação Real): {energia_perdida_total:.2f} kWh")
        
        #------------------------------------------ DEBUG: Análise de Perda (Configurável) ------------------------------------------
        # CONFIGURAÇÃO DO DEBUGGER
        DEBUG_ATIVO = True
        DEBUG_DATA_ALVO = '2025-05-03'  # Formato: YYYY-MM-DD (dia específico para debug detalhado)
        
        # Usar usina atual se configurada, senão usar valor padrão
        DEBUG_USINA_ID = _DEBUG_USINA_ATUAL if _DEBUG_USINA_ATUAL is not None else 34
        
        # Obter logger do debugger (escreve em arquivo)
        debug_logger = obter_logger_debugger()
        
        try:
            # Sempre escrever no log que o debugger foi ativado
            debug_print(f"\n[DEBUGGER CLIPPING] Procurando dados para: Data={DEBUG_DATA_ALVO}, Usina={DEBUG_USINA_ID}", debug_logger)
            
            if DEBUG_ATIVO and 'date_time' in df.columns:
                # Filtrar por data e usina
                mask_debug = df['date_time'].astype(str).str.contains(DEBUG_DATA_ALVO)
                df_debug = df[mask_debug]
                
                debug_print(f"[DEBUGGER CLIPPING] Registros encontrados após filtro de data: {len(df_debug)}", debug_logger)
                
                # Filtrar por usina se power_station_id estiver disponível
                if 'power_station_id' in df_debug.columns:
                    df_debug = df_debug[df_debug['power_station_id'] == DEBUG_USINA_ID]
                    debug_print(f"[DEBUGGER CLIPPING] Registros encontrados após filtro de usina: {len(df_debug)}", debug_logger)
                
                if not df_debug.empty:
                    # Obter informações de skids e equipamentos
                    from database.consultas import obter_relacao_equipment_skid, obter_nome_usina
                    try:
                        df_rel = obter_relacao_equipment_skid()
                        # Tentar obter usina_id do DataFrame ou usar valor padrão
                        usina_id = df_debug['power_station_id'].iloc[0] if 'power_station_id' in df_debug.columns else (
                            df_debug['usina_id'].iloc[0] if 'usina_id' in df_debug.columns else DEBUG_USINA_ID
                        )
                        nome_usina = obter_nome_usina(usina_id)
                    except Exception:
                        nome_usina = f"Usina ID {DEBUG_USINA_ID}"
                    
                    # Processar por equipamento (para mostrar todos os skids)
                    if 'equipment_id' in df_debug.columns:
                        equipamentos_unicos = df_debug['equipment_id'].unique()
                        
                        for equip_id_debug in equipamentos_unicos:
                            df_equip_debug = df_debug[df_debug['equipment_id'] == equip_id_debug].copy()
                            
                            if df_equip_debug.empty:
                                continue
                            
                            # Obter informações do equipamento e skid
                            try:
                                skid_info = df_rel[df_rel['equipment_id'] == equip_id_debug]
                                if not skid_info.empty:
                                    nome_skid = skid_info['skid_name'].iloc[0]
                                    nome_equip = skid_info['equipment_name'].iloc[0]
                                else:
                                    nome_skid = "Não encontrado"
                                    nome_equip = f"ID {equip_id_debug}"
                            except Exception:
                                nome_skid = "Erro ao buscar Skid"
                                nome_equip = f"ID {equip_id_debug}"
                            
                            # Obter parâmetros da regressão
                            data_debug = df_equip_debug['data'].iloc[0] if 'data' in df_equip_debug.columns else None
                            
                            if data_debug is None:
                                continue
                            
                            coef_ang = obter_parametro_regressao(
                                parametros_regressao_dict, equip_id_debug, data_debug, 'coef_angular'
                            )
                            irrad_sat = obter_parametro_regressao(
                                parametros_regressao_dict, equip_id_debug, data_debug, 'irradiancia_ref_saturacao'
                            )
                            
                            # CABEÇALHO SIMPLIFICADO
                            debug_print("\n" + "="*80, debug_logger)
                            debug_print(f" DEBUG CLIPPING", debug_logger)
                            debug_print("="*80, debug_logger)
                            debug_print(f"Usina:    {nome_usina}", debug_logger)
                            debug_print(f"Data:     {DEBUG_DATA_ALVO}", debug_logger)
                            debug_print(f"Inversor: {nome_equip}", debug_logger)
                            debug_print(f"Skid:     {nome_skid}", debug_logger)
                            
                            # Estatísticas de validação
                            if 'validacao_clipping' in df_equip_debug.columns:
                                pontos_validos = df_equip_debug['validacao_clipping'].sum()
                                pontos_rejeitados = len(df_equip_debug) - pontos_validos
                                debug_print(f"\nPontos válidos:    {pontos_validos}", debug_logger)
                                debug_print(f"Pontos rejeitados: {pontos_rejeitados}", debug_logger)
                                
                                # Identificar pontos problemáticos (irradiância alta mas power baixo)
                                problematicos = df_equip_debug[
                                    (df_equip_debug['active_power'] < POTENCIA_MINIMA) & 
                                    (df_equip_debug['irradiance'] >= irrad_sat)
                                ]
                            
                            # Filtrar apenas pontos com clipping
                            df_com_clipping = df_equip_debug[df_equip_debug['energia_perdida_kWh'] > 0].copy()
                            
                            if not df_com_clipping.empty:
                                debug_print(f"\n{'='*80}", debug_logger)
                                debug_print(f"PONTOS COM CLIPPING DETECTADO: {len(df_com_clipping)} pontos", debug_logger)
                                debug_print(f"{'='*80}", debug_logger)
                                
                                # Colunas para mostrar
                                cols_show = [
                                    'date_time', 'active_power', 'irradiance', 
                                    'irradiancia_ref_saturacao', 'irradiancia_excedente',
                                    'validacao_clipping', 'potencia_perdida', 'energia_perdida_kWh'
                                ]
                                cols_show = [c for c in cols_show if c in df_com_clipping.columns]
                                
                                debug_print(df_com_clipping[cols_show].to_string(index=False), debug_logger)
                            else:
                                debug_print(f"\n{'='*80}", debug_logger)
                                debug_print(f"Nenhum ponto com clipping detectado neste inversor.", debug_logger)
                                debug_print(f"{'='*80}", debug_logger)
                            
                            # Resumo do equipamento
                            soma_potencia_perdida_equip = df_equip_debug['potencia_perdida'].sum()
                            energia_perdida_equip = df_equip_debug['energia_perdida_kWh'].sum()
                            
                            debug_print(f"\n{'='*80}", debug_logger)
                            debug_print(f"RESUMO DO INVERSOR", debug_logger)
                            debug_print(f"{'='*80}", debug_logger)
                            debug_print(f"Soma da Potência Perdida:     {soma_potencia_perdida_equip:.2f} kW", debug_logger)
                            debug_print(f"Energia Perdida Total:        {energia_perdida_equip:.4f} kWh", debug_logger)
                            debug_print(f"  └─ Cálculo: {soma_potencia_perdida_equip:.2f} kW * ({INTERVALO_DADOS_MINUTOS}/60) h = {energia_perdida_equip:.4f} kWh", debug_logger)
                            
                            debug_print("="*80 + "\n", debug_logger)
                        
                        # Resumo geral do dia (todos os equipamentos)
                        debug_print("\n" + "="*80, debug_logger)
                        debug_print(f"RESUMO GERAL DO DIA - TODOS OS SKIDS", debug_logger)
                        debug_print("="*80, debug_logger)
                        soma_potencia_perdida_total = df_debug['potencia_perdida'].sum()
                        energia_perdida_total_dia = df_debug['energia_perdida_kWh'].sum()
                        debug_print(f"Usina:                    {nome_usina}", debug_logger)
                        debug_print(f"Data:                     {DEBUG_DATA_ALVO}", debug_logger)
                        debug_print(f"Total de Equipamentos:    {len(equipamentos_unicos)}", debug_logger)
                        debug_print(f"Soma da Potência Perdida: {soma_potencia_perdida_total:.2f} kW", debug_logger)
                        debug_print(f"Energia Perdida Total:     {energia_perdida_total_dia:.4f} kWh", debug_logger)
                        debug_print(f"  └─ Cálculo: {soma_potencia_perdida_total:.2f} kW * ({INTERVALO_DADOS_MINUTOS}/60) h = {energia_perdida_total_dia:.4f} kWh", debug_logger)
                        debug_print("="*80 + "\n", debug_logger)
        except Exception as e:
            debug_print(f"Erro no debug de clipping: {e}", debug_logger)
            import traceback
            traceback.print_exc()
        # ---------------------------------------------------------------------------------------------------------------
        
        return energia_perdida_total
    
    except Exception as e:
        logger.error(f"Erro ao calcular energia perdida: {e}")
        raise


def calcular_metricas_por_equipamento_dia(df, parametros_regressao_dict, df_dados_brutos=None):
    """
    Calcula todas as métricas agregadas por equipamento e por dia.
    
    IMPORTANTE: Para energia gerada, usa df_dados_brutos (sem filtros) se fornecido.
    Caso contrário, usa df (que pode ter filtros aplicados).
    
    Args:
        df (pd.DataFrame): DataFrame com dados filtrados (para energia perdida e outras métricas)
        parametros_regressao_dict (dict): Dicionário com parâmetros de regressão
        df_dados_brutos (pd.DataFrame, optional): DataFrame com TODOS os dados brutos (sem filtros)
                                                 para cálculo de energia gerada
        
    Returns:
        pd.DataFrame: DataFrame com métricas por equipamento/dia:
                     - equipment_id: ID do equipamento
                     - data: data (date)
                     - irradiancia_media_wm2: irradiância média em W/m²
                     - potencia_media_kw: potência média em kW
                     - energia_gerada_kwh: energia gerada em kWh (calculada com dados brutos)
                     - energia_perdida_kwh: energia perdida por clipping em kWh
                     - percentual_perda: (energia_perdida / energia_gerada) * 100
                     - irradiancia_ref_saturacao: irradiância de saturação (W/m²)
                     - r_squared: qualidade do modelo de regressão
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para cálculo de métricas.")
            return pd.DataFrame()
        
        # Garantir que temos a coluna de data
        df = df.copy()
        if 'data' not in df.columns:
            df['data'] = pd.to_datetime(df['date_time']).dt.date
        
        # Preparar dados brutos se fornecidos
        df_brutos = None
        if df_dados_brutos is not None and not df_dados_brutos.empty:
            df_brutos = df_dados_brutos.copy()
            if 'data' not in df_brutos.columns:
                df_brutos['data'] = pd.to_datetime(df_brutos['date_time']).dt.date
        
        from calculos.irradiancia_referencia import obter_parametro_regressao
        
        resultados = []
        
        # IMPORTANTE: Para energia gerada, devemos processar TODOS os equipamentos e dias dos dados brutos
        # Para energia perdida e outras métricas, usamos apenas os dados filtrados (que passaram pela janela)
        
        # Determinar quais equipamentos e dias processar
        if df_brutos is not None and not df_brutos.empty:
            # Usar dados brutos para determinar quais equipamentos/dias processar (para energia gerada)
            # Isso garante que TODOS os dias sejam processados, mesmo que não tenham passado pela janela de análise
            equipamentos_para_processar = df_brutos['equipment_id'].unique()
        else:
            # Fallback: usar dados filtrados se dados brutos não disponíveis
            equipamentos_para_processar = df['equipment_id'].unique()
        
        # Processar por equipamento
        for equipment_id in equipamentos_para_processar:
            # Dados filtrados (para energia perdida e outras métricas)
            mascara_equipment = df['equipment_id'] == equipment_id
            dados_equipment = df[mascara_equipment]
            
            # Dados brutos (para energia gerada)
            dados_brutos_equipment = None
            if df_brutos is not None and not df_brutos.empty:
                mascara_brutos_equipment = df_brutos['equipment_id'] == equipment_id
                dados_brutos_equipment = df_brutos[mascara_brutos_equipment]
            
            # Processar por dia - usar dados brutos para determinar quais dias processar
            if dados_brutos_equipment is not None and not dados_brutos_equipment.empty:
                dias_para_processar = dados_brutos_equipment['data'].unique()
            else:
                dias_para_processar = dados_equipment['data'].unique()
            
            for data in dias_para_processar:
                # Dados filtrados do dia (para energia perdida e outras métricas)
                mascara_dia = dados_equipment['data'] == data
                dados_dia = dados_equipment[mascara_dia].copy()
                
                # Dados brutos do dia (para energia gerada)
                dados_brutos_dia = None
                if dados_brutos_equipment is not None and not dados_brutos_equipment.empty:
                    mascara_brutos_dia = dados_brutos_equipment['data'] == data
                    dados_brutos_dia = dados_brutos_equipment[mascara_brutos_dia].copy()
                
                # DEBUG: Mostrar dados brutos do mês (TODOS os dias)
                DEBUG_ATIVO_METRICAS = True
                DEBUG_MOSTRAR_TODOS_DIAS = True  # Mostrar tabelas de TODOS os dias do mês
                DEBUG_DATA_METRICAS = '2025-05-03'  # Dia específico para debug detalhado (se DEBUG_MOSTRAR_TODOS_DIAS = False)
                
                # Usar usina atual se configurada, senão usar valor padrão
                DEBUG_USINA_METRICAS = _DEBUG_USINA_ATUAL if _DEBUG_USINA_ATUAL is not None else 34
                
                # Obter logger do debugger (mesmo usado no clipping)
                debug_logger_metricas = obter_logger_debugger()
                
                if DEBUG_ATIVO_METRICAS:
                    # Converter data para string no formato YYYY-MM-DD
                    if hasattr(data, 'strftime'):
                        data_str = data.strftime('%Y-%m-%d')
                    elif hasattr(data, '__str__'):
                        data_str = str(data)
                    else:
                        data_str = str(data)
                    
                    # Verificar se devemos mostrar (todos os dias OU dia específico)
                    mostrar_tabela = False
                    if DEBUG_MOSTRAR_TODOS_DIAS:
                        # Mostrar todos os dias do mês
                        mostrar_tabela = True
                    elif DEBUG_DATA_METRICAS in data_str or data_str == DEBUG_DATA_METRICAS:
                        # Mostrar apenas o dia específico
                        mostrar_tabela = True
                    
                    if mostrar_tabela:
                        if dados_brutos_dia is not None and not dados_brutos_dia.empty:
                            # Verificar se é a usina correta
                            usina_ok = False
                            usina_id_encontrada = None
                            
                            if 'power_station_id' in dados_brutos_dia.columns:
                                usina_id_encontrada = dados_brutos_dia['power_station_id'].iloc[0]
                                if usina_id_encontrada == DEBUG_USINA_METRICAS:
                                    usina_ok = True
                            elif 'usina_id' in dados_brutos_dia.columns:
                                usina_id_encontrada = dados_brutos_dia['usina_id'].iloc[0]
                                if usina_id_encontrada == DEBUG_USINA_METRICAS:
                                    usina_ok = True
                            
                            # Se não encontrou coluna de usina, assumir que é a correta (pode estar filtrado antes)
                            if usina_id_encontrada is None:
                                usina_ok = True
                            
                            # Mostrar tabela mesmo se usina não corresponder (para ver todos os dados do mês)
                            if DEBUG_MOSTRAR_TODOS_DIAS or usina_ok:
                                debug_print("\n" + "="*100, debug_logger_metricas)
                                debug_print(f" DEBUG ENERGIA GERADA - DADOS BRUTOS", debug_logger_metricas)
                                debug_print("="*100, debug_logger_metricas)
                                debug_print(f"Usina ID:     {DEBUG_USINA_METRICAS}", debug_logger_metricas)
                                debug_print(f"Data:         {data_str}", debug_logger_metricas)
                                debug_print(f"Equipamento: {equipment_id}", debug_logger_metricas)
                                debug_print(f"Total de registros brutos: {len(dados_brutos_dia)}", debug_logger_metricas)
                                debug_print(f"\n{'='*100}", debug_logger_metricas)
                                debug_print("TABELA DE DADOS BRUTOS (usados para calcular energia gerada):", debug_logger_metricas)
                                debug_print(f"{'='*100}", debug_logger_metricas)
                                
                                # Mostrar colunas principais
                                cols_show_brutos = [
                                    'date_time', 'equipment_id', 'active_power', 'irradiance', 
                                    'power_station_id'
                                ]
                                cols_show_brutos = [c for c in cols_show_brutos if c in dados_brutos_dia.columns]
                                
                                # Mostrar TABELA COMPLETA de todos os registros
                                debug_print(dados_brutos_dia[cols_show_brutos].to_string(index=False), debug_logger_metricas)
                                
                                # Estatísticas
                                soma_potencia_bruta = dados_brutos_dia['active_power'].fillna(0).sum()
                                energia_calculada_bruta = soma_potencia_bruta / 12.0
                                
                                debug_print(f"\n{'='*100}", debug_logger_metricas)
                                debug_print("ESTATÍSTICAS DOS DADOS BRUTOS:", debug_logger_metricas)
                                debug_print(f"{'='*100}", debug_logger_metricas)
                                debug_print(f"Soma de active_power (kW):     {soma_potencia_bruta:.2f}", debug_logger_metricas)
                                debug_print(f"Energia Gerada (kWh):          {energia_calculada_bruta:.4f}", debug_logger_metricas)
                                debug_print(f"  └─ Cálculo: {soma_potencia_bruta:.2f} / 12 = {energia_calculada_bruta:.4f} kWh", debug_logger_metricas)
                                debug_print(f"Valores null em active_power:  {dados_brutos_dia['active_power'].isna().sum()}", debug_logger_metricas)
                                debug_print(f"Valores zero em active_power:  {(dados_brutos_dia['active_power'] == 0).sum()}", debug_logger_metricas)
                                debug_print(f"Valores negativos:              {(dados_brutos_dia['active_power'] < 0).sum()}", debug_logger_metricas)
                                debug_print("="*100 + "\n", debug_logger_metricas)
                            else:
                                debug_print(f"[DEBUGGER ENERGIA GERADA] Usina não corresponde. Esperado: {DEBUG_USINA_METRICAS}, Encontrado: {usina_id_encontrada}", debug_logger_metricas)
                        else:
                            debug_print(f"[DEBUGGER ENERGIA GERADA] Nenhum dado bruto encontrado para Data={data_str}, Equipamento={equipment_id}", debug_logger_metricas)
                    else:
                        debug_print(f"[DEBUGGER ENERGIA GERADA] Data não corresponde. Esperado: {DEBUG_DATA_METRICAS}, Encontrado: {data_str}", debug_logger_metricas)
                
                # Calcular energia gerada usando DADOS BRUTOS (TODOS os registros do dia, sem filtros)
                if dados_brutos_dia is not None and not dados_brutos_dia.empty:
                    energia_gerada = calcular_energia_gerada(dados_brutos_dia)
                elif not dados_dia.empty:
                    # Fallback: usar dados filtrados se dados brutos não disponíveis
                    energia_gerada = calcular_energia_gerada(dados_dia)
                else:
                    # Se não há dados nem brutos nem filtrados, energia gerada é 0
                    energia_gerada = 0.0
                
                # Calcular métricas básicas (usando dados filtrados, se disponíveis)
                if not dados_dia.empty:
                    irradiancia_media = dados_dia['irradiance'].mean()
                    potencia_media = dados_dia['active_power'].mean()
                    # Calcular energia perdida (usando dados filtrados)
                    energia_perdida = calcular_energia_perdida(dados_dia, parametros_regressao_dict)
                else:
                    # Se não há dados filtrados, usar valores padrão
                    irradiancia_media = 0.0
                    potencia_media = 0.0
                    energia_perdida = 0.0
                
                # Calcular percentual de perda
                if energia_gerada > 0:
                    percentual_perda = (energia_perdida / energia_gerada) * 100
                else:
                    percentual_perda = 0.0
                
                # Obter parâmetros de regressão (pode não existir se não houver dados filtrados)
                irrad_sat = obter_parametro_regressao(
                    parametros_regressao_dict, equipment_id, data, 'irradiancia_ref_saturacao'
                )
                r2 = obter_parametro_regressao(
                    parametros_regressao_dict, equipment_id, data, 'r_squared'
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
                    'r_squared': r2
                })
        
        df_resultado = pd.DataFrame(resultados)
        logger.info(f"Métricas por equipamento/dia calculadas: {len(df_resultado)} registros.")
        return df_resultado
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas por equipamento/dia: {e}")
        raise


def calcular_metricas_total_dia(df, parametros_regressao_dict, df_dados_brutos=None):
    """
    Calcula métricas totais por dia (agregando todos os equipamentos).
    
    Args:
        df (pd.DataFrame): DataFrame com dados filtrados
        parametros_regressao_dict (dict): Dicionário com parâmetros de regressão
        df_dados_brutos (pd.DataFrame, optional): DataFrame com dados brutos para energia gerada
        
    Returns:
        pd.DataFrame: DataFrame com métricas totais por dia
    """
    try:
        # Calcular métricas por equipamento/dia primeiro (passando dados brutos)
        df_por_equipment = calcular_metricas_por_equipamento_dia(df, parametros_regressao_dict, df_dados_brutos)
        
        # Agregar por dia
        df_total = df_por_equipment.groupby('data').agg({
            'irradiancia_media_wm2': 'mean',  # Média das médias
            'potencia_media_kw': 'sum',  # Soma das potências médias (potência total)
            'energia_gerada_kwh': 'sum',  # Soma simples de todas as energias geradas
            'energia_perdida_kwh': 'sum',  # Soma simples de todas as energias perdidas
            'irradiancia_ref_saturacao': 'mean',  # Média das saturações
            'r_squared': 'mean'  # Média dos R²
        }).reset_index()
        
        # Recalcular percentual de perda
        df_total['percentual_perda'] = (
            df_total['energia_perdida_kwh'] / df_total['energia_gerada_kwh'] * 100
        ).fillna(0)
        
        logger.info(f"Métricas totais por dia calculadas: {len(df_total)} dias.")
        return df_total
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas totais por dia: {e}")
        raise


def calcular_metricas_por_skid_dia(df, parametros_regressao_dict, df_relacao_skid, df_dados_brutos=None):
    """
    Calcula métricas agregadas por skid e por dia.
    
    Args:
        df (pd.DataFrame): DataFrame com dados filtrados
        parametros_regressao_dict (dict): Dicionário com parâmetros de regressão
        df_relacao_skid (pd.DataFrame): DataFrame com relação equipment_id -> skid_id
        df_dados_brutos (pd.DataFrame, optional): DataFrame com dados brutos para energia gerada
        
    Returns:
        pd.DataFrame: DataFrame com métricas por skid/dia
    """
    try:
        # Calcular métricas por equipamento/dia primeiro (passando dados brutos)
        df_metricas = calcular_metricas_por_equipamento_dia(df, parametros_regressao_dict, df_dados_brutos)
        
        # Fazer merge com relação de skids
        df_com_skid = df_metricas.merge(
            df_relacao_skid[['equipment_id', 'skid_id', 'skid_name']], 
            on='equipment_id', 
            how='left'
        )
        
        # Agregar por skid e data
        df_por_skid = df_com_skid.groupby(['skid_id', 'skid_name', 'data']).agg({
            'irradiancia_media_wm2': 'mean',
            'potencia_media_kw': 'sum',
            'energia_gerada_kwh': 'sum',  # Soma simples de todas as energias geradas
            'energia_perdida_kwh': 'sum',  # Soma simples de todas as energias perdidas
            'irradiancia_ref_saturacao': 'mean',
            'r_squared': 'mean'
        }).reset_index()
        
        # Recalcular percentual de perda
        df_por_skid['percentual_perda'] = (
            df_por_skid['energia_perdida_kwh'] / df_por_skid['energia_gerada_kwh'] * 100
        ).fillna(0)
        
        logger.info(f"Métricas por skid/dia calculadas: {len(df_por_skid)} registros.")
        return df_por_skid
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas por skid/dia: {e}")
        raise


def calcular_metricas_mensais(df_metricas_diarias):
    """
    Agrega métricas diárias para cálculo mensal.
    
    Args:
        df_metricas_diarias (pd.DataFrame): DataFrame com métricas diárias
        
    Returns:
        pd.DataFrame: DataFrame com métricas mensais agregadas
    """
    try:
        if df_metricas_diarias.empty:
            logger.warning("DataFrame vazio recebido para cálculo de métricas mensais.")
            return pd.DataFrame()
        
        # Determinar colunas de agregação
        colunas_excluidas = [
            'data', 'irradiancia_media_wm2', 'potencia_media_kw', 
            'energia_gerada_kwh', 'energia_perdida_kwh', 'percentual_perda',
            'irradiancia_ref_saturacao', 'r_squared'
        ]
        colunas_group = [col for col in df_metricas_diarias.columns 
                        if col not in colunas_excluidas]
        
        # Preparar dicionário de agregação
        agg_dict = {
            'irradiancia_media_wm2': 'mean',
            'potencia_media_kw': 'mean',
            'energia_gerada_kwh': 'sum',
            'energia_perdida_kwh': 'sum'
        }
        
        # Adicionar agregação para métricas de regressão se existirem
        if 'irradiancia_ref_saturacao' in df_metricas_diarias.columns:
            agg_dict['irradiancia_ref_saturacao'] = 'mean'
        if 'r_squared' in df_metricas_diarias.columns:
            agg_dict['r_squared'] = 'mean'
        
        # Preservar colunas de identificação
        if 'inversor_numero' in df_metricas_diarias.columns:
            if 'inversor_numero' in colunas_group:
                colunas_group.remove('inversor_numero')
            agg_dict['inversor_numero'] = 'first'
        
        if 'equipment_name' in df_metricas_diarias.columns:
            if 'equipment_name' in colunas_group:
                colunas_group.remove('equipment_name')
            agg_dict['equipment_name'] = 'first'
        
        if not colunas_group:
            # Se não há colunas para agrupar, agregar tudo
            df_mensal = pd.DataFrame([{
                'irradiancia_media_wm2': df_metricas_diarias['irradiancia_media_wm2'].mean(),
                'potencia_media_kw': df_metricas_diarias['potencia_media_kw'].mean(),
                'energia_gerada_kwh': df_metricas_diarias['energia_gerada_kwh'].sum(),
                'energia_perdida_kwh': df_metricas_diarias['energia_perdida_kwh'].sum()
            }])
            
            # Adicionar métricas de regressão se existirem
            if 'irradiancia_ref_saturacao' in df_metricas_diarias.columns:
                df_mensal['irradiancia_ref_saturacao'] = df_metricas_diarias['irradiancia_ref_saturacao'].mean()
            if 'r_squared' in df_metricas_diarias.columns:
                df_mensal['r_squared'] = df_metricas_diarias['r_squared'].mean()
            
            # Adicionar identificadores se existirem
            if 'inversor_numero' in df_metricas_diarias.columns:
                df_mensal['inversor_numero'] = df_metricas_diarias['inversor_numero'].iloc[0] if len(df_metricas_diarias) > 0 else None
            if 'equipment_name' in df_metricas_diarias.columns:
                df_mensal['equipment_name'] = df_metricas_diarias['equipment_name'].iloc[0] if len(df_metricas_diarias) > 0 else None
        else:
            # Agregar por grupos
            df_mensal = df_metricas_diarias.groupby(colunas_group).agg(agg_dict).reset_index()
        
        # Recalcular percentual de perda
        df_mensal['percentual_perda'] = (
            df_mensal['energia_perdida_kwh'] / df_mensal['energia_gerada_kwh'] * 100
        ).fillna(0)
        
        logger.info(f"Métricas mensais calculadas: {len(df_mensal)} registros.")
        return df_mensal
    
    except Exception as e:
        logger.error(f"Erro ao calcular métricas mensais: {e}")
        raise
