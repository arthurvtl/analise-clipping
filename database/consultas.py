
"""
Módulo para execução de consultas no banco de dados.
Contém funções para buscar dados de usinas, equipamentos, skids e dados de potência.
"""

import logging
import re
import pandas as pd
from sqlalchemy import text
from database.conexao import criar_engine
from config import LOG_LEVEL, LOG_FORMAT

# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def obter_lista_usinas():
    """
    Obtém a lista de todas as usinas cadastradas no banco de dados.
    
    Returns:
        pd.DataFrame: DataFrame com colunas 'id' e 'name' das usinas.
        
    Raises:
        Exception: Se houver erro na consulta ao banco de dados.
    """
    try:
        engine = criar_engine()
        query = text("SELECT id, name FROM power_station ORDER BY name")
        
        with engine.connect() as conexao:
            df_usinas = pd.read_sql(query, conexao)
        
        logger.info(f"Lista de usinas obtida: {len(df_usinas)} usinas encontradas.")
        return df_usinas
    except Exception as e:
        logger.error(f"Erro ao obter lista de usinas: {e}", exc_info=True)
        raise


def obter_anos_meses_disponiveis(id_usina):
    """
    Lista todos os anos e meses disponíveis para uma usina específica
    baseado nas tabelas power_{id}_{ano}_{mes} existentes.
    
    Args:
        id_usina (int): ID da usina.
        
    Returns:
        pd.DataFrame: DataFrame com colunas 'ano' e 'mes' disponíveis.
        
    Raises:
        Exception: Se houver erro na consulta ao banco de dados.
    """
    try:
        engine = criar_engine()
        
        # Garantir que id_usina seja um inteiro
        id_usina = int(id_usina)
        pattern = f"power_{id_usina}_%"
        
        logger.info(f"Buscando tabelas com padrão: {pattern} para usina {id_usina}")
        
        # Query para buscar todas as tabelas que correspondem ao padrão power_{id}_
        # Usando information_schema como alternativa mais confiável
        query = text("""
            SELECT table_name 
            FROM information_schema.tables 
            WHERE table_schema = 'public' 
            AND table_name LIKE :pattern
            ORDER BY table_name
        """)
        
        with engine.connect() as conexao:
            resultado = conexao.execute(query, {"pattern": pattern})
            # No SQLAlchemy 2.0, precisamos usar fetchall() ou iterar corretamente
            rows = resultado.fetchall()
            tabelas = [row[0] for row in rows]
            
            # Se não encontrou nada, tentar com pg_tables como fallback
            if not tabelas:
                logger.info(f"Nenhuma tabela encontrada com information_schema, tentando pg_tables...")
                query_fallback = text("""
                    SELECT tablename 
                    FROM pg_tables 
                    WHERE schemaname = 'public' 
                    AND tablename LIKE :pattern
                    ORDER BY tablename
                """)
                resultado_fallback = conexao.execute(query_fallback, {"pattern": pattern})
                rows_fallback = resultado_fallback.fetchall()
                tabelas = [row[0] for row in rows_fallback]
        
        logger.info(f"Tabelas encontradas para usina {id_usina}: {tabelas if tabelas else 'Nenhuma'}")
        
        # Extrair ano e mês dos nomes das tabelas
        # Formato esperado: power_{id}_{ano}_{mes}
        # Exemplos: power_5_2025_05, power_1_2024_1, power_10_2023_12
        anos_meses = []
        for tabela in tabelas:
            partes = tabela.split('_')
            # Verificar se tem pelo menos 4 partes: power, id, ano, mes
            if len(partes) >= 4:
                try:
                    # Verificar se começa com 'power' e se o ID corresponde
                    if partes[0].lower() == 'power' and partes[1] == str(id_usina):
                        # Converter ano e mês (mes pode ter zero à esquerda, ex: "05")
                        ano = int(partes[2])
                        mes = int(partes[3])  # int("05") = 5, funciona corretamente
                        
                        # Validar que o ano é razoável (entre 2000 e 2100)
                        # e o mês está entre 1 e 12
                        if 2000 <= ano <= 2100 and 1 <= mes <= 12:
                            anos_meses.append({"ano": ano, "mes": mes, "tabela": tabela})
                            logger.info(f"Período válido encontrado: {ano}/{mes:02d} (tabela: {tabela})")
                        else:
                            logger.warning(f"Ano ou mês inválido na tabela {tabela}: ano={ano}, mes={mes}")
                    else:
                        logger.info(f"Tabela {tabela} não corresponde ao padrão esperado para usina {id_usina} (partes: {partes})")
                except (ValueError, IndexError) as e:
                    logger.debug(f"Erro ao processar tabela {tabela}: {e} (partes: {partes})")
                    continue
            else:
                logger.debug(f"Tabela {tabela} não tem formato esperado (menos de 4 partes ao dividir por '_')")
        
        df_disponiveis = pd.DataFrame(anos_meses)
        
        if df_disponiveis.empty:
            logger.warning(f"Nenhum período encontrado para usina {id_usina}. Tabelas encontradas: {tabelas}")
        else:
            logger.info(f"Períodos disponíveis para usina {id_usina}: {len(df_disponiveis)} períodos encontrados.")
        
        return df_disponiveis
    except Exception as e:
        logger.error(f"Erro ao obter anos/meses disponíveis para usina {id_usina}: {e}", exc_info=True)
        raise


