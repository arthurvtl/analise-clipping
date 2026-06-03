"""
Sistema de Análise de Clipping — Modo Demo (sem banco de dados)
===============================================================
Versão standalone que lê dados de CSV gerados por gerar_dados_ficticios.py.
Mantém todos os módulos de cálculo originais intactos.

Uso:
    python gerar_dados_ficticios.py   # gera dados uma vez
    streamlit run app_demo.py         # roda o dashboard
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'src')))

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import date, datetime, timedelta
import streamlit.components.v1 as components
import os

# Módulos de cálculo originais (sem alteração)
from calculos.janela_analise import identificar_janela_analise, adicionar_marcadores_dia
from calculos.irradiancia_referencia import calcular_irradiancia_referencia_diaria
from calculos.clipping import (
    calcular_metricas_por_equipamento_dia,
    calcular_metricas_total_dia,
    calcular_metricas_por_skid_dia,
    calcular_metricas_mensais,
)
from visualizacoes.graficos import (
    criar_grafico_barras_energia,
    criar_grafico_barras_dia_unico,
    criar_grafico_barras_inversores_dia,
    criar_grafico_ranking_inversores,
    criar_grafico_comparativo_skids,
    criar_grafico_pizza_percentual_perda,
    renderizar_grafico_html,
)
from config import POTENCIA_NOMINAL, POTENCIA_MINIMA

# Novo módulo de integração numérica
from calculos.integracao import integrar_riemann, integrar_trapezio, integrar_simpson

# ==================== CONFIGURAÇÃO DA PÁGINA ====================

st.set_page_config(
    page_title="Análise de Clipping — Demo",
    page_icon="☀️",
    layout="wide",
    initial_sidebar_state="expanded",
)

DATA_INICIO_DEMO = date(2025, 1, 1)
DATA_FIM_DEMO    = date(2025, 3, 31)
CSV_POWER        = os.path.join(os.path.dirname(__file__), 'dados', 'dados_power.csv')
CSV_SKID         = os.path.join(os.path.dirname(__file__), 'dados', 'relacao_skid.csv')


# ==================== CARREGAMENTO DE DADOS ====================

@st.cache_data(show_spinner=False)
def carregar_csv_power() -> pd.DataFrame:
    df = pd.read_csv(CSV_POWER, parse_dates=['date_time'])
    return df


@st.cache_data(show_spinner=False)
def carregar_relacao_skid() -> pd.DataFrame:
    return pd.read_csv(CSV_SKID)


def filtrar_periodo(df: pd.DataFrame, data_inicio: date, data_fim: date) -> pd.DataFrame:
    mask = (df['date_time'].dt.date >= data_inicio) & (df['date_time'].dt.date <= data_fim)
    return df[mask].copy()


@st.cache_data(ttl=300, show_spinner=False)
def processar_dados(data_inicio: date, data_fim: date):
    """
    Executa o pipeline completo de cálculo para um intervalo de datas.
    Idêntico ao app.py original, mas lendo do CSV em vez do banco.
    """
    df_brutos = filtrar_periodo(carregar_csv_power(), data_inicio, data_fim)
    if df_brutos.empty:
        return None, None, None, None

    dados_janela = identificar_janela_analise(df_brutos)
    dados_janela = adicionar_marcadores_dia(dados_janela)

    parametros_regua = calcular_irradiancia_referencia_diaria(dados_janela)

    if 'data' not in dados_janela.columns:
        dados_janela['data'] = pd.to_datetime(dados_janela['date_time']).dt.date

    def _regua(row):
        eq, dt = row['equipment_id'], row['data']
        if eq in parametros_regua and dt in parametros_regua[eq]:
            v = parametros_regua[eq][dt]
            return v.get('irradiancia_ref_saturacao', 0) if isinstance(v, dict) else v
        return 0

    dados_janela['irradiancia_referencia'] = dados_janela.apply(_regua, axis=1)

    return dados_janela, parametros_regua, carregar_relacao_skid(), df_brutos


def fmt(valor, casas=2, unidade=""):
    if pd.isna(valor):
        return "N/A"
    return f"{valor:,.{casas}f} {unidade}".strip()


# ==================== VISUALIZAÇÃO DA INTEGRAL ====================

def criar_grafico_integral(df_dia: pd.DataFrame, regua: float,
                           titulo: str = "",
                           intervalo_simulado: int = 5,
                           metodo_integracao: str = 'trapezio',
                           mostrar_fatias: bool = False) -> go.Figure:
    """
    Plota a curva de potência de um dia, mostrando visualmente:
      - Área verde: energia gerada = ∫ P(t) dt
      - Área vermelha: energia perdida (clipping) = ∫ [P_teo(t) - P(t)] dt
      - Linha laranja tracejada: limite nominal do inversor (253 kW)
      - Linha azul: irradiância no eixo secundário
      - Fatias geométricas de integração (retângulos/trapézios)
    """
    dados = df_dia.sort_values('date_time').copy()
    tempos  = dados['date_time'].tolist()
    irr     = dados['irradiance'].tolist()
    p_real  = dados['active_power'].tolist()

    k = POTENCIA_NOMINAL / regua if regua > 0 else 0
    p_teo = [min(k * i, POTENCIA_NOMINAL + 20) for i in irr]
    dados['P_teorica_kW'] = p_teo

    fig = go.Figure()

    # ---- Área verde: energia gerada ----
    fig.add_trace(go.Scatter(
        x=tempos, y=p_real,
        fill='tozeroy',
        fillcolor='rgba(39, 174, 96, 0.25)',
        line=dict(color='#27ae60', width=2),
        name='P(t) gerada (kW)',
        hovertemplate='%{x|%H:%M}<br>P = %{y:.1f} kW<extra></extra>',
    ))

    # ---- Área vermelha: clipping ----
    fig.add_trace(go.Scatter(
        x=tempos, y=p_teo,
        fill='tonexty',
        fillcolor='rgba(231, 76, 60, 0.25)',
        line=dict(color='#e74c3c', width=1.5, dash='dot'),
        name='P_teórica sem clipping (kW)',
        hovertemplate='%{x|%H:%M}<br>P_teo = %{y:.1f} kW<extra></extra>',
    ))

    # ---- Desenho das Fatias Geométricas de Integração ----
    shapes = []
    if mostrar_fatias:
        # Downsample para simular o intervalo selecionado
        passo = intervalo_simulado // 5
        df_shapes = dados.iloc[::passo].copy()
        
        if len(df_shapes) > 1:
            times = df_shapes['date_time'].tolist()
            powers = df_shapes['P_teorica_kW'].tolist()
            
            for i in range(len(df_shapes) - 1):
                t_curr = times[i]
                t_next = times[i+1]
                p_curr = powers[i]
                p_next = powers[i+1]
                
                # Formato string para coordenadas do SVG do Plotly
                t_curr_str = t_curr.strftime('%Y-%m-%d %H:%M:%S')
                t_next_str = t_next.strftime('%Y-%m-%d %H:%M:%S')
                
                if metodo_integracao == 'riemann_esquerda':
                    # Retângulo da Esquerda: altura = p_curr
                    shapes.append(dict(
                        type="rect",
                        x0=t_curr,
                        x1=t_next,
                        y0=0,
                        y1=p_curr,
                        fillcolor="rgba(39, 174, 96, 0.08)",
                        line=dict(color="rgba(39, 174, 96, 0.3)", width=1),
                    ))
                elif metodo_integracao == 'riemann_direita':
                    # Retângulo da Direita: altura = p_next
                    shapes.append(dict(
                        type="rect",
                        x0=t_curr,
                        x1=t_next,
                        y0=0,
                        y1=p_next,
                        fillcolor="rgba(39, 174, 96, 0.08)",
                        line=dict(color="rgba(39, 174, 96, 0.3)", width=1),
                    ))
                elif metodo_integracao == 'trapezio':
                    # Trapézio: conecta linearmente p_curr e p_next
                    shapes.append(dict(
                        type="path",
                        path=f"M {t_curr_str} 0 L {t_curr_str} {p_curr} L {t_next_str} {p_next} L {t_next_str} 0 Z",
                        fillcolor="rgba(41, 128, 185, 0.08)",
                        line=dict(color="rgba(41, 128, 185, 0.3)", width=1),
                    ))
                elif metodo_integracao == 'simpson':
                    # Simpson: agrupa intervalos em pares com cores ligeiramente alternadas
                    # para mostrar graficamente os subintervalos de interpolação parabólica
                    shapes.append(dict(
                        type="path",
                        path=f"M {t_curr_str} 0 L {t_curr_str} {p_curr} L {t_next_str} {p_next} L {t_next_str} 0 Z",
                        fillcolor="rgba(155, 89, 182, 0.1)" if (i % 2 == 0) else "rgba(155, 89, 182, 0.05)",
                        line=dict(color="rgba(155, 89, 182, 0.4)", width=1.5 if i % 2 == 0 else 0.8),
                    ))

    # ---- Linha horizontal: limite nominal ----
    fig.add_hline(
        y=POTENCIA_NOMINAL,
        line_dash='dash',
        line_color='orange',
        line_width=2,
        annotation_text=f"Limite nominal {POTENCIA_NOMINAL} kW",
        annotation_position="top right",
        annotation_font_color="orange",
    )

    # ---- Linha da régua ----
    if regua > 0:
        fig.add_hline(
            y=regua * k,   # régua convertida em potência = P_nominal
            line_dash='longdash',
            line_color='purple',
            line_width=1,
            opacity=0.5,
        )

    # ---- Eixo secundário: irradiância ----
    fig.add_trace(go.Scatter(
        x=tempos, y=irr,
        line=dict(color='#f39c12', width=2),
        name='Irradiância (W/m²)',
        yaxis='y2',
        hovertemplate='%{x|%H:%M}<br>I = %{y:.0f} W/m²<extra></extra>',
    ))

    # Adiciona as fatias geométricas preservando as hlines do Plotly
    existing_shapes = list(fig.layout.shapes) if fig.layout.shapes else []
    fig.update_layout(shapes=existing_shapes + shapes)

    fig.update_layout(
        title=dict(text=titulo, font=dict(size=16)),
        xaxis=dict(title='Hora do dia', tickformat='%H:%M'),
        yaxis=dict(title='Potência (kW)', range=[0, POTENCIA_NOMINAL * 1.15]),
        yaxis2=dict(
            title='Irradiância (W/m²)',
            overlaying='y',
            side='right',
            range=[0, 1300],
            showgrid=False,
        ),
        legend=dict(orientation='h', yanchor='bottom', y=1.02, xanchor='right', x=1),
        height=480,
        hovermode='x unified',
        plot_bgcolor='#fafafa',
        paper_bgcolor='white',
    )
    return fig


def tab_visualizacao_integral(dados_janela, parametros_regua, relacao_skid, dados_brutos):
    """Aba educacional avançada que mostra a integral visualmente e simula passo de amostragem."""

    st.header("🧮 Laboratório de Cálculo 1: Integração Numérica do Clipping")
    st.markdown(
        """
        Neste espaço interativo, explore a relação entre o **Fenômeno de Clipping** e a **Integral Definida**.
        
        O cálculo da energia total gerada ou perdida é o acúmulo contínuo da potência ao longo do tempo, ou seja, a **Área sob a Curva**:
        
        $$\\text{Energia } (E) = \\int_{06\\text{h}}^{18\\text{h}30} P(t)\\, dt$$
        
        Como os sensores coletam dados de forma discreta a cada intervalo de tempo, usamos aproximadores numéricos.
        Use os controles abaixo para simular o comportamento da partição e testar os métodos de integração estudados em Cálculo!
        """
    )

    st.markdown("---")

    # ---- SEÇÃO DE CONTROLE DOS PARÂMETROS ----
    st.subheader("⚙️ Controles do Laboratório de Integração")
    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns(3)

    with ctrl_col1:
        sim_dt = st.slider(
            "⏱️ Intervalo de Amostragem Simulada (Δt):",
            min_value=5,
            max_value=60,
            value=5,
            step=5,
            format="%d minutos",
            help="Simula a captação de dados em frequências menores (menos pontos). Útil para visualizar a convergência da Integral."
        )

    with ctrl_col2:
        metodo_selecionado = st.selectbox(
            "📐 Método de Aproximação da Integral:",
            options=['riemann_esquerda', 'riemann_direita', 'trapezio', 'simpson'],
            format_func=lambda x: {
                'riemann_esquerda': "Soma de Riemann (Esquerda)",
                'riemann_direita': "Soma de Riemann (Direita)",
                'trapezio': "Regra dos Trapézios",
                'simpson': "Regra de Simpson (1/3)"
            }[x],
            help="Altera a técnica matemática usada para aproximar a área sob a curva."
        )

    with ctrl_col3:
        mostrar_fatias = st.checkbox(
            "📐 Mostrar fatias de integração no gráfico",
            value=True,
            help="Desenha visualmente os retângulos ou trapézios correspondentes ao método selecionado sobre o gráfico de potência."
        )

    st.markdown("---")

    col1, col2, col3 = st.columns(3)

    # ---- Seleciona dia ----
    datas_disponiveis = sorted(dados_janela['data'].unique())
    with col1:
        dia_selecionado = st.selectbox(
            "📅 Selecione o dia da análise:",
            options=datas_disponiveis,
            format_func=lambda d: d.strftime('%d/%m/%Y'),
        )

    # ---- Seleciona inversor ----
    inversores_disponiveis = sorted(relacao_skid['equipment_id'].unique())
    with col2:
        inv_selecionado = st.selectbox(
            "⚡ Escolha o Inversor:",
            options=inversores_disponiveis,
            format_func=lambda x: f"Inversor {x:02d}",
        )

    # Régua do inversor selecionado
    regua_inv = 0.0
    if inv_selecionado in parametros_regua:
        datas_regua = parametros_regua[inv_selecionado]
        if datas_regua:
            primeira = next(iter(datas_regua.values()))
            regua_inv = primeira.get('irradiancia_ref_saturacao', 0) if isinstance(primeira, dict) else 0

    with col3:
        st.metric("📏 Régua do Inversor (Ref. de Saturação)", f"{regua_inv:.1f} W/m²")

    # ---- Filtra dados do dia+inversor ----
    df_dia = dados_brutos[
        (dados_brutos['date_time'].dt.date == dia_selecionado) &
        (dados_brutos['equipment_id'] == inv_selecionado)
    ].copy()

    if df_dia.empty:
        st.warning("Nenhum dado para esta combinação de dia/inversor.")
        return

    # Garante ordenação temporal
    df_dia = df_dia.sort_values('date_time').reset_index(drop=True)

    # ---- Cálculos em Alta e Baixa Discretização ----
    k = POTENCIA_NOMINAL / regua_inv if regua_inv > 0 else 0
    df_dia['P_teorica_kW'] = df_dia['irradiance'].apply(lambda i: min(k * i, POTENCIA_NOMINAL + 20))
    df_dia['P_perdida_kW'] = (df_dia['P_teorica_kW'] - df_dia['active_power']).clip(lower=0)

    # Referência real (resolução máxima: 5 min usando Trapézio)
    dx_real = 5 / 60
    e_gerada_ref = integrar_trapezio(df_dia['active_power'].values, dx_real)
    e_perdida_ref = integrar_trapezio(df_dia['P_perdida_kW'].values, dx_real)

    # Resampla para o intervalo simulado (pega a cada N-ésimo ponto)
    passo = sim_dt // 5
    df_sim = df_dia.iloc[::passo].copy()
    dx_sim = sim_dt / 60.0

    p_real_sim = df_sim['active_power'].values
    p_perd_sim = df_sim['P_perdida_kW'].values

    # Calcular as aproximações baseadas no método selecionado
    if metodo_selecionado == 'riemann_esquerda':
        e_gerada_sim = integrar_riemann(p_real_sim, dx_sim, 'left')
        e_perdida_sim = integrar_riemann(p_perd_sim, dx_sim, 'left')
    elif metodo_selecionado == 'riemann_direita':
        e_gerada_sim = integrar_riemann(p_real_sim, dx_sim, 'right')
        e_perdida_sim = integrar_riemann(p_perd_sim, dx_sim, 'right')
    elif metodo_selecionado == 'trapezio':
        e_gerada_sim = integrar_trapezio(p_real_sim, dx_sim)
        e_perdida_sim = integrar_trapezio(p_perd_sim, dx_sim)
    elif metodo_selecionado == 'simpson':
        e_gerada_sim = integrar_simpson(p_real_sim, dx_sim)
        e_perdida_sim = integrar_simpson(p_perd_sim, dx_sim)

    # ---- Gráfico da integral com fatias dinâmicas ----
    nome_inv = f"Inversor {inv_selecionado:02d}"
    titulo_graf = f"Curva de Potência e Integração Visual — {nome_inv} — {dia_selecionado.strftime('%d/%m/%Y')} (Δt = {sim_dt} min)"
    fig = criar_grafico_integral(
        df_dia, regua_inv, titulo=titulo_graf,
        intervalo_simulado=sim_dt,
        metodo_integracao=metodo_selecionado,
        mostrar_fatias=mostrar_fatias
    )
    st.plotly_chart(fig, use_container_width=True)

    # ---- Métrica dos Resultados do Método Simulado ----
    st.markdown("---")
    st.subheader(f"📐 Resultados Calculados (Amostragem: {sim_dt} min, Método: {metodo_selecionado.replace('_', ' ').title()})")

    err_gen_abs = e_gerada_sim - e_gerada_ref
    err_gen_pct = (err_gen_abs / e_gerada_ref * 100) if e_gerada_ref > 0 else 0
    err_perd_abs = e_perdida_sim - e_perdida_ref
    err_perd_pct = (err_perd_abs / e_perdida_ref * 100) if e_perdida_ref > 0 else 0

    col_a, col_b, col_c = st.columns(3)
    
    # Exibe métricas simuladas com indicação do erro com relação aos 5 minutos de referência
    if sim_dt == 5:
        col_a.metric("⚡ Energia Gerada", f"{e_gerada_sim:.2f} kWh", help="Resolução máxima original de 5 minutos.")
        col_b.metric("📉 Energia Perdida (Clipping)", f"{e_perdida_sim:.2f} kWh", help="Resolução máxima original de 5 minutos.")
        pct_perda_sim = (e_perdida_sim / (e_gerada_sim + e_perdida_sim) * 100) if (e_gerada_sim + e_perdida_sim) > 0 else 0
        col_c.metric("📊 Taxa de Perda", f"{pct_perda_sim:.2f}%")
    else:
        col_a.metric(
            "⚡ Energia Gerada",
            f"{e_gerada_sim:.2f} kWh",
            delta=f"{err_gen_abs:+.2f} kWh ({err_gen_pct:+.1f}%) vs Ref.",
            delta_color="inverse" if err_gen_abs > 0 else "normal",
            help="Métrica simulada. O delta indica a discrepância em relação aos dados de 5 minutos de referência."
        )
        col_b.metric(
            "📉 Energia Perdida (Clipping)",
            f"{e_perdida_sim:.2f} kWh",
            delta=f"{err_perd_abs:+.2f} kWh ({err_perd_pct:+.1f}%) vs Ref.",
            delta_color="inverse" if err_perd_abs > 0 else "normal",
            help="Métrica simulada. O delta indica a discrepância em relação aos dados de 5 minutos de referência."
        )
        pct_perda_sim = (e_perdida_sim / (e_gerada_sim + e_perdida_sim) * 100) if (e_gerada_sim + e_perdida_sim) > 0 else 0
        col_c.metric("📊 Taxa de Perda", f"{pct_perda_sim:.2f}%")

    # ---- PAINEL DE ERRO DE DISCRETIZAÇÃO ----
    st.markdown("---")
    st.subheader("📊 Estudo Comparativo do Erro de Discretização")
    st.markdown(
        f"""
        Veja como os diferentes métodos se comportam na amostragem simulada de **{sim_dt} minutos**.
        A referência real (100% exata da telemetria) assume os dados de **5 minutos** (Energia Gerada Ref: `{e_gerada_ref:.2f} kWh`, Energia Perdida Ref: `{e_perdida_ref:.2f} kWh`).
        """
    )

    # Monta tabela comparativa de métodos
    comparativos = []
    lista_metodos = {
        'riemann_esquerda': ("Soma de Riemann (Esquerda)", lambda y: integrar_riemann(y, dx_sim, 'left')),
        'riemann_direita': ("Soma de Riemann (Direita)", lambda y: integrar_riemann(y, dx_sim, 'right')),
        'trapezio': ("Regra dos Trapézios", lambda y: integrar_trapezio(y, dx_sim)),
        'simpson': ("Regra de Simpson (1/3)", lambda y: integrar_simpson(y, dx_sim))
    }

    for key, (nome_metodo, func) in lista_metodos.items():
        v_gen = func(df_sim['active_power'].values)
        v_perd = func(df_sim['P_perdida_kW'].values)
        
        e_gen_diff = v_gen - e_gerada_ref
        e_gen_pct_diff = (e_gen_diff / e_gerada_ref * 100) if e_gerada_ref > 0 else 0
        
        e_perd_diff = v_perd - e_perdida_ref
        e_perd_pct_diff = (e_perd_diff / e_perdida_ref * 100) if e_perdida_ref > 0 else 0
        
        comparativos.append({
            'Método de Integração': nome_metodo,
            'E. Gerada (kWh)': round(v_gen, 2),
            'Erro E. Gerada': f"{e_gen_diff:+.2f} kWh ({e_gen_pct_diff:+.2f}%)" if sim_dt > 5 else "Referência (0.0%)",
            'E. Perdida (kWh)': round(v_perd, 2),
            'Erro E. Perdida': f"{e_perd_diff:+.2f} kWh ({e_perd_pct_diff:+.2f}%)" if sim_dt > 5 else "Referência (0.0%)",
        })

    df_comp = pd.DataFrame(comparativos)
    st.dataframe(df_comp, use_container_width=True)
    
    st.info(
        "💡 **Conclusão Acadêmica:** Observe como a **Regra de Simpson (1/3)** e a **Regra dos Trapézios** mantêm "
        "erros extremamente pequenos mesmo em Δt maiores (ex: 30 minutos) comparado às Somas de Riemann! "
        "Isso acontece porque curvas reais de radiação e potência solar se aproximam melhor por polinômios de 1º e 2º grau "
        "do que por degraus retangulares planos."
    )

    st.markdown("---")

    # ---- SEÇÃO DE EQUAÇÕES E FORMULAÇÃO ----
    st.subheader("🔢 Formulação Matemática do Clipping")
    eq_col1, eq_col2 = st.columns(2)

    with eq_col1:
        st.markdown("**1. Definição da Integral da Potência (Energia contínua):**")
        st.latex(r"E = \int_{a}^{b} P(t) \, dt")
        
        st.markdown("**2. Soma de Riemann (Aproximação por Retângulos):**")
        st.latex(r"E_{Riemann} \approx \sum_{i=0}^{N-1} P(t_i) \cdot \Delta t")
        st.markdown(r"Cada leitura instantânea de potência é multiplicada pela largura temporal $\Delta t$.")

    with eq_col2:
        st.markdown("**3. Regra dos Trapézios (Interpolação Linear):**")
        st.latex(r"E_{Trap} \approx \frac{\Delta t}{2} \sum_{i=0}^{N-1} \left( P(t_i) + P(t_{i+1}) \right)")
        
        st.markdown("**4. Regra de Simpson 1/3 (Interpolação Parabólica):**")
        st.latex(r"E_{Simp} \approx \frac{\Delta t}{3} \left[ P(t_0) + 4\sum_{j=1}^{N/2} P(t_{2j-1}) + 2\sum_{j=1}^{N/2-1} P(t_{2j}) + P(t_N) \right]")
        st.markdown("Agrupa intervalos adjacentes em pares, aplicando aproximações por curvas de segundo grau.")

    # ---- GUIA DE ESTUDOS DO REPOSITÓRIO ----
    st.markdown("---")
    st.subheader("📖 Material de Apoio Acadêmico")
    st.markdown(
        """
        Para ajudar você a estudar, estruturar sua apresentação e organizar seus slides, foram disponibilizados guias detalhados:
        
        * 📘 **[Do Sol ao Clipping](file:///Users/arthurvtl/IFES/CALC%201/Integral/apoio/do_sol_ao_clipping.md)**: Explicação intuitiva das variáveis, da física do sol ao clipping e do cálculo da régua (G_ref).
        * 📊 **[Métodos de Integração Numérica](file:///Users/arthurvtl/IFES/CALC%201/Integral/apoio/metodos_integracao_numerica.md)**: Fundamentação matemática das Somas de Riemann, Regra dos Trapézios e Regra de Simpson aplicada aos dados reais do projeto.
        * 📝 **[Roteiro da Apresentação](file:///Users/arthurvtl/IFES/CALC%201/Integral/apoio/roteiro_apresentacao.md)**: Um guia passo a passo estruturado para a sua apresentação oral de 18-22 minutos no IFES.
        * 📐 **[Relação Clipping & Integral](file:///Users/arthurvtl/IFES/CALC%201/Integral/apoio/relacao_clipping_integral.md)**: O vínculo teórico direto entre o clipping e a Integral Definida (Cálculo 1).
        """
    )

# ==================== INTERFACE PRINCIPAL ====================

def main():
    # Verifica se CSVs existem
    if not os.path.exists(CSV_POWER) or not os.path.exists(CSV_SKID):
        st.error(
            "⚠️ Arquivos de dados não encontrados!\n\n"
            "Execute primeiro:\n```\npython gerar_dados_ficticios.py\n```"
        )
        return

    st.title("☀️ Sistema de Análise de Clipping — Demo (CSV)")
    st.caption("Dados fictícios gerados para demonstração — Janeiro a Março 2025")
    st.markdown("---")

    # ==================== SIDEBAR ====================
    with st.sidebar:
        st.header("⚙️ Configurações")
        st.info("📂 Modo Demo — lendo de CSV")

        st.subheader("📅 Período de Análise")

        col1, col2 = st.columns(2)
        with col1:
            data_inicio = st.date_input(
                "Início:", value=date(2025, 1, 1),
                min_value=DATA_INICIO_DEMO, max_value=DATA_FIM_DEMO,
                format="DD/MM/YYYY",
            )
        with col2:
            data_fim = st.date_input(
                "Fim:", value=date(2025, 1, 31),
                min_value=DATA_INICIO_DEMO, max_value=DATA_FIM_DEMO,
                format="DD/MM/YYYY",
            )

        if data_fim < data_inicio:
            st.error("Data fim deve ser ≥ data início!")
            data_fim = data_inicio

        dias = (data_fim - data_inicio).days + 1
        st.info(f"📆 {dias} dia(s) selecionado(s)")

        st.markdown("---")
        st.subheader("🔍 Filtros")
        usar_filtro_inv  = st.checkbox("Filtrar por inversor")
        inv_filtro       = st.number_input("Inversor:", 1, 10, 1) if usar_filtro_inv else None
        usar_filtro_skid = st.checkbox("Filtrar por skid")
        skid_filtro      = st.selectbox("Skid:", ["Skid 01", "Skid 02"]) if usar_filtro_skid else None

        st.markdown("---")
        carregar_btn = st.button("📥 Carregar Dados", type="primary", use_container_width=True)

        with st.expander("ℹ️ Parâmetros Técnicos"):
            st.write(f"**Potência Nominal:** {POTENCIA_NOMINAL} kW")
            st.write(f"**Limiar Saturação:** {POTENCIA_MINIMA} kW")
            st.write("**Janela:** início na 1ª saturação até 18h30")
            st.write("**Régua:** mediana das irradiâncias de saturação")

    # ==================== ESTADO ====================
    for k in ('dados_ok', 'dados_janela', 'parametros_regua',
              'relacao_skid', 'dados_brutos', 'filtro_cache'):
        if k not in st.session_state:
            st.session_state[k] = None if k != 'dados_ok' else False

    filtro_atual = (data_inicio, data_fim, inv_filtro, skid_filtro)
    if st.session_state.filtro_cache != filtro_atual:
        st.session_state.dados_ok = False

    if carregar_btn:
        with st.spinner("Processando dados..."):
            dj, pr, rs, db = processar_dados(data_inicio, data_fim)
        if dj is None:
            st.warning("Nenhum dado para o período.")
        else:
            st.session_state.dados_janela    = dj
            st.session_state.parametros_regua = pr
            st.session_state.relacao_skid    = rs
            st.session_state.dados_brutos    = db
            st.session_state.dados_ok        = True
            st.session_state.filtro_cache    = filtro_atual

    if not st.session_state.dados_ok:
        st.info("👈 Selecione o período e clique em **Carregar Dados**.")
        return

    dados_janela    = st.session_state.dados_janela
    parametros_regua = st.session_state.parametros_regua
    relacao_skid    = st.session_state.relacao_skid
    dados_brutos    = st.session_state.dados_brutos

    # Aplica filtros
    df_fil = dados_janela.copy()
    db_fil = dados_brutos.copy()

    if usar_filtro_inv and inv_filtro:
        df_fil = df_fil[df_fil['equipment_id'] == int(inv_filtro)]
        db_fil = db_fil[db_fil['equipment_id'] == int(inv_filtro)]

    if usar_filtro_skid and skid_filtro:
        equips = relacao_skid[relacao_skid['skid_name'] == skid_filtro]['equipment_id'].tolist()
        df_fil = df_fil[df_fil['equipment_id'].isin(equips)]
        db_fil = db_fil[db_fil['equipment_id'].isin(equips)]

    if df_fil.empty:
        st.warning("Nenhum dado após filtros aplicados.")
        return

    # ==================== CÁLCULO DAS MÉTRICAS ====================
    with st.spinner("Calculando métricas..."):
        metricas_inv   = calcular_metricas_por_equipamento_dia(df_fil, parametros_regua, db_fil)
        metricas_total = calcular_metricas_total_dia(df_fil, parametros_regua, db_fil)
        metricas_skid  = calcular_metricas_por_skid_dia(df_fil, parametros_regua, relacao_skid, db_fil)

        if not metricas_inv.empty and 'equipment_id' in metricas_inv.columns:
            metricas_inv = metricas_inv.merge(
                relacao_skid[['equipment_id', 'inversor_numero', 'equipment_name']],
                on='equipment_id', how='left'
            )
            metricas_inv['inversor_numero'] = (
                metricas_inv['inversor_numero']
                .fillna(metricas_inv['equipment_id'])
                .astype(int)
            )

    metricas_inv_per  = calcular_metricas_mensais(metricas_inv)
    metricas_skid_per = calcular_metricas_mensais(metricas_skid)

    is_dia_unico = (data_inicio == data_fim)

    # ==================== CARDS DE RESUMO ====================
    if data_inicio == data_fim:
        periodo_str = data_inicio.strftime('%d/%m/%Y')
    else:
        periodo_str = f"{data_inicio.strftime('%d/%m')} → {data_fim.strftime('%d/%m/%Y')}"

    st.header(f"📊 Métricas do Período — {periodo_str}")

    if not metricas_total.empty:
        eg  = metricas_total['energia_gerada_kwh'].sum()
        ep  = metricas_total['energia_perdida_kwh'].sum()
        pct = (ep / eg * 100) if eg > 0 else 0
        irr = metricas_total['irradiancia_media_wm2'].mean()

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("⚡ Energia Gerada",    fmt(eg, 2, "kWh"))
        c2.metric("📉 Energia Perdida",   fmt(ep, 2, "kWh"), delta=f"-{pct:.2f}%")
        c3.metric("☀️ Irradiância Média", fmt(irr, 1, "W/m²"))
        c4.metric("📊 % Perda",           f"{pct:.2f}%")

    st.markdown("---")

    # ==================== TABS ====================
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🌐 Análise Total",
        "📈 Por Inversor",
        "🔧 Por Skid",
        "🏆 Rankings",
        "🧮 Visualização da Integral",
    ])

    # TAB 1 — Total
    with tab1:
        st.header("Análise Total da Usina")
        if not metricas_total.empty:
            graf = (criar_grafico_barras_dia_unico(metricas_total, titulo=f"Energia Total — {periodo_str}")
                    if is_dia_unico
                    else criar_grafico_barras_energia(metricas_total, titulo=f"Energia Total — {periodo_str}"))
            if graf:
                components.html(renderizar_grafico_html(graf), height=550)
            st.markdown("---")
            st.subheader("📋 Dados Diários")
            tb = metricas_total.copy()
            for c in tb.select_dtypes('float').columns:
                tb[c] = tb[c].round(2)
            st.dataframe(tb, use_container_width=True)

    # TAB 2 — Por Inversor
    with tab2:
        st.header("Análise por Inversor")
        met = metricas_inv if is_dia_unico else metricas_inv_per
        if not met.empty:
            graf = criar_grafico_barras_inversores_dia(met, titulo=f"Por Inversor — {periodo_str}")
            if graf:
                components.html(renderizar_grafico_html(graf), height=550)
            st.markdown("---")
            st.subheader("📋 Dados Detalhados")
            tb = met.sort_values('inversor_numero').copy() if 'inversor_numero' in met.columns else met.copy()
            for c in tb.select_dtypes('float').columns:
                tb[c] = tb[c].round(2)
            st.dataframe(tb, use_container_width=True)

    # TAB 3 — Por Skid
    with tab3:
        st.header(f"Análise por Skid — {periodo_str}")
        met = metricas_skid if is_dia_unico else metricas_skid_per
        if not met.empty:
            c1, c2 = st.columns(2)
            with c1:
                g = criar_grafico_comparativo_skids(met, metrica='energia_gerada_kwh', titulo="Gerada por Skid")
                if g: components.html(renderizar_grafico_html(g), height=450)
            with c2:
                g = criar_grafico_comparativo_skids(met, metrica='energia_perdida_kwh', titulo="Perdida por Skid")
                if g: components.html(renderizar_grafico_html(g), height=450)
            st.markdown("---")
            tb = met.copy()
            for c in tb.select_dtypes('float').columns:
                tb[c] = tb[c].round(2)
            st.dataframe(tb, use_container_width=True)

    # TAB 4 — Rankings
    with tab4:
        st.header(f"Rankings — {periodo_str}")
        met = metricas_inv if is_dia_unico else metricas_inv_per
        if not met.empty:
            g = criar_grafico_ranking_inversores(met, top_n=10, titulo="Top 10 — Maior Perda")
            if g: components.html(renderizar_grafico_html(g), height=500)
            st.markdown("---")
            g = criar_grafico_pizza_percentual_perda(met, titulo="Distribuição de Perdas")
            if g: components.html(renderizar_grafico_html(g), height=500)

    # TAB 5 — Integral (nova!)
    with tab5:
        tab_visualizacao_integral(dados_janela, parametros_regua, relacao_skid, dados_brutos)

    # ==================== RODAPÉ ====================
    st.markdown("---")
    st.markdown(
        "<div style='text-align:center; color:gray;'>"
        "Sistema de Análise de Clipping — Modo Demo | "
        "Dados fictícios para fins educacionais — IFES Cálculo 1"
        "</div>",
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
