# ==================================================================================
# Configurações do Sistema de Análise de Clipping
# ==================================================================================
# Credenciais do banco de dados estão no arquivo .env 
# ==================================================================================

import os
from dotenv import load_dotenv

# Carrega variáveis do arquivo .env
load_dotenv()

# ==================== CONEXÃO COM BANCO DE DADOS ====================
# String de conexão montada a partir das variáveis do .env
DATABASE_URL = "postgresql+psycopg2://{}:{}@{}:{}/{}".format(
    os.getenv('BD_USER'),
    os.getenv('BD_PSW'),
    os.getenv('BD_ADDRESS'),
    os.getenv('BD_PORT'),
    os.getenv('DATABASE')
)

# ==================== PARÂMETROS TÉCNICOS DOS INVERSORES ====================

# Potência nominal do inversor em kW (capacidade máxima de saída)
POTENCIA_NOMINAL = 253  # kW

# Potência mínima para considerar saturação (98.5% do nominal)
POTENCIA_MINIMA = 249.205  # kW

# Limites de variação de potência entre amostras consecutivas
MIN_VARIATION = -0.15  # kW
MAX_VARIATION = 0.15   # kW

# ==================== PARÂMETROS DE ANÁLISE ====================

# Horário de término da janela de análise diária
HORARIO_FIM_ANALISE = "18:30:00"

# Intervalo entre medições dos inversores (minutos)
INTERVALO_DADOS_MINUTOS = 5

# ==================== CONFIGURAÇÕES DE LOGGING ====================
LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
