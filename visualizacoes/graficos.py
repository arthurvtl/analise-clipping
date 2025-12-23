"""
Módulo para criação de gráficos interativos utilizando PyEcharts.
Gera visualizações para análise de clipping em inversores solares.
"""

import logging
import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Line, Bar, Pie, Grid
from pyecharts.globals import ThemeType
from config import CORES_GRAFICOS, LOG_LEVEL, LOG_FORMAT

# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)


def criar_grafico_serie_temporal(df, titulo="Potência e Irradiância ao Longo do Tempo"):
    """
    Cria um gráfico de linha mostrando potência ativa e irradiância ao longo do tempo.
    
    Args:
        df (pd.DataFrame): DataFrame com colunas:
                          - date_time: timestamp
                          - active_power: potência ativa em kW
                          - irradiance: irradiância em W/m²
        titulo (str): Título do gráfico
        
    Returns:
        pyecharts.charts.Line: Gráfico de linha interativo
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para gráfico de série temporal.")
            return None
        
        # Preparar dados
        df = df.sort_values('date_time')
        timestamps = df['date_time'].dt.strftime('%Y-%m-%d %H:%M').tolist()
        potencias = df['active_power'].tolist()
        irradiancias = df['irradiance'].tolist()
        
        # Criar gráfico
        grafico = (
            Line(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
            .add_xaxis(xaxis_data=timestamps)
            .add_yaxis(
                series_name="Potência Ativa (kW)",
                y_axis=potencias,
                is_smooth=True,
                color=CORES_GRAFICOS['potencia_ativa'],
                yaxis_index=0,
                label_opts=opts.LabelOpts(is_show=False)
            )
            .add_yaxis(
                series_name="Irradiância (W/m²)",
                y_axis=irradiancias,
                is_smooth=True,
                color=CORES_GRAFICOS['irradiancia'],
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
                yaxis_opts=opts.AxisOpts(
                    name="Potência (kW)",
                    type_="value"
                ),
                datazoom_opts=[
                    opts.DataZoomOpts(range_start=0, range_end=100),
                    opts.DataZoomOpts(type_="inside", range_start=0, range_end=100)
                ]
            )
        )
        
        logger.debug(f"Gráfico de série temporal criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de série temporal: {e}")
        raise


def criar_grafico_barras_energia(df, titulo="Energia Gerada vs Energia Perdida", df_generation=None, df_irradiancia=None):
    """
    Cria um gráfico de linhas com dois eixos Y:
    - Linha sólida azul para energia gerada (eixo Y esquerdo)
    - Linha sólida para energia perdida (eixo Y esquerdo)
    - Linha pontilhada vermelha para energia gerada do BD (eixo Y esquerdo) - opcional
    - Barras para irradiância total diária (eixo Y direito) - opcional
    
    Args:
        df (pd.DataFrame): DataFrame com colunas:
                          - data (ou equipment_id, skid_name): identificador
                          - energia_gerada_kwh: energia gerada em kWh
                          - energia_perdida_kwh: energia perdida em kWh
        titulo (str): Título do gráfico
        df_generation (pd.DataFrame, optional): DataFrame com dados da tabela generation:
                          - data: data (datetime.date ou datetime)
                          - generated_energy: energia gerada em kWh
        df_irradiancia (pd.DataFrame, optional): DataFrame com dados de irradiância diária:
                          - data: data (datetime.date ou datetime)
                          - irradiancia_total: soma da irradiância do dia em W/m²
        
    Returns:
        pyecharts.charts.Line: Gráfico de linhas com dois eixos Y e barras de irradiância
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para gráfico de barras de energia.")
            return None
        
        # Determinar coluna de identificação
        if 'data' in df.columns:
            df = df.copy()
            # Converter para datetime se necessário para ordenação correta
            if not pd.api.types.is_datetime64_any_dtype(df['data']):
                df['data'] = pd.to_datetime(df['data'])
            df = df.sort_values('data')
            df['label'] = df['data'].dt.strftime('%Y-%m-%d')
        elif 'inversor_numero' in df.columns:
            # Usar número do inversor extraído do nome
            df = df.copy()
            df['label'] = 'Inv ' + df['inversor_numero'].astype(str)
            df = df.sort_values('inversor_numero')
        elif 'equipment_id' in df.columns:
            df = df.copy()
            df['label'] = 'Inv ' + df['equipment_id'].astype(str)
            df = df.sort_values('equipment_id')
        elif 'skid_name' in df.columns:
            df = df.copy()
            df['label'] = df['skid_name'].astype(str)
            df = df.sort_values('skid_name')
        else:
            df = df.copy()
            df['label'] = df.index.astype(str)
            df = df.sort_values('label')
        
        # Preparar dados
        labels = df['label'].tolist()
        energia_gerada = df['energia_gerada_kwh'].tolist()
        energia_perdida = df['energia_perdida_kwh'].tolist()
        
        # Preparar dados da generation se fornecidos
        energia_gerada_bd = []
        if df_generation is not None and not df_generation.empty and 'data' in df.columns:
            # Garantir que df_generation tenha coluna 'data'
            df_gen = df_generation.copy()
            if 'data' not in df_gen.columns and 'date_time' in df_gen.columns:
                df_gen['data'] = pd.to_datetime(df_gen['date_time']).dt.date
            
            # Criar dicionário de mapeamento data -> generated_energy
            if 'data' in df_gen.columns:
                # Normalizar datas para comparação (garantir que sejam date objects)
                def normalizar_data(val):
                    if isinstance(val, pd.Timestamp):
                        return val.date()
                    elif isinstance(val, str):
                        return pd.to_datetime(val).date()
                    elif hasattr(val, 'date'):
                        return val.date()
                    return val
                
                df_gen['data_normalizada'] = df_gen['data'].apply(normalizar_data)
                
                # Agrupar por data e somar (caso haja múltiplos registros por dia)
                df_gen_agrupado = df_gen.groupby('data_normalizada')['generated_energy'].sum().reset_index()
                dict_generation = dict(zip(
                    df_gen_agrupado['data_normalizada'],
                    df_gen_agrupado['generated_energy']
                ))
                
                # Mapear valores para cada data do DataFrame principal
                for data_val in df['data']:
                    data_normalizada = normalizar_data(data_val)
                    energia_gerada_bd.append(dict_generation.get(data_normalizada, 0))
            else:
                energia_gerada_bd = [0] * len(labels)
        else:
            energia_gerada_bd = [0] * len(labels)
        
        # Preparar dados de irradiância se fornecidos
        irradiancia_valores = []
        if df_irradiancia is not None and not df_irradiancia.empty and 'data' in df.columns:
            # Garantir que df_irradiancia tenha coluna 'data'
            df_irr = df_irradiancia.copy()
            if 'data' not in df_irr.columns and 'date_time' in df_irr.columns:
                df_irr['data'] = pd.to_datetime(df_irr['date_time']).dt.date
            
            # Criar dicionário de mapeamento data -> irradiancia_total
            if 'data' in df_irr.columns:
                # Normalizar datas para comparação (garantir que sejam date objects)
                def normalizar_data(val):
                    if isinstance(val, pd.Timestamp):
                        return val.date()
                    elif isinstance(val, str):
                        return pd.to_datetime(val).date()
                    elif hasattr(val, 'date'):
                        return val.date()
                    return val
                
                df_irr['data_normalizada'] = df_irr['data'].apply(normalizar_data)
                
                # Agrupar por data e somar (caso haja múltiplos registros por dia)
                df_irr_agrupado = df_irr.groupby('data_normalizada')['irradiancia_total'].sum().reset_index()
                dict_irradiancia = dict(zip(
                    df_irr_agrupado['data_normalizada'],
                    df_irr_agrupado['irradiancia_total']
                ))
                
                # Mapear valores para cada data do DataFrame principal
                for data_val in df['data']:
                    data_normalizada = normalizar_data(data_val)
                    irradiancia_valores.append(dict_irradiancia.get(data_normalizada, 0))
            else:
                irradiancia_valores = [0] * len(labels)
        else:
            irradiancia_valores = [0] * len(labels)
        
        # Criar gráfico de linhas com dois eixos Y
        grafico_linhas = (
            Line(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
            .add_xaxis(xaxis_data=labels)
            .add_yaxis(
                series_name="Energia Gerada (kWh)",
                y_axis=energia_gerada,
                yaxis_index=0,
                color=CORES_GRAFICOS['energia_gerada'],
                label_opts=opts.LabelOpts(is_show=False),
                linestyle_opts=opts.LineStyleOpts(width=3, type_="solid"),
                symbol="circle",
                symbol_size=8,
                is_smooth=True
            )
            .add_yaxis(
                series_name="Energia Perdida (kWh)",
                y_axis=energia_perdida,
                yaxis_index=0,  # Unificado no mesmo eixo
                color=CORES_GRAFICOS['energia_perdida'],
                label_opts=opts.LabelOpts(is_show=False),
                linestyle_opts=opts.LineStyleOpts(width=3, type_="solid"),
                symbol="circle",
                symbol_size=8,
                is_smooth=True
            )
        )
        
        # Adicionar linha pontilhada vermelha da generation se houver dados
        if df_generation is not None and not df_generation.empty and any(energia_gerada_bd):
            grafico_linhas = grafico_linhas.add_yaxis(
                series_name="Energia Gerada (BD)",
                y_axis=energia_gerada_bd,
                yaxis_index=0,
                color=CORES_GRAFICOS['energia_gerada_bd'],  # Vermelho
                label_opts=opts.LabelOpts(is_show=False),
                linestyle_opts=opts.LineStyleOpts(width=2, type_="dashed"),  # Pontilhada
                symbol="circle",
                symbol_size=6,
                is_smooth=True
            )
        
        # Estender eixo Y direito para irradiância
        grafico_linhas = grafico_linhas.extend_axis(
            yaxis=opts.AxisOpts(
                name="Irradiância (W/m²)",
                type_="value",
                position="right",
                max_=20000,  # Limite máximo de 20.000 W/m²
                name_textstyle_opts=opts.TextStyleOpts(color=CORES_GRAFICOS['irradiancia'])
            )
        ).set_global_opts(
            title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="cross"),
            legend_opts=opts.LegendOpts(pos_top="5%"),
            xaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(rotate=45)
            ),
            yaxis_opts=opts.AxisOpts(
                name="Energia (kWh)",  # Nome genérico para ambas
                type_="value",
                name_textstyle_opts=opts.TextStyleOpts(color="#333")
            ),
            datazoom_opts=[opts.DataZoomOpts(range_start=0, range_end=100)]
        )
        
        # Criar gráfico de barras para irradiância se houver dados
        if df_irradiancia is not None and not df_irradiancia.empty and any(irradiancia_valores):
            # Converter cor para RGBA com transparência
            cor_irradiancia_transparente = CORES_GRAFICOS['irradiancia']
            # Se a cor for hexadecimal, converter para RGBA com transparência
            if cor_irradiancia_transparente.startswith('#'):
                # Converter hex para RGB e adicionar transparência
                hex_color = cor_irradiancia_transparente.lstrip('#')
                r = int(hex_color[0:2], 16)
                g = int(hex_color[2:4], 16)
                b = int(hex_color[4:6], 16)
                cor_irradiancia_transparente = f"rgba({r}, {g}, {b}, 0.3)"  # 30% de opacidade
            
            grafico_barras = (
                Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
                .add_xaxis(xaxis_data=labels)
                .add_yaxis(
                    series_name="Irradiância (W/m²)",
                    y_axis=irradiancia_valores,
                    yaxis_index=1,  # Usar eixo Y direito
                    color=cor_irradiancia_transparente,
                    label_opts=opts.LabelOpts(is_show=False),
                    itemstyle_opts=opts.ItemStyleOpts(opacity=0.3),  # 30% de opacidade
                    bar_width="40%"  # Barras mais finas (40% da largura disponível)
                )
            )
            # Sobrepor gráfico de barras no gráfico de linhas
            grafico_linhas = grafico_linhas.overlap(grafico_barras)
        
        logger.debug(f"Gráfico de linhas de energia com dupla escala e barras de irradiância criado: {titulo}")
        return grafico_linhas
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de barras de energia: {e}")
        raise


