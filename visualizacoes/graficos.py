"""
Módulo para Criação de Gráficos Interativos
============================================
Gera visualizações usando PyEcharts para análise de clipping em inversores solares.

CORES UTILIZADAS:
- Azul (#1f77b4): Energia gerada, potência ativa
- Ciano (#00FFFF): Energia perdida (destaque para perdas)
- Vermelho (#CC0000): Energia ideal
- Laranja (#ff7f0e): Irradiância
- Amarelo (#FFD700): Energia do banco de dados (linha pontilhada)
"""

import logging
import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Line, Bar, Pie, Grid
from pyecharts.globals import ThemeType
from config import LOG_LEVEL, LOG_FORMAT

# Paleta de cores do sistema
CORES = {
    "potencia_ativa": "#1f77b4",   # Azul
    "irradiancia": "#ff7f0e",      # Laranja
    "energia_gerada": "#1f77b4",   # Azul
    "energia_perdida": "#00FFFF",  # Ciano (destaque)
}

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def criar_grafico_serie_temporal(dataframe_medicoes, titulo="Potência e Irradiância ao Longo do Tempo"):
    """
    Cria gráfico de linha com potência e irradiância ao longo do tempo.
    Usa dois eixos Y: esquerdo para potência, direito para irradiância.
    """
    try:
        if dataframe_medicoes.empty:
            logger.warning("DataFrame vazio para gráfico de série temporal.")
            return None
        
        dados = dataframe_medicoes.sort_values('date_time')
        timestamps = dados['date_time'].dt.strftime('%Y-%m-%d %H:%M').tolist()
        potencias = dados['active_power'].tolist()
        irradiancias = dados['irradiance'].tolist()
        
        grafico = (
            Line(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
            .add_xaxis(xaxis_data=timestamps)
            .add_yaxis(
                series_name="Potência Ativa (kW)",
                y_axis=potencias,
                is_smooth=True,
                color=CORES['potencia_ativa'],
                yaxis_index=0,
                label_opts=opts.LabelOpts(is_show=False)
            )
            .add_yaxis(
                series_name="Irradiância (W/m²)",
                y_axis=irradiancias,
                is_smooth=True,
                color=CORES['irradiancia'],
                yaxis_index=1,
                label_opts=opts.LabelOpts(is_show=False)
            )
            .extend_axis(
                yaxis=opts.AxisOpts(
                    name="Irradiância (W/m²)",
                    type_="value",
                    position="right"
                )
            )
            .set_global_opts(
                title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
                tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="cross"),
                legend_opts=opts.LegendOpts(pos_top="5%"),
                xaxis_opts=opts.AxisOpts(
                    type_="category",
                    name="Data/Hora",
                    axislabel_opts=opts.LabelOpts(rotate=45)
                ),
                yaxis_opts=opts.AxisOpts(name="Potência (kW)", type_="value"),
                datazoom_opts=[
                    opts.DataZoomOpts(range_start=0, range_end=100),
                    opts.DataZoomOpts(type_="inside", range_start=0, range_end=100)
                ]
            )
        )
        
        logger.debug(f"Gráfico série temporal criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de série temporal: {e}")
        raise


def _normalizar_data(valor):
    """Converte diferentes formatos de data para date object."""
    if isinstance(valor, pd.Timestamp):
        return valor.date()
    elif isinstance(valor, str):
        return pd.to_datetime(valor).date()
    elif hasattr(valor, 'date'):
        return valor.date()
    return valor


