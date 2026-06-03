"""
Sistema de Análise de Clipping para Inversores Solares
=======================================================
Interface Streamlit para visualização e análise de perdas por clipping.

CONCEITO DE CLIPPING:
- Quando a irradiância solar excede a capacidade do inversor (253 kW)
- O excesso de energia é "cortado" e perdido
- Este sistema quantifica essas perdas para análise de eficiência
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), 'src')))

import streamlit as st
import pandas as pd
import logging
import calendar
from datetime import datetime
import streamlit.components.v1 as components

# Importações dos módulos internos
from database.consultas import (
    obter_lista_usinas,
    obter_anos_meses_disponiveis,
    obter_dados_potencia,
    obter_relacao_equipment_skid,
    obter_nome_usina,
    extrair_numero_inversor,
    obter_dados_generation,
    obter_irradiancia_diaria
)
from database.conexao import testar_conexao
from calculos.janela_analise import identificar_janela_analise, adicionar_marcadores_dia
from calculos.irradiancia_referencia import calcular_irradiancia_referencia_diaria, adicionar_coluna_irradiancia_referencia
from calculos.clipping import (
    calcular_metricas_por_equipamento_dia,
    calcular_metricas_total_dia,
    calcular_metricas_por_skid_dia,
    calcular_metricas_mensais
)
from visualizacoes.graficos import (
    criar_grafico_serie_temporal,
    criar_grafico_barras_energia,
    criar_grafico_barras_dia_unico,
    criar_grafico_barras_inversores_dia,
    criar_grafico_ranking_inversores,
    criar_grafico_comparativo_skids,
    criar_grafico_pizza_percentual_perda,
    renderizar_grafico_html
)
from config import POTENCIA_NOMINAL, POTENCIA_MINIMA, LOG_LEVEL, LOG_FORMAT
from database.insercao_dados_bd import executar_insercoes_clipping

logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)

# Configuração da página Streamlit
st.set_page_config(
    page_title="Análise de Clipping - Inversores Solares",
    page_icon="☀️",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================== FUNÇÕES DE CARREGAMENTO (CACHE) ====================

@st.cache_data(ttl=3600)
def carregar_usinas():
    """Carrega lista de usinas do banco (cache 1 hora)."""
    try:
        return obter_lista_usinas()
    except Exception as e:
        st.error(f"Erro ao carregar usinas: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=3600)
def carregar_periodos_disponiveis(id_usina):
    """Carrega períodos disponíveis para uma usina (cache 1 hora)."""
    try:
        id_usina = int(id_usina)
        return obter_anos_meses_disponiveis(id_usina)
    except Exception as e:
        st.error(f"Erro ao carregar períodos: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=600)
def carregar_dados_completos(id_usina, ano, mes, data_inicio=None, data_fim=None):
    """
    Carrega e processa todos os dados necessários (cache 10 min).
    
    Args:
        id_usina: ID da usina
        ano: Ano dos dados
        mes: Mês dos dados
        data_inicio: Data inicial do range (opcional). Se None, usa dia 1 do mês.
        data_fim: Data final do range (opcional). Se None, usa último dia do mês.
    
    Returns:
        tuple: (dados_janela, parametros_regua, relacao_skid, dados_brutos)
    """
    try:
        if data_inicio and data_fim:
            periodo_str = f"{data_inicio.strftime('%d/%m/%Y')} a {data_fim.strftime('%d/%m/%Y')}"
        else:
            periodo_str = f"{mes:02d}/{ano}"
        
        with st.spinner(f"Carregando dados da usina ({periodo_str})..."):
            id_usina, ano, mes = int(id_usina), int(ano), int(mes)
            
            # Carrega dados brutos de potência (com filtro de range de datas)
            dados_brutos = obter_dados_potencia(id_usina, ano, mes, data_inicio, data_fim)
            if dados_brutos.empty:
                return None, None, None, None
            
            # Aplica janela de análise
            dados_janela = identificar_janela_analise(dados_brutos)
            dados_janela = adicionar_marcadores_dia(dados_janela)
            
            # Calcula régua de saturação
            parametros_regua = calcular_irradiancia_referencia_diaria(dados_janela)
            
            # Adiciona coluna de irradiância de referência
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
            
            # Carrega relação inversores-skids
            relacao_skid = obter_relacao_equipment_skid()
            
            return dados_janela, parametros_regua, relacao_skid, dados_brutos
    
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        return None, None, None, None


def formatar_numero(valor, casas_decimais=2, unidade=""):
    """Formata números para exibição (ex: 1.234,56 kWh)."""
    if pd.isna(valor):
        return "N/A"
    return f"{valor:,.{casas_decimais}f} {unidade}".strip()


# ==================== INTERFACE PRINCIPAL ====================

def main():
    """Função principal da aplicação Streamlit."""
    
    st.title("☀️ Sistema de Análise de Clipping - Inversores Solares")
    st.markdown("---")
    
    # Testa conexão com banco
    if not testar_conexao():
        st.error("❌ Não foi possível conectar ao banco de dados. Verifique as configurações.")
        return
    
    # ==================== SIDEBAR - FILTROS ====================
    with st.sidebar:
        st.header("⚙️ Configurações")
        
        # Seleção de usina
        df_usinas = carregar_usinas()
        if df_usinas.empty:
            st.error("Nenhuma usina encontrada no banco de dados.")
            return
        
        usina_selecionada = st.selectbox(
            "Selecione a Usina:",
            options=df_usinas['id'].tolist(),
            format_func=lambda x: df_usinas[df_usinas['id'] == x]['name'].values[0]
        )
        
        # Seleção de período
        df_periodos = carregar_periodos_disponiveis(usina_selecionada)
        if df_periodos.empty:
            st.warning("Nenhum período disponível para esta usina.")
            anos_disponiveis = []
            meses_disponiveis = []
        else:
            anos_disponiveis = sorted(df_periodos['ano'].unique(), reverse=True)
            meses_disponiveis = []
        
        # Seleção de ano (só mostra se houver anos disponíveis)
        ano_selecionado = None
        mes_selecionado = None
        
        if anos_disponiveis:
            ano_selecionado = st.selectbox("Selecione o Ano:", options=anos_disponiveis)
            
            meses_disponiveis = sorted(
                df_periodos[df_periodos['ano'] == ano_selecionado]['mes'].unique()
            )
        
        nomes_meses = {
            1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
            5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
            9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
        }
        
        # Seleção de mês (só mostra se houver meses disponíveis)
        if meses_disponiveis:
            mes_selecionado = st.selectbox(
                "Selecione o Mês:",
                options=meses_disponiveis,
                format_func=lambda x: nomes_meses.get(x, str(x))
            )
        
        st.markdown("---")
        
        # Seção Dados - Range de datas
        st.subheader("📅 Período de Análise")
        
        # Seletor de range de datas (só aparece após selecionar ano e mês)
        data_inicio = None
        data_fim = None
        
        if ano_selecionado is not None and mes_selecionado is not None:
            from datetime import date
            dias_no_mes = calendar.monthrange(ano_selecionado, mes_selecionado)[1]
            
            # Data mínima e máxima do mês selecionado
            data_min_mes = date(ano_selecionado, mes_selecionado, 1)
            data_max_mes = date(ano_selecionado, mes_selecionado, dias_no_mes)
            
            col_data1, col_data2 = st.columns(2)
            
            with col_data1:
                data_inicio = st.date_input(
                    "Data Início:",
                    value=data_min_mes,
                    min_value=data_min_mes,
                    max_value=data_max_mes,
                    format="DD/MM/YYYY"
                )
            
            with col_data2:
                data_fim = st.date_input(
                    "Data Fim:",
                    value=data_max_mes,
                    min_value=data_min_mes,
                    max_value=data_max_mes,
                    format="DD/MM/YYYY"
                )
            
            # Valida se data_fim >= data_inicio
            if data_inicio and data_fim and data_fim < data_inicio:
                st.error("⚠️ Data fim deve ser maior ou igual à data início!")
                data_fim = data_inicio
            
            # Mostra quantidade de dias selecionados
            if data_inicio and data_fim:
                dias_selecionados = (data_fim - data_inicio).days + 1
                st.info(f"📆 Período: {dias_selecionados} dia(s) selecionado(s)")
        
        st.markdown("---")
        
        # Filtros opcionais
        st.subheader("🔍 Filtros Adicionais")
        
        filtrar_por_inversor = st.checkbox("Filtrar por Inversor Específico")
        inversor_especifico = None
        if filtrar_por_inversor:
            inversor_especifico = st.number_input("ID do Inversor:", min_value=1, step=1)
        
        filtrar_por_skid = st.checkbox("Filtrar por Skid Específico")
        skid_especifico = None
        if filtrar_por_skid:
            skid_especifico = st.text_input("Nome do Skid:")
        
        st.markdown("---")
        
        # Botão para carregar dados
        dados_podem_ser_carregados = (
            ano_selecionado is not None and 
            mes_selecionado is not None and 
            data_inicio is not None and 
            data_fim is not None and
            data_fim >= data_inicio
        )
        
        carregar_dados_btn = st.button(
            "📥 Carregar Dados",
            type="primary",
            disabled=not dados_podem_ser_carregados,
            use_container_width=True
        )
        
        if not dados_podem_ser_carregados:
            st.info("Selecione usina, ano, mês e período de datas para carregar os dados.")
        
        st.markdown("---")
        
        # Parâmetros técnicos
        with st.expander("ℹ️ Parâmetros Técnicos"):
            st.write(f"**Potência Nominal:** {POTENCIA_NOMINAL} kW")
            st.write(f"**Potência Mínima:** {POTENCIA_MINIMA} kW")
            st.write(f"**Janela de Análise:** Início quando P ≥ {POTENCIA_MINIMA} kW, Fim às 18h30")
    
    # ==================== ÁREA PRINCIPAL ====================
    
    # Inicializa variáveis do session_state se não existirem
    if 'dados_carregados' not in st.session_state:
        st.session_state.dados_carregados = False
        st.session_state.dados_janela = None
        st.session_state.parametros_regua = None
        st.session_state.relacao_skid = None
        st.session_state.dados_brutos = None
        st.session_state.ultimo_filtro = None
        st.session_state.data_inicio = None
        st.session_state.data_fim = None
    
    # Verifica se os filtros mudaram (para resetar o estado se necessário)
    filtro_atual = (usina_selecionada, ano_selecionado, mes_selecionado, data_inicio, data_fim)
    if st.session_state.ultimo_filtro != filtro_atual:
        st.session_state.dados_carregados = False
    
    # Se o botão foi clicado, carrega os dados
    if carregar_dados_btn:
        if ano_selecionado is not None and mes_selecionado is not None and data_inicio is not None and data_fim is not None:
            dados_janela, parametros_regua, relacao_skid, dados_brutos = carregar_dados_completos(
                usina_selecionada, ano_selecionado, mes_selecionado, data_inicio, data_fim
            )
            
            # Armazena no session_state
            st.session_state.dados_janela = dados_janela
            st.session_state.parametros_regua = parametros_regua
            st.session_state.relacao_skid = relacao_skid
            st.session_state.dados_brutos = dados_brutos
            st.session_state.dados_carregados = True
            st.session_state.ultimo_filtro = filtro_atual
            st.session_state.data_inicio = data_inicio
            st.session_state.data_fim = data_fim
    
    # Recupera dados do session_state
    dados_janela = st.session_state.dados_janela
    parametros_regua = st.session_state.parametros_regua
    relacao_skid = st.session_state.relacao_skid
    dados_brutos = st.session_state.dados_brutos
    
    # Se os dados não foram carregados ainda, mostra mensagem e retorna
    if not st.session_state.dados_carregados:
        st.info("👈 Selecione os filtros na barra lateral e clique em **Carregar Dados** para visualizar a análise.")
        return
    
    if dados_janela is None or dados_janela.empty:
        st.warning("Nenhum dado disponível para o período selecionado.")
        return
    
    # Aplica filtros de inversor/skid
    dados_filtrados = dados_janela.copy()
    dados_brutos_filtrados = dados_brutos.copy() if dados_brutos is not None else None
    
    if filtrar_por_inversor and inversor_especifico is not None:
        inversor_especifico = int(inversor_especifico)
        
        # Mapeia inverter_numero para filtrar
        dados_filtrados = dados_filtrados.merge(
            relacao_skid[['equipment_id', 'inversor_numero']],
            on='equipment_id', how='left'
        )
        dados_filtrados['inversor_numero'] = dados_filtrados['inversor_numero'].fillna(
            dados_filtrados['equipment_id']
        ).astype(int)
        dados_filtrados = dados_filtrados[dados_filtrados['inversor_numero'] == inversor_especifico]
        
        if dados_filtrados.empty:
            st.warning(f"Nenhum dado encontrado para o inversor {inversor_especifico}.")
            return
        
        # Aplica mesmo filtro aos dados brutos
        if dados_brutos_filtrados is not None:
            dados_brutos_filtrados = dados_brutos_filtrados.merge(
                relacao_skid[['equipment_id', 'inversor_numero']],
                on='equipment_id', how='left'
            )
            dados_brutos_filtrados['inversor_numero'] = dados_brutos_filtrados['inversor_numero'].fillna(
                dados_brutos_filtrados['equipment_id']
            ).astype(int)
            dados_brutos_filtrados = dados_brutos_filtrados[
                dados_brutos_filtrados['inversor_numero'] == inversor_especifico
            ]
    
    if filtrar_por_skid and skid_especifico:
        skid_especifico = str(skid_especifico).strip()
        equipamentos_skid = relacao_skid[
            relacao_skid['skid_name'].astype(str).str.strip().str.lower() == skid_especifico.lower()
        ]['equipment_id'].tolist()
        
        if not equipamentos_skid:
            skids_disponiveis = sorted(relacao_skid['skid_name'].astype(str).str.strip().unique().tolist())
            st.warning(f"Skid '{skid_especifico}' não encontrado. Disponíveis: {skids_disponiveis}")
            return
        
        if dados_filtrados['equipment_id'].dtype != 'int64':
            dados_filtrados['equipment_id'] = dados_filtrados['equipment_id'].astype(int)
        dados_filtrados = dados_filtrados[dados_filtrados['equipment_id'].isin(equipamentos_skid)]
        
        if dados_filtrados.empty:
            st.warning(f"Nenhum dado encontrado para o skid '{skid_especifico}'.")
            return
        
        # Aplica mesmo filtro aos dados brutos
        if dados_brutos_filtrados is not None:
            if dados_brutos_filtrados['equipment_id'].dtype != 'int64':
                dados_brutos_filtrados['equipment_id'] = dados_brutos_filtrados['equipment_id'].astype(int)
            dados_brutos_filtrados = dados_brutos_filtrados[
                dados_brutos_filtrados['equipment_id'].isin(equipamentos_skid)
            ]
    
    # Calcula métricas
    with st.spinner("Calculando métricas..."):
        metricas_por_inversor = calcular_metricas_por_equipamento_dia(
            dados_filtrados, parametros_regua, dados_brutos_filtrados
        )
        metricas_totais_dia = calcular_metricas_total_dia(
            dados_filtrados, parametros_regua, dados_brutos_filtrados
        )
        metricas_por_skid = calcular_metricas_por_skid_dia(
            dados_filtrados, parametros_regua, relacao_skid, dados_brutos_filtrados
        )
        
        # Adiciona informações do inversor às métricas
        if not metricas_por_inversor.empty and 'equipment_id' in metricas_por_inversor.columns:
            metricas_por_inversor = metricas_por_inversor.merge(
                relacao_skid[['equipment_id', 'inversor_numero', 'equipment_name']],
                on='equipment_id', how='left'
            )
            metricas_por_inversor['inversor_numero'] = metricas_por_inversor['inversor_numero'].fillna(
                metricas_por_inversor['equipment_id']
            ).astype(int)
            
            # Adiciona irradiância de referência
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
    
    # ==================== INSERÇÃO NO BANCO DE DADOS ====================
    # Insere/atualiza valores de clipping nas tabelas generation, generation_inverter e generation_skid
    with st.spinner("Salvando dados de clipping no banco..."):
        try:
            resultado_insercao = executar_insercoes_clipping(
                power_station_id=usina_selecionada,
                df_metricas_inversor=metricas_por_inversor,
                df_metricas_skid=metricas_por_skid,
                df_metricas_total=metricas_totais_dia,
                relacao_skid=relacao_skid,
                dados_filtrados=dados_filtrados,
                parametros_regua=parametros_regua
            )
            
            if resultado_insercao['sucesso']:
                total_registros = (
                    resultado_insercao['generation_inverter'] +
                    resultado_insercao['generation_skid'] +
                    resultado_insercao['generation']
                )
                st.success(f"✅ Dados salvos no banco: {total_registros} registros atualizados")
                logger.info(f"Inserção BD concluída: {resultado_insercao}")
            else:
                st.warning(f"⚠️ Erro ao salvar no banco: {resultado_insercao['erro']}")
                logger.warning(f"Erro na inserção BD: {resultado_insercao['erro']}")
        except Exception as e:
            st.warning(f"⚠️ Erro ao salvar no banco: {e}")
            logger.error(f"Erro na inserção BD: {e}")
    
    # Agrega para métricas do período (quando mais de 1 dia)
    metricas_inversor_periodo = calcular_metricas_mensais(metricas_por_inversor)
    metricas_totais_periodo = calcular_metricas_mensais(metricas_totais_dia)
    metricas_skid_periodo = calcular_metricas_mensais(metricas_por_skid)
    
    # Recupera datas do session_state
    data_inicio_atual = st.session_state.data_inicio
    data_fim_atual = st.session_state.data_fim
    
    # Verifica se é análise de um único dia
    is_dia_unico = (data_inicio_atual == data_fim_atual) if data_inicio_atual and data_fim_atual else False
    
    # Carrega dados da tabela generation (com range de datas)
    df_generation = None
    try:
        df_generation = obter_dados_generation(usina_selecionada, ano_selecionado, mes_selecionado, data_inicio_atual, data_fim_atual)
        if df_generation.empty:
            df_generation = None
    except Exception as e:
        logger.warning(f"Erro ao buscar generation: {e}")
    
    # Carrega irradiância diária (com range de datas)
    df_irradiancia = None
    try:
        df_irradiancia = obter_irradiancia_diaria(usina_selecionada, ano_selecionado, mes_selecionado, data_inicio_atual, data_fim_atual)
        if df_irradiancia.empty:
            df_irradiancia = None
    except Exception as e:
        logger.warning(f"Erro ao buscar irradiância: {e}")
    
    # ==================== CARDS DE MÉTRICAS RESUMIDAS ====================
    
    # Define título do período
    if is_dia_unico and data_inicio_atual:
        periodo_titulo = f"Dia {data_inicio_atual.strftime('%d/%m/%Y')}"
    elif data_inicio_atual and data_fim_atual:
        periodo_titulo = f"{data_inicio_atual.strftime('%d/%m')} a {data_fim_atual.strftime('%d/%m/%Y')}"
    else:
        periodo_titulo = f"{nomes_meses.get(mes_selecionado, mes_selecionado)}/{ano_selecionado}"
    
    st.header(f"📊 Métricas Resumidas - {periodo_titulo}")
    
    # Para os cards de métricas, sempre usa os dados diários e soma/média tudo
    # Isso garante que os totais estejam corretos independente de ser 1 ou N dias
    metricas_exibicao = metricas_totais_dia
    
    if not metricas_exibicao.empty:
        energia_gerada_total = round(metricas_exibicao['energia_gerada_kwh'].sum(), 2)
        energia_perdida_total = round(metricas_exibicao['energia_perdida_kwh'].sum(), 2)
        percentual_perda = round((energia_perdida_total / energia_gerada_total * 100) if energia_gerada_total > 0 else 0, 2)
        irradiancia_media = round(metricas_exibicao['irradiancia_media_wm2'].mean(), 2)
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric(label="⚡ Energia Gerada", value=formatar_numero(energia_gerada_total, 2, "kWh"))
        with col2:
            st.metric(label="📉 Energia Perdida", value=formatar_numero(energia_perdida_total, 2, "kWh"), delta=f"-{percentual_perda:.2f}%")
        with col3:
            st.metric(label="☀️ Irradiância Média", value=formatar_numero(irradiancia_media, 2, "W/m²"))
        with col4:
            st.metric(label="📊 Percentual de Perda", value=f"{percentual_perda:.2f}%")
    
    st.markdown("---")
    
    # ==================== TABS DE VISUALIZAÇÕES ====================
    
    tab1, tab2, tab3, tab4 = st.tabs([
        "🌐 Análise Total",
        "📈 Análise por Inversor",
        "🔧 Análise por Skid",
        "🏆 Rankings e Comparativos"
    ])
    
    # TAB 1: Análise Total
    with tab1:
        st.header("Análise Total da Usina")
        
        # Para dia único, mostra dados do dia; para múltiplos dias, mostra dados diários (não agregados!)
        # O gráfico de linha precisa dos dados por dia para plotar corretamente
        metricas = metricas_totais_dia  # Sempre usa dados diários para os gráficos
        titulo_grafico = f"Energia Total - {periodo_titulo}"
        
        if not metricas.empty:
            # Usa gráfico de barras APENAS para dia único, linhas para múltiplos dias
            if is_dia_unico:
                grafico = criar_grafico_barras_dia_unico(
                    metricas, titulo=titulo_grafico,
                    df_generation=df_generation, df_irradiancia=df_irradiancia
                )
            else:
                grafico = criar_grafico_barras_energia(
                    metricas, titulo=titulo_grafico,
                    df_generation=df_generation, df_irradiancia=df_irradiancia
                )
            if grafico:
                components.html(renderizar_grafico_html(grafico), height=550)
            
            st.markdown("---")
            st.subheader("📋 Dados Detalhados")
            
            tabela = metricas.copy()
            for col in tabela.select_dtypes(include=['float64', 'float32']).columns:
                tabela[col] = tabela[col].round(2)
            st.dataframe(tabela, use_container_width=True)
        else:
            st.info("Nenhum dado disponível para esta visualização.")
    
    # TAB 2: Análise por Inversor
    with tab2:
        st.header("Análise por Inversor")
        
        # Para dia único, mostra por inversor do dia
        # Para múltiplos dias, mostra agregado por inversor (sem a dimensão de data)
        metricas = metricas_por_inversor if is_dia_unico else metricas_inversor_periodo
        
        if not metricas.empty:
            # Usa gráfico de barras APENAS para dia único
            # Para múltiplos dias, também usa barras pois agrega por inversor (não por data)
            if is_dia_unico:
                grafico = criar_grafico_barras_inversores_dia(metricas, titulo=f"Energia por Inversor - {periodo_titulo}")
            else:
                # Para múltiplos dias, usa gráfico de barras agrupado por inversor
                grafico = criar_grafico_barras_inversores_dia(metricas, titulo=f"Energia por Inversor - {periodo_titulo}")
            if grafico:
                components.html(renderizar_grafico_html(grafico), height=550)
            
            st.markdown("---")
            st.subheader("📋 Dados Detalhados")
            
            tabela = metricas.sort_values('energia_perdida_kwh', ascending=False).copy()
            
            if 'inversor_numero' in tabela.columns:
                tabela = tabela.sort_values('inversor_numero', ascending=True)
                tabela['Inversor'] = 'Inv ' + tabela['inversor_numero'].astype(str)
                colunas = ['Inversor'] + [c for c in tabela.columns if c != 'Inversor']
                tabela = tabela[colunas]
            
            for col in tabela.select_dtypes(include=['float64', 'float32']).columns:
                tabela[col] = tabela[col].round(2)
            st.dataframe(tabela, use_container_width=True)
        else:
            st.info("Nenhum dado disponível para esta visualização.")
    
    # TAB 3: Análise por Skid
    with tab3:
        st.header(f"Análise por Skid - {periodo_titulo}")
        
        # Para dia único, mostra do dia; para múltiplos dias, mostra agregado
        metricas = metricas_por_skid if is_dia_unico else metricas_skid_periodo
        
        if not metricas.empty:
            col1, col2 = st.columns(2)
            
            with col1:
                grafico_gerada = criar_grafico_comparativo_skids(
                    metricas, metrica='energia_gerada_kwh', titulo="Energia Gerada por Skid"
                )
                if grafico_gerada:
                    components.html(renderizar_grafico_html(grafico_gerada), height=550)
            
            with col2:
                grafico_perdida = criar_grafico_comparativo_skids(
                    metricas, metrica='energia_perdida_kwh', titulo="Energia Perdida por Skid"
                )
                if grafico_perdida:
                    components.html(renderizar_grafico_html(grafico_perdida), height=550)
            
            st.markdown("---")
            st.subheader("📋 Dados Detalhados")
            
            tabela = metricas.copy()
            for col in tabela.select_dtypes(include=['float64', 'float32']).columns:
                tabela[col] = tabela[col].round(2)
            st.dataframe(tabela, use_container_width=True)
        else:
            st.info("Nenhum dado disponível para esta visualização.")
    
    # TAB 4: Rankings e Comparativos
    with tab4:
        st.header(f"Rankings e Comparativos - {periodo_titulo}")
        
        # Para dia único, usa métricas do dia; para múltiplos dias, usa agregado
        metricas = metricas_por_inversor if is_dia_unico else metricas_inversor_periodo
        
        if not metricas.empty:
            st.subheader("🏆 Top 10 Inversores com Maior Perda")
            grafico_ranking = criar_grafico_ranking_inversores(metricas, top_n=10, titulo="Ranking de Perdas por Clipping")
            if grafico_ranking:
                components.html(renderizar_grafico_html(grafico_ranking), height=550)
            
            st.markdown("---")
            
            st.subheader("🥧 Distribuição de Perdas")
            grafico_pizza = criar_grafico_pizza_percentual_perda(metricas, titulo="Distribuição de Perdas entre Inversores")
            if grafico_pizza:
                components.html(renderizar_grafico_html(grafico_pizza), height=550)
        else:
            st.info("Nenhum dado disponível para esta visualização.")
    
    # ==================== RODAPÉ ====================
    st.markdown("---")
    st.markdown(
        """
        <div style='text-align: center; color: gray;'>
            <p>Sistema de Análise de Clipping para Inversores Solares</p>
            <p>Desenvolvido por: ATI - Automação e Tecnologia da Informação</p>
        </div>
        """,
        unsafe_allow_html=True
    )


if __name__ == "__main__":
    main()
