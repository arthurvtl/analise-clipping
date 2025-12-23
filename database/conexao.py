
"""
Módulo para gerenciamento de conexões com o banco de dados PostgreSQL.
Utiliza SQLAlchemy para criar e gerenciar o engine de conexão.
"""

import logging
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool
from config import DATABASE_URL, LOG_LEVEL, LOG_FORMAT

# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def criar_engine():
    """
    Cria e retorna o engine SQLAlchemy para conexão com o banco de dados.
    
    Returns:
        Engine: Engine SQLAlchemy configurado com pool de conexões.
        
    Raises:
        Exception: Se houver erro na criação do engine.
    """
    try:
        engine = create_engine(
            DATABASE_URL,
            poolclass=QueuePool,
            pool_size=10,
            max_overflow=20,
            pool_pre_ping=True,  # Verifica se a conexão está ativa antes de usar
            echo=False  # Não mostrar SQL queries no log (mudar para True para debug)
        )
        logger.info("Engine de banco de dados criado com sucesso.")
        return engine
    except Exception as e:
        logger.error(f"Erro ao criar engine do banco de dados: {e}")
        raise


def obter_sessao():
    """
    Cria e retorna uma sessão do SQLAlchemy.
    
    Returns:
        Session: Sessão configurada do SQLAlchemy.
        
    Note:
        Lembre-se de fechar a sessão após o uso com session.close()
    """
    try:
        engine = criar_engine()
        Session = sessionmaker(bind=engine)
        sessao = Session()
        logger.debug("Sessão de banco de dados criada.")
        return sessao
    except Exception as e:
        logger.error(f"Erro ao criar sessão do banco de dados: {e}")
        raise


def testar_conexao():
    """
    Testa a conexão com o banco de dados.
    
    Returns:
        bool: True se a conexão foi bem-sucedida, False caso contrário.
    """
    try:
        engine = criar_engine()
        with engine.connect() as conexao:
            resultado = conexao.execute(text("SELECT 1"))
            logger.info("Teste de conexão com banco de dados: SUCESSO")
            return True
    except Exception as e:
        logger.error(f"Teste de conexão com banco de dados: FALHOU - {e}")
        return False