def criar_grafico_barras_energia(dataframe_metricas, titulo="Energia Gerada vs Energia Perdida", 
                                  df_generation=None, df_irradiancia=None):
    """
    Cria gráfico de linhas com energia gerada, perdida e ideal.
    
    Elementos:
    - Linha azul sólida: Energia Gerada (eixo Y esquerdo)
    - Linha ciano sólida: Energia Perdida (eixo Y esquerdo)
    - Linha vermelha sólida: Energia Ideal = Gerada + Perdida
    - Linha amarela pontilhada: Energia do BD (opcional)
    - Barras transparentes: Irradiância (eixo Y direito, opcional)
    """
    try:
        if dataframe_metricas.empty:
            logger.warning("DataFrame vazio para gráfico de energia.")
            return None
        
        dados = dataframe_metricas.copy()
        
        # Determina coluna de identificação e ordena
        if 'data' in dados.columns:
            if not pd.api.types.is_datetime64_any_dtype(dados['data']):
                dados['data'] = pd.to_datetime(dados['data'])
            dados = dados.sort_values('data')
            dados['label'] = dados['data'].dt.strftime('%Y-%m-%d')
        elif 'inversor_numero' in dados.columns:
            dados['label'] = 'Inv ' + dados['inversor_numero'].astype(str)
            dados = dados.sort_values('inversor_numero')
        elif 'equipment_id' in dados.columns:
            dados['label'] = 'Inv ' + dados['equipment_id'].astype(str)
            dados = dados.sort_values('equipment_id')
        elif 'skid_name' in dados.columns:
            dados['label'] = dados['skid_name'].astype(str)
            dados = dados.sort_values('skid_name')
        else:
            dados['label'] = dados.index.astype(str)
        
        # Prepara dados para o gráfico
        labels = dados['label'].tolist()
        energia_gerada = dados['energia_gerada_kwh'].tolist()
        energia_perdida = dados['energia_perdida_kwh'].tolist()
        energia_ideal = [g + p for g, p in zip(energia_gerada, energia_perdida)]
        
        # Mapeia energia do BD se fornecido
        energia_gerada_bd = [0] * len(labels)
        if df_generation is not None and not df_generation.empty and 'data' in dados.columns:
            df_gen = df_generation.copy()
            if 'data' not in df_gen.columns and 'date_time' in df_gen.columns:
                df_gen['data'] = pd.to_datetime(df_gen['date_time']).dt.date
            
            if 'data' in df_gen.columns:
                df_gen['data_norm'] = df_gen['data'].apply(_normalizar_data)
                df_gen_agrup = df_gen.groupby('data_norm')['generated_energy'].sum().reset_index()
                mapa_gen = dict(zip(df_gen_agrup['data_norm'], df_gen_agrup['generated_energy']))
                
                energia_gerada_bd = [
                    mapa_gen.get(_normalizar_data(d), 0) for d in dados['data']
                ]
        
        # Mapeia irradiância se fornecida
        irradiancia_valores = [0] * len(labels)
        if df_irradiancia is not None and not df_irradiancia.empty and 'data' in dados.columns:
            df_irr = df_irradiancia.copy()
            if 'data' not in df_irr.columns and 'date_time' in df_irr.columns:
                df_irr['data'] = pd.to_datetime(df_irr['date_time']).dt.date
            
            if 'data' in df_irr.columns:
                df_irr['data_norm'] = df_irr['data'].apply(_normalizar_data)
                df_irr_agrup = df_irr.groupby('data_norm')['irradiancia_total'].sum().reset_index()
                mapa_irr = dict(zip(df_irr_agrup['data_norm'], df_irr_agrup['irradiancia_total']))
                
                irradiancia_valores = [
                    mapa_irr.get(_normalizar_data(d), 0) for d in dados['data']
                ]
        
        # Cria gráfico de linhas principal
        grafico = (
            Line(init_opts=opts.InitOpts(width="100%", height="500px"))
            .add_xaxis(xaxis_data=labels)
            .add_yaxis(
                series_name="Energia Gerada (kWh)",
                y_axis=energia_gerada,
                yaxis_index=0,
                label_opts=opts.LabelOpts(is_show=False),
                linestyle_opts=opts.LineStyleOpts(width=3, type_="solid", color="#1f77b4"),
                itemstyle_opts=opts.ItemStyleOpts(color="#1f77b4"),
                symbol="circle", symbol_size=8, is_smooth=True
            )
            .add_yaxis(
                series_name="Energia Perdida (kWh)",
                y_axis=energia_perdida,
                yaxis_index=0,
                label_opts=opts.LabelOpts(is_show=False),
                linestyle_opts=opts.LineStyleOpts(width=3, type_="solid", color="#00FFFF"),
                itemstyle_opts=opts.ItemStyleOpts(color="#00FFFF"),
                symbol="circle", symbol_size=8, is_smooth=True
            )
            .add_yaxis(
                series_name="Energia Ideal (kWh)",
                y_axis=energia_ideal,
                yaxis_index=0,
                label_opts=opts.LabelOpts(is_show=False),
                linestyle_opts=opts.LineStyleOpts(width=3, type_="solid", color="#CC0000"),
                itemstyle_opts=opts.ItemStyleOpts(color="#CC0000"),
                symbol="circle", symbol_size=8, is_smooth=True
            )
        )
        
        # Adiciona linha pontilhada do BD se houver dados
        if df_generation is not None and any(energia_gerada_bd):
            grafico = grafico.add_yaxis(
                series_name="Energia Gerada (BD)",
                y_axis=energia_gerada_bd,
                yaxis_index=0,
                label_opts=opts.LabelOpts(is_show=False),
                linestyle_opts=opts.LineStyleOpts(width=2, type_="dashed", color="#FFD700"),
                itemstyle_opts=opts.ItemStyleOpts(color="#FFD700"),
                symbol="circle", symbol_size=6, is_smooth=True
            )
        
        # Configura eixos e opções globais
        grafico = grafico.extend_axis(
            yaxis=opts.AxisOpts(
                name="Irradiação (W/m²)",
                type_="value",
                position="right",
                max_=20000,
                name_textstyle_opts=opts.TextStyleOpts(color=CORES['irradiancia'])
            )
        ).set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="cross"),
            legend_opts=opts.LegendOpts(pos_top="5%"),
            xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=45)),
            yaxis_opts=opts.AxisOpts(
                name="Energia (kWh)",
                type_="value",
                name_textstyle_opts=opts.TextStyleOpts(color="#333")
            ),
            datazoom_opts=[opts.DataZoomOpts(range_start=0, range_end=100)]
        )
        
        # Adiciona barras de irradiância se houver dados
        if df_irradiancia is not None and any(irradiancia_valores):
            # Converte cor hex para rgba com transparência
            cor_hex = CORES['irradiancia'].lstrip('#')
            r, g, b = int(cor_hex[0:2], 16), int(cor_hex[2:4], 16), int(cor_hex[4:6], 16)
            cor_transparente = f"rgba({r}, {g}, {b}, 0.3)"
            
            grafico_barras = (
                Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
                .add_xaxis(xaxis_data=labels)
                .add_yaxis(
                    series_name="Irradiação (W/m²)",
                    y_axis=irradiancia_valores,
                    yaxis_index=1,
                    color=cor_transparente,
                    label_opts=opts.LabelOpts(is_show=False),
                    itemstyle_opts=opts.ItemStyleOpts(opacity=0.3),
                    bar_width="40%"
                )
            )
            grafico = grafico.overlap(grafico_barras)
        
        logger.debug(f"Gráfico de energia criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de energia: {e}")
        raise