def criar_grafico_ranking_inversores(df, top_n=10, titulo="Ranking de Inversores por Perda de Clipping"):
    """
    Cria um gráfico de barras horizontais com ranking de inversores por perda de clipping.
    
    Args:
        df (pd.DataFrame): DataFrame com métricas por inversor:
                          - equipment_id
                          - energia_perdida_kwh
                          - percentual_perda
        top_n (int): Número de inversores a mostrar
        titulo (str): Título do gráfico
        
    Returns:
        pyecharts.charts.Bar: Gráfico de barras horizontais
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para ranking de inversores.")
            return None
        
        # Ordenar por energia perdida (decrescente) e pegar top N
        df_sorted = df.sort_values('energia_perdida_kwh', ascending=False).head(top_n)
        
        # Preparar dados - usar inversor_numero se disponível, senão equipment_id
        if 'inversor_numero' in df_sorted.columns:
            inversores = ['Inv ' + str(inv_num) for inv_num in df_sorted['inversor_numero'].tolist()]
        else:
            inversores = ['Inv ' + str(eq_id) for eq_id in df_sorted['equipment_id'].tolist()]
        energia_perdida = df_sorted['energia_perdida_kwh'].tolist()
        
        # Reverter para mostrar maiores no topo
        inversores.reverse()
        energia_perdida.reverse()
        
        # Criar gráfico
        grafico = (
            Bar(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
            .add_xaxis(xaxis_data=inversores)
            .add_yaxis(
                series_name="Energia Perdida (kWh)",
                y_axis=energia_perdida,
                color=CORES_GRAFICOS['energia_perdida'],
                label_opts=opts.LabelOpts(position="right")
            )
            .reversal_axis()
            .set_global_opts(
                title_opts=opts.TitleOpts(title=titulo, pos_left="center"),
                tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
                xaxis_opts=opts.AxisOpts(name="Energia Perdida (kWh)"),
                yaxis_opts=opts.AxisOpts(name="Inversor")
            )
        )
        
        logger.debug(f"Gráfico de ranking de inversores criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico de ranking de inversores: {e}")
        raise


def criar_grafico_comparativo_skids(df, metrica='energia_gerada_kwh', titulo="Comparação entre Skids"):
    """
    Cria um gráfico de barras comparando skids por uma métrica específica.
    
    Args:
        df (pd.DataFrame): DataFrame com métricas por skid:
                          - skid_name
                          - energia_gerada_kwh
                          - energia_perdida_kwh
        metrica (str): Métrica a ser exibida ('energia_gerada_kwh' ou 'energia_perdida_kwh')
        titulo (str): Título do gráfico
        
    Returns:
        pyecharts.charts.Bar: Gráfico de barras
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para comparativo de skids.")
            return None
        
        # Ordenar por métrica (decrescente)
        df_sorted = df.sort_values(metrica, ascending=False)
        
        # Preparar dados
        skids = df_sorted['skid_name'].tolist()
        valores = df_sorted[metrica].tolist()
        
        # Determinar cor baseada na métrica
        cor = CORES_GRAFICOS['energia_gerada'] if 'gerada' in metrica else CORES_GRAFICOS['energia_perdida']
        nome_metrica = "Energia Gerada (kWh)" if 'gerada' in metrica else "Energia Perdida (kWh)"
        
        # Criar gráfico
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
        
        logger.debug(f"Gráfico comparativo de skids criado: {titulo}")
        return grafico
    
    except Exception as e:
        logger.error(f"Erro ao criar gráfico comparativo de skids: {e}")
        raise


