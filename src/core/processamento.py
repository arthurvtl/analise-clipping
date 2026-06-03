"""
Modulo de Processamento de Clipping
====================================
Funcao orquestradora principal para processamento de clipping.

USO:
    from core.processamento import processar_clipping
    
    resultado = processar_clipping(
        id_usina=5,
        data_inicio=date(2025, 3, 1),
        data_fim=date(2025, 3, 15)
    )
"""

import logging
import pandas as pd
import sys
import os
from datetime import date
from typing import Dict, Any, Optional, Tuple

# Adiciona o diretorio pai ao path para permitir imports dos modulos do projeto
_current_dir = os.path.dirname(os.path.abspath(__file__))
_parent_dir = os.path.dirname(_current_dir)
if _parent_dir not in sys.path:
    sys.path.insert(0, _parent_dir)

from database.consultas import (
    obter_dados_potencia,
    obter_relacao_equipment_skid
)
from database.insercao_dados_bd import executar_insercoes_clipping
from calculos.janela_analise import identificar_janela_analise, adicionar_marcadores_dia
from calculos.irradiancia_referencia import calcular_irradiancia_referencia_diaria
from calculos.clipping import (
    calcular_metricas_por_equipamento_dia,
    calcular_metricas_total_dia,
    calcular_metricas_por_skid_dia
)
from config import LOG_LEVEL, LOG_FORMAT

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


class ResultadoProcessamento:
    """Classe para armazenar os resultados do processamento."""
    
    def __init__(self):
        self.sucesso: bool = False
        self.erro: Optional[str] = None
        self.metricas_por_inversor: Optional[pd.DataFrame] = None
        self.metricas_por_skid: Optional[pd.DataFrame] = None
        self.metricas_totais: Optional[pd.DataFrame] = None
        self.dados_janela: Optional[pd.DataFrame] = None
        self.dados_brutos: Optional[pd.DataFrame] = None
        self.parametros_regua: Optional[Dict] = None
        self.relacao_skid: Optional[pd.DataFrame] = None
        self.resultado_bd: Optional[Dict] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Converte resultado para dicionario."""
        return {
            'sucesso': self.sucesso,
            'erro': self.erro,
            'metricas_por_inversor': self.metricas_por_inversor,
            'metricas_por_skid': self.metricas_por_skid,
            'metricas_totais': self.metricas_totais,
            'resultado_bd': self.resultado_bd
        }


def carregar_dados(id_usina: int, data_inicio: date, data_fim: date) -> Tuple[
    Optional[pd.DataFrame], 
    Optional[Dict], 
    Optional[pd.DataFrame], 
    Optional[pd.DataFrame]
]:
    """
    Carrega e processa dados do banco de dados.
    
    Args:
        id_usina: ID da usina (power_station_id)
        data_inicio: Data inicial do periodo
        data_fim: Data final do periodo
        
    Returns:
        Tupla com (dados_janela, parametros_regua, relacao_skid, dados_brutos)
        Retorna (None, None, None, None) se nao houver dados
    """
    try:
        # Extrai ano e mes da data_inicio
        ano = data_inicio.year
        mes = data_inicio.month
        
        logger.info(f"Carregando dados para usina {id_usina}, periodo {data_inicio} a {data_fim}")
        
        # Carrega dados brutos de potencia
        dados_brutos = obter_dados_potencia(id_usina, ano, mes, data_inicio, data_fim)
        
        if dados_brutos.empty:
            logger.warning(f"Nenhum dado encontrado para usina {id_usina} no periodo especificado")
            return None, None, None, None
        
        # Aplica janela de analise
        dados_janela = identificar_janela_analise(dados_brutos)
        dados_janela = adicionar_marcadores_dia(dados_janela)
        
        # Calcula regua de saturacao
        parametros_regua = calcular_irradiancia_referencia_diaria(dados_janela)
        
        # Adiciona coluna de irradiancia de referencia
        def extrair_regua(row, metrica='irradiancia_ref_saturacao'):
            equip_id, data = row['equipment_id'], row['data']
            if equip_id in parametros_regua and data in parametros_regua[equip_id]:
                dados = parametros_regua[equip_id][data]
                return dados.get(metrica, 0) if isinstance(dados, dict) else dados
            return 0
        
        if 'data' not in dados_janela.columns:
            dados_janela['data'] = pd.to_datetime(dados_janela['date_time']).dt.date
        
        dados_janela['irradiancia_referencia'] = dados_janela.apply(
            lambda row: extrair_regua(row, 'irradiancia_ref_saturacao'), axis=1
        )
        
        # Carrega relacao inversores-skids
        relacao_skid = obter_relacao_equipment_skid()
        
        logger.info(f"Dados carregados: {len(dados_brutos)} registros brutos, {len(dados_janela)} na janela")
        
        return dados_janela, parametros_regua, relacao_skid, dados_brutos
    
    except Exception as e:
        logger.error(f"Erro ao carregar dados: {e}")
        raise


def calcular_metricas(
    dados_janela: pd.DataFrame,
    dados_brutos: pd.DataFrame,
    parametros_regua: Dict,
    relacao_skid: pd.DataFrame
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Calcula todas as metricas de clipping.
    
    Args:
        dados_janela: DataFrame com dados na janela de analise
        dados_brutos: DataFrame com todos os dados
        parametros_regua: Dict com parametros da regua de saturacao
        relacao_skid: DataFrame com relacao equipment-skid
        
    Returns:
        Tupla com (metricas_por_inversor, metricas_por_skid, metricas_totais)
    """
    logger.info("Calculando metricas de clipping...")
    
    # Calcula metricas por inversor
    metricas_por_inversor = calcular_metricas_por_equipamento_dia(
        dados_janela, parametros_regua, dados_brutos
    )
    
    # Calcula metricas totais por dia
    metricas_totais = calcular_metricas_total_dia(
        dados_janela, parametros_regua, dados_brutos
    )
    
    # Calcula metricas por skid
    metricas_por_skid = calcular_metricas_por_skid_dia(
        dados_janela, parametros_regua, relacao_skid, dados_brutos
    )
    
    # Adiciona informacoes do inversor as metricas
    if not metricas_por_inversor.empty and 'equipment_id' in metricas_por_inversor.columns:
        metricas_por_inversor = metricas_por_inversor.merge(
            relacao_skid[['equipment_id', 'inversor_numero', 'equipment_name']],
            on='equipment_id', how='left'
        )
        metricas_por_inversor['inversor_numero'] = metricas_por_inversor['inversor_numero'].fillna(
            metricas_por_inversor['equipment_id']
        ).astype(int)
        
        # Adiciona irradiancia de referencia
        def extrair_valor_regua(val, metrica='irradiancia_ref_saturacao'):
            if isinstance(val, dict):
                return val.get(metrica, 0)
            return val if isinstance(val, (int, float)) else 0
        
        metricas_por_inversor['irradiancia_referencia'] = metricas_por_inversor.apply(
            lambda row: extrair_valor_regua(
                parametros_regua.get(row['equipment_id'], {}).get(row['data'], 0),
                'irradiancia_ref_saturacao'
            ),
            axis=1
        )
    
    logger.info(f"Metricas calculadas: {len(metricas_por_inversor)} por inversor, "
                f"{len(metricas_por_skid)} por skid, {len(metricas_totais)} totais")
    
    return metricas_por_inversor, metricas_por_skid, metricas_totais