def criar_grafico_ranking_inversores(dataframe_metricas, top_n=10, 
                                      titulo="Ranking de Inversores por Perda de Clipping"):
    """
    Cria gráfico de barras horizontais com os inversores que mais perderam energia.
    Ordena do maior para o menor (maiores no topo).
    """
    try:
        if dataframe_metricas.empty:
            logger.warning("DataFrame vazio para ranking.")
            return None
        
        # Top N inversores por energia perdida
        dados = dataframe_metricas.sort_values('energia_perdida_kwh', ascending=False).head(top_n)
        
        # Usa número do inversor se disponível
        if 'inversor_numero' in dados.columns:
            inversores = ['Inv ' + str(n) for n in dados['inversor_numero'].tolist()]
        else:
            inversores = ['Inv ' + str(id) for id in dados['equipment_id'].tolist()]
        
        energia_perdida = dados['energia_perdida_kwh'].tolist()
        
        # Inverte para mostrar maiores no topo
        inversores.reverse()
        energia_perdida.reverse()
        
        grafico = (
            Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
            .add_xaxis(xaxis_data=inversores)
            .add_yaxis(
                series_name="Energia Perdida (kWh)",
                y_axis=energia_perdida,
                color=CORES['energia_perdida'],
                label_opts=opts.LabelOpts(position="right")
            )
            .reversal_axis()  # Barras horizontais
            .set_global_opts(
                title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
                tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
                xaxis_opts=opts.AxisOpts(name="Energia Perdida (kWh)"),
                yaxis_opts=opts.AxisOpts(name="Inversor")
            )
        )
        
        logger.debug(f"Gráfico ranking criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de ranking: {e}")
        raise