def criar_grafico_pizza_percentual_perda(df, titulo="Distribuição de Perdas por Clipping"):
    """
    Cria um gráfico de pizza mostrando a distribuição de perdas entre inversores ou skids.
    
    Args:
        df (pd.DataFrame): DataFrame com:
                          - equipment_id ou skid_name: identificador
                          - energia_perdida_kwh: energia perdida
        titulo (str): Título do gráfico
        
    Returns:
        pyecharts.charts.Pie: Gráfico de pizza
    """
    try:
        if df.empty:
            logger.warning("DataFrame vazio recebido para gráfico de pizza.")
            return None
        
        # Determinar coluna de identificação
        if 'inversor_numero' in df.columns:
            # Usar número do inversor extraído do nome
            df = df.copy()
            df['label'] = 'Inv ' + df['inversor_numero'].astype(str)
        elif 'equipment_id' in df.columns:
            df = df.copy()
            df['label'] = 'Inv ' + df['equipment_id'].astype(str)
        elif 'skid_name' in df.columns:
            df = df.copy()
            df['label'] = df['skid_name'].astype(str)
        else:
            logger.error("DataFrame não possui coluna de identificação adequada.")
            return None
        
        # Pegar top 10 maiores perdedores
        df_top = df.nlargest(10, 'energia_perdida_kwh')
        
        # Preparar dados
        dados = [
            (row['label'], round(row['energia_perdida_kwh'], 2))
            for _, row in df_top.iterrows()
        ]
        
        # Criar gráfico
        grafico = (
            Pie(init_opts=opts.InitOpts(theme=ThemeType.LIGHT, width="100%", height="500px"))
            .add(
                series_name="Energia Perdida",
                data_pair=dados,
                radius=["40%", "70%"],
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


def renderizar_grafico_html(grafico):
    """
    Renderiza um gráfico PyEcharts em HTML para uso no Streamlit.
    
    Args:
        grafico: Objeto de gráfico PyEcharts
        
    Returns:
        str: String HTML do gráfico
    """
    try:
        if grafico is None:
            return "<p>Nenhum dado disponível para visualização.</p>"
        
        html = grafico.render_embed()
        return html
    
    except Exception as e:
        logger.error(f"Erro ao renderizar gráfico em HTML: {e}")
        return f"<p>Erro ao renderizar gráfico: {e}</p>"