def salvar_no_banco(
    id_usina: int,
    metricas_por_inversor: pd.DataFrame,
    metricas_por_skid: pd.DataFrame,
    metricas_totais: pd.DataFrame,
    relacao_skid: pd.DataFrame,
    dados_janela: pd.DataFrame,
    parametros_regua: Dict
) -> Dict[str, Any]:
    """
    Salva os dados de clipping no banco de dados.
    
    Args:
        id_usina: ID da usina
        metricas_por_inversor: DataFrame com metricas por inversor
        metricas_por_skid: DataFrame com metricas por skid
        metricas_totais: DataFrame com metricas totais
        relacao_skid: DataFrame com relacao equipment-skid
        dados_janela: DataFrame com dados na janela
        parametros_regua: Dict com parametros da regua
        
    Returns:
        Dict com resultado das insercoes
    """
    logger.info(f"Salvando dados no banco para usina {id_usina}...")
    
    resultado = executar_insercoes_clipping(
        power_station_id=id_usina,
        df_metricas_inversor=metricas_por_inversor,
        df_metricas_skid=metricas_por_skid,
        df_metricas_total=metricas_totais,
        relacao_skid=relacao_skid,
        dados_filtrados=dados_janela,
        parametros_regua=parametros_regua
    )
    
    if resultado['sucesso']:
        total = (resultado['generation_inverter'] + 
                 resultado['generation_skid'] + 
                 resultado['generation'])
        logger.info(f"Dados salvos com sucesso: {total} registros atualizados")
    else:
        logger.error(f"Erro ao salvar no banco: {resultado['erro']}")
    
    return resultado


