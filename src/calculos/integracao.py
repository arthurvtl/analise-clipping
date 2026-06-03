"""
Biblioteca de Métodos de Integração Numérica (Cálculo 1)
======================================================
Fornece funções robustas de integração numérica para calcular energia (gerada e perdida)
com base em perfis discretos de potência (kW) ao longo do tempo.

Métodos suportados:
1. Soma de Riemann (Esquerda, Direita e Ponto Médio)
2. Regra dos Trapézios
3. Regra de Simpson (1/3) com ajuste para partições ímpares
"""

import numpy as np

def integrar_riemann(valores, dx, method='left'):
    """
    Calcula a integral aproximada usando a Soma de Riemann.
    
    Fórmulas:
    - Esquerda:  I ≈ dx * Σ(y[i]) para i de 0 a N-1
    - Direita:   I ≈ dx * Σ(y[i]) para i de 1 a N
    - Médio:     I ≈ dx * Σ((y[i] + y[i+1])/2) para i de 0 a N-1 (aproximação por ponto médio discreto)
    
    Args:
        valores (list or np.ndarray): Alturas do retângulo (potências em kW)
        dx (float): Largura de cada retângulo em horas (ex: 5/60 h)
        method (str): 'left', 'right', ou 'midpoint'
        
    Returns:
        float: Valor da integral aproximada (energia em kWh)
    """
    n = len(valores)
    if n <= 1:
        return 0.0
        
    y = np.array(valores, dtype=float)
    if method == 'left':
        return float(np.sum(y[:-1]) * dx)
    elif method == 'right':
        return float(np.sum(y[1:]) * dx)
    elif method == 'midpoint':
        # Para dados de telemetria discretos, o ponto médio entre duas leituras
        # consecutivas é aproximado pela média das duas leituras.
        medios = (y[:-1] + y[1:]) / 2.0
        return float(np.sum(medios) * dx)
    else:
        raise ValueError("Método de Riemann inválido. Escolha 'left', 'right' ou 'midpoint'.")

def integrar_trapezio(valores, dx):
    """
    Calcula a integral aproximada usando a Regra dos Trapézios.
    
    Fórmula:
    I ≈ (dx / 2) * [y[0] + 2*y[1] + 2*y[2] + ... + 2*y[N-1] + y[N]]
    
    Args:
        valores (list or np.ndarray): Alturas dos trapézios (potências em kW)
        dx (float): Largura de cada trapézio em horas (ex: 5/60 h)
        
    Returns:
        float: Valor da integral aproximada (energia em kWh)
    """
    n = len(valores)
    if n <= 1:
        return 0.0
        
    y = np.array(valores, dtype=float)
    # Integral = (dx / 2) * (y[0] + 2 * sum(y[1:-1]) + y[-1])
    soma = y[0] + 2.0 * np.sum(y[1:-1]) + y[-1]
    return float((dx / 2.0) * soma)

def integrar_simpson(valores, dx):
    """
    Calcula a integral aproximada usando a Regra de Simpson (1/3).
    
    Para N intervalos (onde N = len(valores) - 1):
    - Se N for par (número de pontos len(valores) é ímpar):
      Usa a Regra de Simpson 1/3 tradicional:
      I ≈ (dx / 3) * [y[0] + 4*y[1] + 2*y[2] + 4*y[3] + ... + 4*y[N-1] + y[N]]
      
    - Se N for ímpar (número de pontos len(valores) é par):
      Aplica a Regra de Simpson nos primeiros N-1 intervalos (que é um número par),
      e aplica a Regra dos Trapézios no último intervalo restante.
      
    Args:
        valores (list or np.ndarray): Alturas (potências em kW)
        dx (float): Largura de cada subintervalo em horas (ex: 5/60 h)
        
    Returns:
        float: Valor da integral aproximada (energia em kWh)
    """
    n_pontos = len(valores)
    if n_pontos <= 1:
        return 0.0
    if n_pontos == 2:
        # Se só temos 2 pontos, só temos 1 intervalo (ímpar).
        # Fallback para trapézio.
        return integrar_trapezio(valores, dx)
        
    y = np.array(valores, dtype=float)
    n_intervalos = n_pontos - 1
    
    if n_intervalos % 2 == 0:
        # Caso par de intervalos (número de pontos é ímpar): Regra de Simpson 1/3 Pura
        soma = y[0] + y[-1]
        # Índices ímpares: multiplicados por 4 (1-indexed em matemática clássica, correspondente a 1, 3, 5... em Python)
        soma += 4.0 * np.sum(y[1:-1:2])
        # Índices pares: multiplicados por 2 (2, 4, 6... em Python)
        soma += 2.0 * np.sum(y[2:-1:2])
        return float((dx / 3.0) * soma)
    else:
        # Caso ímpar de intervalos (número de pontos é par):
        # Simpson nos primeiros N-1 intervalos (0 até n_pontos-2) e Trapézio no último intervalo (n_pontos-2 até n_pontos-1)
        y_simpson = y[:-1]
        soma_simpson = y_simpson[0] + y_simpson[-1]
        soma_simpson += 4.0 * np.sum(y_simpson[1:-1:2])
        soma_simpson += 2.0 * np.sum(y_simpson[2:-1:2])
        integral_simpson = (dx / 3.0) * soma_simpson
        
        # Último intervalo com Trapézio
        integral_trapezio = (dx / 2.0) * (y[-2] + y[-1])
        
        return float(integral_simpson + integral_trapezio)