def obter_dados_potencia(id_usina, ano, mes):
    """
    Carrega os dados de potência, irradiância e demais informações
    da tabela power_{id_usina}_{ano}_{mes}.
    
    Args:
        id_usina (int): ID da usina.
        ano (int): Ano dos dados (ex: 2025).
        mes (int): Mês dos dados (1-12).
        
    Returns:
        pd.DataFrame: DataFrame com todos os dados da tabela, incluindo:
                     - id, equipment_id, date_time, active_power, reactive_power,
                       irradiance, power_station_id, power_per_unit, availability
        
    Raises:
        Exception: Se houver erro na consulta ou se a tabela não existir.
    """
    try:
        # Garantir que todos os parâmetros sejam inteiros
        id_usina = int(id_usina)
        ano = int(ano)
        mes = int(mes)
        
        # Validar valores
        if not (2000 <= ano <= 2100):
            raise ValueError(f"Ano inválido: {ano}. Deve estar entre 2000 e 2100.")
        if not (1 <= mes <= 12):
            raise ValueError(f"Mês inválido: {mes}. Deve estar entre 1 e 12.")
        
        # Construir nome da tabela no formato correto: power_5_2025_05
        # O mês deve ter zero à esquerda quando necessário (05, não 5)
        nome_tabela = f"power_{id_usina}_{ano}_{mes:02d}"
        
        logger.info(f"Carregando dados da tabela: {nome_tabela}")
        
        engine = criar_engine()
        
        # Usar text() para a query e validar o nome da tabela
        # Nota: Não podemos usar parâmetros para nome de tabela, mas validamos o formato
        query = text(f"""
            SELECT 
                id,
                equipment_id,
                date_time,
                COALESCE(active_power, 0) as active_power,
                COALESCE(reactive_power, 0) as reactive_power,
                COALESCE(irradiance, 0) as irradiance,
                power_station_id,
                COALESCE(power_per_unit, 0) as power_per_unit,
                COALESCE(availability, 1) as availability
            FROM {nome_tabela}
            ORDER BY equipment_id, date_time
        """)
        
        # Executar query usando connection para melhor controle
        with engine.connect() as conexao:
            df_dados = pd.read_sql(query, conexao)
        
        # Converter date_time para datetime se não estiver
        if not df_dados.empty and 'date_time' in df_dados.columns:
            df_dados['date_time'] = pd.to_datetime(df_dados['date_time'])
        
        logger.info(f"Dados carregados da tabela {nome_tabela}: {len(df_dados)} registros.")
        return df_dados
    except Exception as e:
        logger.error(f"Erro ao obter dados de potência da tabela power_{id_usina}_{ano}_{mes:02d}: {e}", exc_info=True)
        raise


def extrair_numero_inversor(name):
    """
    Extrai apenas os números do nome do inversor.
    
    Exemplos:
    - "Inversor 10" -> 10
    - "Inversor 1" -> 1
    - "Inv 25" -> 25
    
    Args:
        name (str): Nome do inversor (ex: "Inversor 10")
        
    Returns:
        int: Número do inversor extraído, ou None se não encontrar números
    """
    if pd.isna(name) or name is None:
        return None
    
    # Extrair todos os números do nome
    numeros = re.findall(r'\d+', str(name))
    
    if numeros:
        # Pegar o último número encontrado (geralmente é o número do inversor)
        # Se houver múltiplos números, pegar o maior ou o último
        return int(numeros[-1])
    
    return None