def processar_clipping(
    id_usina: int,
    data_inicio: date,
    data_fim: date,
    salvar_bd: bool = True
) -> ResultadoProcessamento:
    """
    Funcao principal orquestradora para processamento de clipping.
    
    Esta funcao executa todo o fluxo de processamento:
    1. Carrega dados do banco de dados
    2. Aplica janela de analise
    3. Calcula regua de saturacao
    4. Calcula metricas (energia perdida, irradiacao excedente)
    5. Salva resultados no banco (opcional)
    
    Args:
        id_usina: ID da usina (power_station_id)
        data_inicio: Data inicial do periodo (date)
        data_fim: Data final do periodo (date)
        salvar_bd: Se True, salva os resultados no banco de dados
        
    Returns:
        ResultadoProcessamento com todos os dados calculados
        
    Exemplo de uso:
        from datetime import date
        from core.processamento import processar_clipping
        
        resultado = processar_clipping(
            id_usina=5,
            data_inicio=date(2025, 3, 1),
            data_fim=date(2025, 3, 15)
        )
        
        if resultado.sucesso:
            print(f"Energia perdida total: {resultado.metricas_totais['energia_perdida_kwh'].sum()}")
        else:
            print(f"Erro: {resultado.erro}")
    """
    resultado = ResultadoProcessamento()
    
    try:
        logger.info(f"Iniciando processamento de clipping para usina {id_usina}")
        logger.info(f"Periodo: {data_inicio} a {data_fim}")
        
        # 1. Carrega dados
        dados_janela, parametros_regua, relacao_skid, dados_brutos = carregar_dados(
            id_usina, data_inicio, data_fim
        )
        
        if dados_janela is None or dados_janela.empty:
            resultado.erro = "Nenhum dado disponivel para o periodo selecionado"
            logger.warning(resultado.erro)
            return resultado
        
        resultado.dados_janela = dados_janela
        resultado.dados_brutos = dados_brutos
        resultado.parametros_regua = parametros_regua
        resultado.relacao_skid = relacao_skid
        
        # 2. Calcula metricas
        metricas_por_inversor, metricas_por_skid, metricas_totais = calcular_metricas(
            dados_janela, dados_brutos, parametros_regua, relacao_skid
        )
        
        resultado.metricas_por_inversor = metricas_por_inversor
        resultado.metricas_por_skid = metricas_por_skid
        resultado.metricas_totais = metricas_totais
        
        # 3. Salva no banco (opcional)
        if salvar_bd:
            resultado.resultado_bd = salvar_no_banco(
                id_usina,
                metricas_por_inversor,
                metricas_por_skid,
                metricas_totais,
                relacao_skid,
                dados_janela,
                parametros_regua
            )
        
        resultado.sucesso = True
        logger.info("Processamento concluido com sucesso")
        
    except Exception as e:
        resultado.erro = str(e)
        logger.error(f"Erro no processamento: {e}")
    
    return resultado


def obter_resumo(resultado: ResultadoProcessamento) -> Dict[str, Any]:
    """
    Retorna um resumo dos resultados do processamento.
    
    Args:
        resultado: ResultadoProcessamento retornado por processar_clipping()
        
    Returns:
        Dict com resumo das metricas
    """
    if not resultado.sucesso:
        return {'erro': resultado.erro}
    
    resumo = {
        'sucesso': True,
        'periodo': {
            'dias_analisados': len(resultado.metricas_totais) if resultado.metricas_totais is not None else 0
        }
    }
    
    if resultado.metricas_totais is not None and not resultado.metricas_totais.empty:
        resumo['totais'] = {
            'energia_gerada_kwh': round(resultado.metricas_totais['energia_gerada_kwh'].sum(), 2),
            'energia_perdida_kwh': round(resultado.metricas_totais['energia_perdida_kwh'].sum(), 2),
            'percentual_perda': round(
                (resultado.metricas_totais['energia_perdida_kwh'].sum() / 
                 resultado.metricas_totais['energia_gerada_kwh'].sum() * 100)
                if resultado.metricas_totais['energia_gerada_kwh'].sum() > 0 else 0, 2
            ),
            'irradiancia_media_wm2': round(resultado.metricas_totais['irradiancia_media_wm2'].mean(), 2)
        }
    
    if resultado.metricas_por_inversor is not None and not resultado.metricas_por_inversor.empty:
        resumo['inversores'] = {
            'quantidade': resultado.metricas_por_inversor['equipment_id'].nunique(),
            'registros': len(resultado.metricas_por_inversor)
        }
    
    if resultado.resultado_bd:
        resumo['banco_dados'] = {
            'registros_inverter': resultado.resultado_bd.get('generation_inverter', 0),
            'registros_skid': resultado.resultado_bd.get('generation_skid', 0),
            'registros_generation': resultado.resultado_bd.get('generation', 0)
        }
    
    return resumo


# Funcao de conveniencia para uso via linha de comando
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 4:
        print("Uso: python processamento.py <id_usina> <data_inicio> <data_fim>")
        print("Exemplo: python processamento.py 5 2025-03-01 2025-03-15")
        sys.exit(1)
    
    id_usina = int(sys.argv[1])
    data_inicio = date.fromisoformat(sys.argv[2])
    data_fim = date.fromisoformat(sys.argv[3])
    
    resultado = processar_clipping(id_usina, data_inicio, data_fim)
    resumo = obter_resumo(resultado)
    
    print("\n=== Resultado do Processamento ===")
    print(f"Sucesso: {resultado.sucesso}")
    
    if resultado.sucesso:
        print(f"\nResumo:")
        for chave, valor in resumo.items():
            if isinstance(valor, dict):
                print(f"  {chave}:")
                for k, v in valor.items():
                    print(f"    {k}: {v}")
            else:
                print(f"  {chave}: {valor}")
    else:
        print(f"Erro: {resultado.erro}")

