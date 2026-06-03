"""
Módulo para Gerenciamento de Conexões com o Banco de Dados
==========================================================
Configura e gerencia conexões PostgreSQL usando SQLAlchemy com pool de conexões.
"""

import logging
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool
from config import DATABASE_URL, LOG_LEVEL, LOG_FORMAT

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def criar_engine():
    """
    Cria o engine SQLAlchemy com pool de conexões otimizado.
    
    Configurações do pool:
    - pool_size=10: mantém até 10 conexões abertas
    - max_overflow=20: permite até 20 conexões extras em picos
    - pool_pre_ping=True: verifica conexão antes de usar (evita erros de timeout)
    
    Returns:
        Engine: Engine SQLAlchemy configurado
    """
    try:
        engine = create_engine(
            DATABASE_URL,
            poolclass=QueuePool,
            pool_size=10,
            max_overflow=20,
            pool_pre_ping=True,  # Testa conexão antes de usar
            echo=False  # True para debug: mostra SQL executado
        )
        logger.info("Engine de banco de dados criado.")
        return engine
    except Exception as e:
        logger.error(f"Erro ao criar engine: {e}")
        raise


def obter_sessao():
    """
    Cria uma sessão do SQLAlchemy para transações.
    
    IMPORTANTE: Sempre fechar a sessão após uso com session.close()
    
    Returns:
        Session: Sessão configurada
    """
    try:
        engine = criar_engine()
        Session = sessionmaker(bind=engine)
        sessao = Session()
        logger.debug("Sessão de banco criada.")
        return sessao
    except Exception as e:
        logger.error(f"Erro ao criar sessão: {e}")
        raise


def testar_conexao():
    """
    Testa se a conexão com o banco está funcionando.
    
    Returns:
        bool: True se conectou com sucesso
    """
    try:
        engine = criar_engine()
        with engine.connect() as conexao:
            conexao.execute(text("SELECT 1"))
            logger.info("Teste de conexão: SUCESSO")
            return True
    except Exception as e:
        logger.error(f"Teste de conexão: FALHOU - {e}")
        return False