def criar_grafico_comparativo_skids(dataframe_metricas, metrica='energia_gerada_kwh', 
                                     titulo="Comparação entre Skids"):
    """
    Cria gráfico de barras comparando skids por uma métrica específica.
    
    Args:
        metrica: 'energia_gerada_kwh' ou 'energia_perdida_kwh'
    """
    try:
        if dataframe_metricas.empty:
            logger.warning("DataFrame vazio para comparativo de skids.")
            return None
        
        dados = dataframe_metricas.sort_values(metrica, ascending=False)
        
        skids = dados['skid_name'].tolist()
        valores = dados[metrica].tolist()
        
        # Cor baseada na métrica
        cor = CORES['energia_gerada'] if 'gerada' in metrica else CORES['energia_perdida']
        nome_metrica = "Energia Gerada (kWh)" if 'gerada' in metrica else "Energia Perdida (kWh)"
        
        grafico = (
            Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
            .add_xaxis(xaxis_data=skids)
            .add_yaxis(
                series_name=nome_metrica,
                y_axis=valores,
                color=cor,
                label_opts=opts.LabelOpts(position="top")
            )
            .set_global_opts(
                title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
                tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
                xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(rotate=45)),
                yaxis_opts=opts.AxisOpts(name=nome_metrica)
            )
        )
        
        logger.debug(f"Gráfico comparativo skids criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico comparativo de skids: {e}")
        raise