def obter_relacao_equipment_skid():
    """
    Obtém a relação entre equipamentos (inversores) e skids (agrupamentos).
    Inclui o nome do equipamento e extrai o número do inversor do nome.
    
    Returns:
        pd.DataFrame: DataFrame com colunas:
                     - equipment_id: ID do equipamento
                     - equipment_name: Nome do equipamento (ex: "Inversor 10")
                     - inversor_numero: Número do inversor extraído do nome (ex: 10)
                     - skid_id: ID do skid ao qual o equipamento pertence
                     - skid_name: Nome do skid
        
    Raises:
        Exception: Se houver erro na consulta ao banco de dados.
    """
    try:
        engine = criar_engine()
        
        query = text("""
            SELECT 
                e.id as equipment_id,
                e.name as equipment_name,
                e.skid_id,
                s.name as skid_name
            FROM equipment e
            LEFT JOIN skid s ON e.skid_id = s.id
            ORDER BY e.id
        """)
        
        with engine.connect() as conexao:
            df_relacao = pd.read_sql(query, conexao)
        
        # Extrair número do inversor do nome
        df_relacao['inversor_numero'] = df_relacao['equipment_name'].apply(extrair_numero_inversor)
        
        # Se não conseguiu extrair o número, usar o equipment_id como fallback
        df_relacao['inversor_numero'] = df_relacao['inversor_numero'].fillna(df_relacao['equipment_id'])
        df_relacao['inversor_numero'] = df_relacao['inversor_numero'].astype(int)
        
        logger.info(f"Relação equipment-skid obtida: {len(df_relacao)} equipamentos mapeados.")
        logger.debug(f"Exemplo de inversores: {df_relacao[['equipment_id', 'equipment_name', 'inversor_numero']].head().to_dict('records')}")
        
        return df_relacao
    except Exception as e:
        logger.error(f"Erro ao obter relação equipment-skid: {e}", exc_info=True)
        raise


def obter_nome_usina(id_usina):
    """
    Obtém o nome de uma usina específica pelo seu ID.
    
    Args:
        id_usina (int): ID da usina.
        
    Returns:
        str: Nome da usina.
        
    Raises:
        Exception: Se houver erro na consulta ou se a usina não for encontrada.
    """
    try:
        # Garantir que id_usina seja inteiro
        id_usina = int(id_usina)
        
        engine = criar_engine()
        query = text("SELECT name FROM power_station WHERE id = :id_usina")
        
        with engine.connect() as conexao:
            resultado = conexao.execute(query, {"id_usina": id_usina})
            row = resultado.fetchone()
            
            if row:
                nome = row[0]
                logger.info(f"Nome da usina {id_usina}: {nome}")
                return nome
            else:
                raise ValueError(f"Usina com ID {id_usina} não encontrada.")
    except Exception as e:
        logger.error(f"Erro ao obter nome da usina {id_usina}: {e}", exc_info=True)
        raise


