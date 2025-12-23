# ==================== CONFIGURAÇÕES DO BANCO DE DADOS ====================
DATABASE_URL = "postgresql+psycopg2://postgres:arthur@localhost:5432/IVI-BD"

# ==================== PARÂMETROS TÉCNICOS DOS INVERSORES ====================
POTENCIA_NOMINAL = 253  # kW
POTENCIA_MINIMA = 249.205  # kW (98.5% do nominal)
PERCENTUAL_MINIMO = 98.5  # %
TOLERANCIA = 0.15  # kW
MIN_VARIATION = -0.15  # kW
MAX_VARIATION = 0.15  # kW

# ==================== PARÂMETROS DE ANÁLISE ====================
HORARIO_FIM_ANALISE = "18:30:00"  # Fim fixo da janela de análise
INTERVALO_DADOS_MINUTOS = 5  # Intervalo entre medições em minutos
DELTA_T_HORAS = INTERVALO_DADOS_MINUTOS / 60  # Conversão para horas (usado no cálculo de energia)

# ==================== PARÂMETROS DE REGRESSÃO LINEAR ====================
# Limites de qualidade do modelo de regressão
R_SQUARED_MINIMO = 0.85  # Coeficiente de determinação mínimo aceitável (0 a 1)
LIMITES_COEF_ANGULAR = (0.1, 0.5)  # Limites aceitáveis para coef_angular (kW por W/m²)
LIMITES_IRRADIANCIA_SAT = (500, 1300)  # Limites esperados para irradiancia_ref_saturacao (W/m²)
MIN_PONTOS_REGRESSAO = 10  # Número mínimo de pontos para regressão válida
ZSCORE_THRESHOLD = 3.0  # Threshold para detecção de outliers por Z-score

# ==================== CONFIGURAÇÕES DE LOGGING ====================
LOG_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
DEBUG_LOG_FILE = "debug_clipping.log"  # Arquivo de log do debugger (será sobrescrito a cada execução)

# ==================== CORES PARA VISUALIZAÇÕES ====================
CORES_GRAFICOS = {
    "potencia_ativa": "#1f77b4",  # Azul
    "irradiancia": "#ff7f0e",  # Laranja
    "energia_gerada": "#1f77b4",  # Azul (Solicitado)
    "energia_perdida": "#FFD700",  # Amarelo (Solicitado - Alterado de vermelho para amarelo)
    "energia_gerada_bd": "#d62728",  # Vermelho (Solicitado - Para dados da tabela generation)
    "referencia": "#FFD700"  # Amarelo Ouro
}