def criar_grafico_pizza_percentual_perda(dataframe_metricas, titulo="Distribuição de Perdas por Clipping"):
    """
    Cria gráfico de pizza mostrando distribuição de perdas entre inversores.
    Mostra apenas o top 10 maiores perdedores.
    """
    try:
        if dataframe_metricas.empty:
            logger.warning("DataFrame vazio para gráfico de pizza.")
            return None
        
        dados = dataframe_metricas.copy()
        
        # Define label baseado na coluna disponível
        if 'inversor_numero' in dados.columns:
            dados['label'] = 'Inv ' + dados['inversor_numero'].astype(str)
        elif 'equipment_id' in dados.columns:
            dados['label'] = 'Inv ' + dados['equipment_id'].astype(str)
        elif 'skid_name' in dados.columns:
            dados['label'] = dados['skid_name'].astype(str)
        else:
            logger.error("DataFrame sem coluna de identificação.")
            return None
        
        # Top 10 maiores perdedores
        df_top = dados.nlargest(10, 'energia_perdida_kwh')
        
        dados_pizza = [
            (row['label'], round(row['energia_perdida_kwh'], 2))
            for _, row in df_top.iterrows()
        ]
        
        grafico = (
            Pie(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
            .add(
                series_name="Energia Perdida",
                data_pair=dados_pizza,
                radius=["40%", "70%"],  # Formato rosquinha
                label_opts=opts.LabelOpts(formatter="{b}: {c} kWh ({d}%)")
            )
            .set_global_opts(
                title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
                legend_opts=opts.LegendOpts(orient="vertical", pos_right="5%", pos_top="15%")
            )
        )
        
        logger.debug(f"Gráfico de pizza criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de pizza: {e}")
        raise


def criar_grafico_barras_inversores_dia(dataframe_metricas, titulo="Energia por Inversor"):
    """
    Cria gráfico de barras agrupadas por inversor para um único dia.
    Mostra energia gerada e perdida lado a lado para cada inversor.
    """
    try:
        if dataframe_metricas.empty:
            logger.warning("DataFrame vazio para gráfico de inversores dia único.")
            return None
        
        dados = dataframe_metricas.copy()
        
        # Define label dos inversores
        if 'inversor_numero' in dados.columns:
            dados['label'] = 'Inv ' + dados['inversor_numero'].astype(str)
            dados = dados.sort_values('inversor_numero')
        elif 'equipment_id' in dados.columns:
            dados['label'] = 'Inv ' + dados['equipment_id'].astype(str)
            dados = dados.sort_values('equipment_id')
        else:
            dados['label'] = dados.index.astype(str)
        
        inversores = dados['label'].tolist()
        energia_gerada = [round(v, 2) for v in dados['energia_gerada_kwh'].tolist()]
        energia_perdida = [round(v, 2) for v in dados['energia_perdida_kwh'].tolist()]
        
        grafico = (
            Bar(init_opts=opts.InitOpts(width="100%", height="500px"))
            .add_xaxis(xaxis_data=inversores)
            .add_yaxis(
                series_name="Energia Gerada (kWh)",
                y_axis=energia_gerada,
                color="#1f77b4",
                label_opts=opts.LabelOpts(is_show=False),
                bar_width="35%"
            )
            .add_yaxis(
                series_name="Energia Perdida (kWh)",
                y_axis=energia_perdida,
                color="#00FFFF",
                label_opts=opts.LabelOpts(is_show=False),
                bar_width="35%"
            )
            .set_global_opts(
                title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
                tooltip_opts=opts.TooltipOpts(
                    trigger="axis",
                    axis_pointer_type="shadow"
                ),
                legend_opts=opts.LegendOpts(pos_top="5%"),
                xaxis_opts=opts.AxisOpts(
                    axislabel_opts=opts.LabelOpts(rotate=45, font_size=10)
                ),
                yaxis_opts=opts.AxisOpts(
                    name="Energia (kWh)",
                    type_="value"
                ),
                datazoom_opts=[opts.DataZoomOpts(range_start=0, range_end=100)]
            )
        )
        
        logger.debug(f"Gráfico de barras inversores dia criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de barras inversores dia: {e}")
        raise


def criar_grafico_barras_dia_unico(dataframe_metricas, titulo="Energia do Dia",
                                    df_generation=None, df_irradiancia=None):
    """
    Cria gráfico de barras para visualização de um único dia.
    
    4 Barras separadas:
    - Azul: Energia Gerada (kWh)
    - Ciano: Energia Perdida (kWh)
    - Amarelo: Energia BD (kWh)
    - Laranja: Irradiação (W/m²) - eixo Y direito
    """
    try:
        if dataframe_metricas.empty:
            logger.warning("DataFrame vazio para gráfico de dia único.")
            return None
        
        dados = dataframe_metricas.copy()
        
        # Soma totais se houver múltiplas linhas (ex: vários inversores)
        energia_gerada = round(dados['energia_gerada_kwh'].sum(), 2)
        energia_perdida = round(dados['energia_perdida_kwh'].sum(), 2)
        
        # Energia BD
        energia_bd = 0
        if df_generation is not None and not df_generation.empty:
            energia_bd = round(df_generation['generated_energy'].sum(), 2)
        
        # Irradiação
        irradiacao = 0
        if df_irradiancia is not None and not df_irradiancia.empty:
            irradiacao = round(df_irradiancia['irradiancia_total'].sum(), 2)
        
        # Uma única categoria vazia (as barras serão diferenciadas pela legenda)
        categoria = [""]
        
        # Cria gráfico com 4 séries separadas
        grafico = (
            Bar(init_opts=opts.InitOpts(width="100%", height="500px"))
            .add_xaxis(xaxis_data=categoria)
            # Barra 1: Energia Gerada (Azul)
            .add_yaxis(
                series_name="Energia Gerada",
                y_axis=[energia_gerada],
                yaxis_index=0,
                color="#1f77b4",
                label_opts=opts.LabelOpts(
                    is_show=True,
                    position="top",
                    font_size=12,
                    font_weight="bold",
                    formatter="{c} kWh"
                ),
                category_gap="40%"
            )
            # Barra 2: Energia Perdida (Ciano)
            .add_yaxis(
                series_name="Energia Perdida",
                y_axis=[energia_perdida],
                yaxis_index=0,
                color="#00FFFF",
                label_opts=opts.LabelOpts(
                    is_show=True,
                    position="top",
                    font_size=12,
                    font_weight="bold",
                    formatter="{c} kWh"
                )
            )
            # Barra 3: Energia BD (Amarelo)
            .add_yaxis(
                series_name="Energia BD",
                y_axis=[energia_bd],
                yaxis_index=0,
                color="#FFD700",
                label_opts=opts.LabelOpts(
                    is_show=True,
                    position="top",
                    font_size=12,
                    font_weight="bold",
                    formatter="{c} kWh"
                )
            )
            # Barra 4: Irradiação (Laranja) - eixo Y direito
            .add_yaxis(
                series_name="Irradiação",
                y_axis=[irradiacao],
                yaxis_index=1,
                color="#ff7f0e",
                label_opts=opts.LabelOpts(
                    is_show=True,
                    position="top",
                    font_size=12,
                    font_weight="bold",
                    formatter="{c} W/m²"
                )
            )
            .extend_axis(
                yaxis=opts.AxisOpts(
                    name="Irradiação (W/m²)",
                    type_="value",
                    position="right",
                    axislabel_opts=opts.LabelOpts(formatter="{value}"),
                    name_textstyle_opts=opts.TextStyleOpts(color="#ff7f0e", font_size=14)
                )
            )
            .set_global_opts(
                title_opts=opts.TitleOpts(title=titulo, pos_left="center", pos_top="2%"),
                tooltip_opts=opts.TooltipOpts(
                    trigger="item",
                    formatter="{a}: {c}"
                ),
                legend_opts=opts.LegendOpts(
                    pos_top="8%",
                    pos_left="center",
                    orient="horizontal"
                ),
                xaxis_opts=opts.AxisOpts(
                    axislabel_opts=opts.LabelOpts(is_show=False),
                    axistick_opts=opts.AxisTickOpts(is_show=False),
                    axisline_opts=opts.AxisLineOpts(is_show=False)
                ),
                yaxis_opts=opts.AxisOpts(
                    name="Energia (kWh)",
                    type_="value",
                    axislabel_opts=opts.LabelOpts(formatter="{value}"),
                    name_textstyle_opts=opts.TextStyleOpts(color="#1f77b4", font_size=14)
                )
            )
        )
        
        logger.debug(f"Gráfico de barras dia único criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de barras dia único: {e}")
        raise


def renderizar_grafico_html(grafico):
    """
    Renderiza um gráfico PyEcharts em HTML para uso no Streamlit.
    
    Returns:
        str: String HTML do gráfico
    """
    try:
        if grafico is None:
            return "<p>Nenhum dado disponível para visualização.</p>"
        
        return grafico.render_embed()
    
    except Exception as e:
        logger.error(f"Erro ao renderizar gráfico: {e}")
        return f"<p>Erro ao renderizar gráfico: {e}</p>"