def obter_dados_generation(id_usina, ano, mes):
    """
    Busca dados da tabela generation para uma usina específica no mês/ano indicado.
    
    A função busca registros onde:
    - power_station_id corresponde ao id_usina
    - O ano e mês do date_time correspondem ao ano e mês fornecidos
    
    Args:
        id_usina (int): ID da usina (power_station_id).
        ano (int): Ano dos dados (ex: 2025).
        mes (int): Mês dos dados (1-12).
        
    Returns:
        pd.DataFrame: DataFrame com colunas:
                     - date_time: timestamp
                     - generated_energy: energia gerada em kWh (ou unidade da coluna)
                     - power_station_id
                     
    Raises:
        Exception: Se houver erro na consulta ao banco de dados.
    """
    try:
        # Garantir que todos os parâmetros sejam inteiros
        id_usina = int(id_usina)
        ano = int(ano)
        mes = int(mes)
        
        # Validar valores
        if not (2000 <= ano <= 2100):
            raise ValueError(f"Ano inválido: {ano}. Deve estar entre 2000 e 2100.")
        if not (1 <= mes <= 12):
            raise ValueError(f"Mês inválido: {mes}. Deve estar entre 1 e 12.")
        
        logger.info(f"Buscando dados da tabela generation para usina {id_usina}, {ano}/{mes:02d}")
        
        engine = criar_engine()
        
        # Query para buscar dados da generation filtrando por power_station_id e ano/mês
        query = text("""
            SELECT 
                date_time,
                COALESCE(generated_energy, 0) as generated_energy,
                power_station_id
            FROM generation
            WHERE power_station_id = :id_usina
            AND EXTRACT(YEAR FROM date_time) = :ano
            AND EXTRACT(MONTH FROM date_time) = :mes
            ORDER BY date_time
        """)
        
        with engine.connect() as conexao:
            df_generation = pd.read_sql(
                query, 
                conexao,
                params={"id_usina": id_usina, "ano": ano, "mes": mes}
            )
        
        # Converter date_time para datetime se não estiver
        if not df_generation.empty and 'date_time' in df_generation.columns:
            df_generation['date_time'] = pd.to_datetime(df_generation['date_time'])
            # Criar coluna 'data' (apenas data, sem hora) para facilitar agregação diária
            df_generation['data'] = df_generation['date_time'].dt.date
        
        logger.info(f"Dados da generation carregados: {len(df_generation)} registros para usina {id_usina}, {ano}/{mes:02d}")
        return df_generation
    except Exception as e:
        logger.error(f"Erro ao obter dados da generation para usina {id_usina}, {ano}/{mes:02d}: {e}", exc_info=True)
        raise


def obter_irradiancia_diaria(id_usina, ano, mes):
    """
    Busca irradiância diária da tabela generation para uma usina específica no mês/ano indicado.
    
    A função busca registros onde:
    - power_station_id corresponde ao id_usina
    - O ano e mês do date_time correspondem ao ano e mês fornecidos
    - Agrupa por dia e soma os valores de irradiância
    
    Args:
        id_usina (int): ID da usina (power_station_id).
        ano (int): Ano dos dados (ex: 2025).
        mes (int): Mês dos dados (1-12).
        
    Returns:
        pd.DataFrame: DataFrame com colunas:
                     - data: data (date)
                     - irradiancia_total: soma da irradiância do dia em W/m²
                     
    Raises:
        Exception: Se houver erro na consulta ao banco de dados.
    """
    try:
        # Garantir que todos os parâmetros sejam inteiros
        id_usina = int(id_usina)
        ano = int(ano)
        mes = int(mes)
        
        # Validar valores
        if not (2000 <= ano <= 2100):
            raise ValueError(f"Ano inválido: {ano}. Deve estar entre 2000 e 2100.")
        if not (1 <= mes <= 12):
            raise ValueError(f"Mês inválido: {mes}. Deve estar entre 1 e 12.")
        
        logger.info(f"Buscando irradiância diária da tabela generation para usina {id_usina}, {ano}/{mes:02d}")
        
        engine = criar_engine()
        
        # Query para buscar irradiância agrupada por dia
        query = text("""
            SELECT 
                DATE(date_time) as data,
                COALESCE(SUM(irradiance), 0) as irradiancia_total
            FROM generation
            WHERE power_station_id = :id_usina
            AND EXTRACT(YEAR FROM date_time) = :ano
            AND EXTRACT(MONTH FROM date_time) = :mes
            GROUP BY DATE(date_time)
            ORDER BY data
        """)
        
        with engine.connect() as conexao:
            df_irradiancia = pd.read_sql(
                query, 
                conexao,
                params={"id_usina": id_usina, "ano": ano, "mes": mes}
            )
        
        # Converter data para date se necessário
        if not df_irradiancia.empty and 'data' in df_irradiancia.columns:
            df_irradiancia['data'] = pd.to_datetime(df_irradiancia['data']).dt.date
        
        logger.info(f"Irradiância diária carregada: {len(df_irradiancia)} dias para usina {id_usina}, {ano}/{mes:02d}")
        return df_irradiancia
    except Exception as e:
        logger.error(f"Erro ao obter irradiância diária para usina {id_usina}, {ano}/{mes:02d}: {e}", exc_info=True)
        raise
