"""
Sistema de Análise de Clipping para Inversores Solares
Desenvolvido por: ATI - Automação e Tecnologia da Informação

Interface Streamlit para visualização e análise de perdas por clipping em usinas solares.
"""

import streamlit as st
import pandas as pd
import logging
from datetime import datetime
import streamlit.components.v1 as components

# Importar módulos do sistema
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
    criar_grafico_ranking_inversores,
    criar_grafico_comparativo_skids,
    criar_grafico_pizza_percentual_perda,
    renderizar_grafico_html
)
from config import POTENCIA_NOMINAL, POTENCIA_MINIMA, LOG_LEVEL, LOG_FORMAT

# Configurar logging
logging.basicConfig(level=LOG_LEVEL, format=LOG_FORMAT)
logger = logging.getLogger(__name__)

# Configuração da página
st.set_page_config(
    page_title="Análise de Clipping - Inversores Solares",
    page_icon="☀️",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==================== FUNÇÕES AUXILIARES ====================

@st.cache_data(ttl=3600)
def carregar_usinas():
    """Carrega lista de usinas do banco de dados."""
    try:
        return obter_lista_usinas()
    except Exception as e:
        st.error(f"Erro ao carregar usinas: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=3600)
def carregar_periodos_disponiveis(id_usina):
    """Carrega períodos disponíveis para uma usina."""
    try:
        # Garantir que id_usina seja inteiro
        id_usina = int(id_usina)
        return obter_anos_meses_disponiveis(id_usina)
    except Exception as e:
        st.error(f"Erro ao carregar períodos disponíveis: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=600)
def carregar_dados_completos(id_usina, ano, mes):
    """Carrega e processa todos os dados necessários."""
    try:
        with st.spinner("Carregando dados da usina..."):
            # Garantir que os valores sejam inteiros
            id_usina = int(id_usina)
            ano = int(ano)
            mes = int(mes)
            
            # Carregar dados brutos
            df_dados = obter_dados_potencia(id_usina, ano, mes)
            
            if df_dados.empty:
                return None, None, None, None
            
            # Identificar janela de análise
            df_janela = identificar_janela_analise(df_dados)
            df_janela = adicionar_marcadores_dia(df_janela)
            
            # Calcular irradiância de referência
            irradiancia_ref = calcular_irradiancia_referencia_diaria(df_janela)
            
            # Adicionar coluna de referência ao DataFrame (régua baseada em saturação real)
            # irradiancia_ref é {equipment_id: {data: {'irradiancia_ref_saturacao': val, ...}}}
            
            # Função auxiliar para extrair métricas
            def get_ref_metric(row, metric='irradiancia_ref_saturacao'):
                equip_id = row['equipment_id']
                data = row['data']
                if equip_id in irradiancia_ref and data in irradiancia_ref[equip_id]:
                    dados = irradiancia_ref[equip_id][data]
                    if isinstance(dados, dict):
                        return dados.get(metric, 0)
                    else:
                        return dados
                return 0

            # Garantir coluna de data
            if 'data' not in df_janela.columns:
                df_janela['data'] = pd.to_datetime(df_janela['date_time']).dt.date

            # Adicionar coluna de irradiância de referência (régua)
            df_janela['irradiancia_referencia'] = df_janela.apply(
                lambda row: get_ref_metric(row, 'irradiancia_ref_saturacao'), axis=1
            )
            
            # Carregar relação equipment-skid
            df_relacao_skid = obter_relacao_equipment_skid()
            
            return df_janela, irradiancia_ref, df_relacao_skid, df_dados
    
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        return None, None, None, None


def formatar_numero(valor, casas_decimais=2, unidade=""):
    """Formata números para exibição."""
    if pd.isna(valor):
        return "N/A"
    return f"{valor:,.{casas_decimais}f} {unidade}".strip()


# ==================== INTERFACE PRINCIPAL ====================

def main():
    """Função principal da aplicação."""
    
    # Título
    st.title("☀️ Sistema de Análise de Clipping - Inversores Solares")
    st.markdown("---")
    
    # Testar conexão com banco de dados
    if not testar_conexao():
        st.error("❌ Não foi possível conectar ao banco de dados. Verifique as configurações.")
        return
    
    # ==================== SIDEBAR - FILTROS ====================
    with st.sidebar:
        st.header("⚙️ Configurações")
        
        # Carregar usinas
        df_usinas = carregar_usinas()
        
        if df_usinas.empty:
            st.error("Nenhuma usina encontrada no banco de dados.")
            return
        
        # Seleção de usina
        usina_selecionada = st.selectbox(
            "Selecione a Usina:",
            options=df_usinas['id'].tolist(),
            format_func=lambda x: df_usinas[df_usinas['id'] == x]['name'].values[0]
        )
        
        # Carregar períodos disponíveis
        df_periodos = carregar_periodos_disponiveis(usina_selecionada)
        
        if df_periodos.empty:
            st.error("Nenhum período disponível para esta usina.")
            return
        
        # Seleção de ano
        anos_disponiveis = sorted(df_periodos['ano'].unique(), reverse=True)
        ano_selecionado = st.selectbox("Selecione o Ano:", options=anos_disponiveis)
        
        # Seleção de mês
        meses_disponiveis = sorted(
            df_periodos[df_periodos['ano'] == ano_selecionado]['mes'].unique()
        )
        meses_nomes = {
            1: "Janeiro", 2: "Fevereiro", 3: "Março", 4: "Abril",
            5: "Maio", 6: "Junho", 7: "Julho", 8: "Agosto",
            9: "Setembro", 10: "Outubro", 11: "Novembro", 12: "Dezembro"
        }
        mes_selecionado = st.selectbox(
            "Selecione o Mês:",
            options=meses_disponiveis,
            format_func=lambda x: meses_nomes.get(x, str(x))
        )
        
        st.markdown("---")
        
        # Tipo de visualização
        tipo_visualizacao = st.radio(
            "Tipo de Visualização:",
            options=["Diária", "Mensal"],
            index=0
        )
        
        st.markdown("---")
        
        # Filtros opcionais
        st.subheader("🔍 Filtros Adicionais")
        
        filtro_inversor = st.checkbox("Filtrar por Inversor Específico")
        inversor_especifico = None
        if filtro_inversor:
            inversor_especifico = st.number_input(
                "ID do Inversor:",
                min_value=1,
                step=1
            )
        
        filtro_skid = st.checkbox("Filtrar por Skid Específico")
        skid_especifico = None
        if filtro_skid:
            skid_especifico = st.text_input("Nome do Skid:")
        
        st.markdown("---")
        
        # Informações técnicas
        with st.expander("ℹ️ Parâmetros Técnicos"):
            st.write(f"**Potência Nominal:** {POTENCIA_NOMINAL} kW")
            st.write(f"**Potência Mínima:** {POTENCIA_MINIMA} kW")
            st.write(f"**Janela de Análise:** Início quando P ≥ {POTENCIA_MINIMA} kW, Fim às 18h30")
    
    # ==================== ÁREA PRINCIPAL ====================
    
    # Carregar dados
    df_janela, irradiancia_ref, df_relacao_skid, df_dados_completos = carregar_dados_completos(
        usina_selecionada, ano_selecionado, mes_selecionado
    )
    
    if df_janela is None or df_janela.empty:
        st.warning("Nenhum dado disponível para o período selecionado.")
        return
    
    # Aplicar filtros
    df_filtrado = df_janela.copy()
    
    if filtro_inversor and inversor_especifico is not None:
        # Garantir que ambos sejam do mesmo tipo para comparação correta
        inversor_especifico = int(inversor_especifico)
        
        # Adicionar número do inversor ao DataFrame filtrado
        df_filtrado = df_filtrado.merge(
            df_relacao_skid[['equipment_id', 'inversor_numero']],
            on='equipment_id',
            how='left'
        )
        # Preencher valores faltantes com equipment_id como fallback
        df_filtrado['inversor_numero'] = df_filtrado['inversor_numero'].fillna(
            df_filtrado['equipment_id']
        ).astype(int)
        
        # Filtrar pelo número do inversor (extraído do nome)
        df_filtrado = df_filtrado[df_filtrado['inversor_numero'] == inversor_especifico]
        if df_filtrado.empty:
            st.warning(f"Nenhum dado encontrado para o inversor {inversor_especifico}.")
            return
    
    if filtro_skid and skid_especifico:
        # Buscar equipamentos do skid (comparação case-insensitive e com strip)
        skid_especifico = str(skid_especifico).strip()
        equipamentos_skid = df_relacao_skid[
            df_relacao_skid['skid_name'].astype(str).str.strip().str.lower() == skid_especifico.lower()
        ]['equipment_id'].tolist()
        
        if not equipamentos_skid:
            st.warning(f"Nenhum equipamento encontrado para o skid '{skid_especifico}'. Skids disponíveis: {sorted(df_relacao_skid['skid_name'].astype(str).str.strip().unique().tolist())}")
            return
        
        # Converter equipment_id para int se necessário
        if df_filtrado['equipment_id'].dtype != 'int64':
            df_filtrado['equipment_id'] = df_filtrado['equipment_id'].astype(int)
        
        df_filtrado = df_filtrado[df_filtrado['equipment_id'].isin(equipamentos_skid)]
        if df_filtrado.empty:
            st.warning(f"Nenhum dado encontrado para o skid '{skid_especifico}'.")
            return
    
    # Preparar dados brutos para cálculo de energia gerada (sem filtros de janela)
    # Aplicar apenas filtros de inversor/skid se houver, mas manter TODOS os dados do dia
    df_dados_brutos_para_energia = df_dados_completos.copy() if df_dados_completos is not None else None
    
    if df_dados_brutos_para_energia is not None and not df_dados_brutos_para_energia.empty:
        # Aplicar mesmos filtros de inversor/skid aos dados brutos (se houver)
        if filtro_inversor and inversor_especifico is not None:
            inversor_especifico = int(inversor_especifico)
            df_dados_brutos_para_energia = df_dados_brutos_para_energia.merge(
                df_relacao_skid[['equipment_id', 'inversor_numero']],
                on='equipment_id',
                how='left'
            )
            df_dados_brutos_para_energia['inversor_numero'] = df_dados_brutos_para_energia['inversor_numero'].fillna(
                df_dados_brutos_para_energia['equipment_id']
            ).astype(int)
            df_dados_brutos_para_energia = df_dados_brutos_para_energia[
                df_dados_brutos_para_energia['inversor_numero'] == inversor_especifico
            ]
        
        if filtro_skid and skid_especifico:
            skid_especifico = str(skid_especifico).strip()
            equipamentos_skid = df_relacao_skid[
                df_relacao_skid['skid_name'].astype(str).str.strip().str.lower() == skid_especifico.lower()
            ]['equipment_id'].tolist()
            if equipamentos_skid:
                if df_dados_brutos_para_energia['equipment_id'].dtype != 'int64':
                    df_dados_brutos_para_energia['equipment_id'] = df_dados_brutos_para_energia['equipment_id'].astype(int)
                df_dados_brutos_para_energia = df_dados_brutos_para_energia[
                    df_dados_brutos_para_energia['equipment_id'].isin(equipamentos_skid)
                ]
    
    # Resetar e inicializar logger do debugger para sobrescrever o arquivo de log
    from calculos.clipping import resetar_logger_debugger, obter_logger_debugger, debug_print, configurar_debugger_usina
    resetar_logger_debugger()
    debug_logger = obter_logger_debugger()
    
    # Configurar debugger com a usina que está sendo processada
    configurar_debugger_usina(usina_selecionada, ano_selecionado, mes_selecionado)
    
    # Escrever cabeçalho no log
    debug_print("="*100, debug_logger)
    debug_print(f"DEBUGGER INICIADO - Usina: {usina_selecionada}, Ano: {ano_selecionado}, Mês: {mes_selecionado:02d}", debug_logger)
    debug_print("="*100 + "\n", debug_logger)
    
    # Escrever resumo dos dados brutos do mês
    if df_dados_brutos_para_energia is not None and not df_dados_brutos_para_energia.empty:
        debug_print("\n" + "="*100, debug_logger)
        debug_print("RESUMO DOS DADOS BRUTOS DO MÊS (para cálculo de energia gerada):", debug_logger)
        debug_print("="*100, debug_logger)
        debug_print(f"Total de registros brutos no mês: {len(df_dados_brutos_para_energia)}", debug_logger)
        debug_print(f"Equipamentos únicos: {df_dados_brutos_para_energia['equipment_id'].nunique()}", debug_logger)
        debug_print(f"Dias únicos: {df_dados_brutos_para_energia['data'].nunique() if 'data' in df_dados_brutos_para_energia.columns else 'N/A'}", debug_logger)
        debug_print("="*100 + "\n", debug_logger)
    
    # Calcular métricas
    with st.spinner("Calculando métricas..."):
        # Passar dados brutos para cálculo de energia gerada (sem filtros de janela)
        df_metricas_equipment = calcular_metricas_por_equipamento_dia(
            df_filtrado, irradiancia_ref, df_dados_brutos_para_energia
        )
        df_metricas_total = calcular_metricas_total_dia(
            df_filtrado, irradiancia_ref, df_dados_brutos_para_energia
        )
        df_metricas_skid = calcular_metricas_por_skid_dia(
            df_filtrado, irradiancia_ref, df_relacao_skid, df_dados_brutos_para_energia
        )
        
        # Adicionar número do inversor extraído do nome aos DataFrames de métricas
        if not df_metricas_equipment.empty and 'equipment_id' in df_metricas_equipment.columns:
            df_metricas_equipment = df_metricas_equipment.merge(
                df_relacao_skid[['equipment_id', 'inversor_numero', 'equipment_name']],
                on='equipment_id',
                how='left'
            )
            # Preencher valores faltantes com equipment_id como fallback
            df_metricas_equipment['inversor_numero'] = df_metricas_equipment['inversor_numero'].fillna(
                df_metricas_equipment['equipment_id']
            ).astype(int)
            
            # Adicionar Irradiância de Referência ao DataFrame de métricas
            # irradiancia_ref é {equipment_id: {data: {'irradiancia_ref_saturacao': valor, ...}}}
            # df_metricas_equipment tem 'equipment_id' e 'data'
            # Função auxiliar para extrair valor do dict ou retornar float
            def extract_ref_value(val, metric='irradiancia_ref_saturacao'):
                if isinstance(val, dict):
                    return val.get(metric, 0)
                return val if isinstance(val, (int, float)) else 0

            df_metricas_equipment['irradiancia_referencia'] = df_metricas_equipment.apply(
                lambda row: extract_ref_value(
                    irradiancia_ref.get(row['equipment_id'], {}).get(row['data'], 0), 
                    'irradiancia_ref_saturacao'
                ),
                axis=1
            )
    
    # Agregar para mensal se necessário
    # Sempre calcular mensal para garantir que a variável esteja definida
    df_metricas_equipment_mensal = calcular_metricas_mensais(df_metricas_equipment)
    df_metricas_total_mensal = calcular_metricas_mensais(df_metricas_total)
    df_metricas_skid_mensal = calcular_metricas_mensais(df_metricas_skid)
    
    # Buscar dados da tabela generation
    df_generation = None
    try:
        df_generation = obter_dados_generation(usina_selecionada, ano_selecionado, mes_selecionado)
        if df_generation.empty:
            logger.warning(f"Nenhum dado encontrado na tabela generation para usina {usina_selecionada}, {ano_selecionado}/{mes_selecionado:02d}")
            df_generation = None
    except Exception as e:
        logger.warning(f"Erro ao buscar dados da generation: {e}. Continuando sem dados da generation.")
        df_generation = None
    
    # Buscar dados de irradiância diária da tabela generation
    df_irradiancia = None
    try:
        df_irradiancia = obter_irradiancia_diaria(usina_selecionada, ano_selecionado, mes_selecionado)
        if df_irradiancia.empty:
            logger.warning(f"Nenhum dado de irradiância encontrado na tabela generation para usina {usina_selecionada}, {ano_selecionado}/{mes_selecionado:02d}")
            df_irradiancia = None
    except Exception as e:
        logger.warning(f"Erro ao buscar dados de irradiância: {e}. Continuando sem dados de irradiância.")
        df_irradiancia = None
    
    # ==================== CARDS DE MÉTRICAS RESUMIDAS ====================
    
    st.header("📊 Métricas Resumidas")
    
    if tipo_visualizacao == "Diária":
        metricas_exibir = df_metricas_total
    else:
        metricas_exibir = df_metricas_total_mensal
    
    if not metricas_exibir.empty:
        total_energia_gerada = round(metricas_exibir['energia_gerada_kwh'].sum(), 2)
        total_energia_perdida = round(metricas_exibir['energia_perdida_kwh'].sum(), 2)
        percentual_perda_medio = round((total_energia_perdida / total_energia_gerada * 100) if total_energia_gerada > 0 else 0, 2)
        irradiancia_media = round(metricas_exibir['irradiancia_media_wm2'].mean(), 2)
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric(
                label="⚡ Energia Gerada",
                value=formatar_numero(total_energia_gerada, 2, "kWh")
            )
        
        with col2:
            st.metric(
                label="📉 Energia Perdida",
                value=formatar_numero(total_energia_perdida, 2, "kWh"),
                delta=f"-{percentual_perda_medio:.2f}%"
            )
        
        with col3:
            st.metric(
                label="☀️ Irradiância Média",
                value=formatar_numero(irradiancia_media, 2, "W/m²")
            )
        
        with col4:
            st.metric(
                label="📊 Percentual de Perda",
                value=f"{percentual_perda_medio:.2f}%"
            )
    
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
        
        if tipo_visualizacao == "Diária":
            metricas = df_metricas_total
        else:
            metricas = df_metricas_total_mensal
        
        if not metricas.empty:
            # Gráfico de energia
            # Passar dados da generation e irradiância apenas se for visualização diária
            df_gen_para_grafico = df_generation if tipo_visualizacao == "Diária" else None
            df_irr_para_grafico = df_irradiancia if tipo_visualizacao == "Diária" else None
            grafico_total = criar_grafico_barras_energia(
                metricas,
                titulo=f"Energia Total - {tipo_visualizacao}",
                df_generation=df_gen_para_grafico,
                df_irradiancia=df_irr_para_grafico
            )
            if grafico_total:
                components.html(renderizar_grafico_html(grafico_total), height=550)
            
            st.markdown("---")
            
            # Tabela de dados
            st.subheader("📋 Dados Detalhados")
            # Formatar números com 2 casas decimais
            metricas_formatadas = metricas.copy()
            # Aplicar formatação de 2 casas decimais em todas as colunas numéricas
            for col in metricas_formatadas.select_dtypes(include=['float64', 'float32']).columns:
                metricas_formatadas[col] = metricas_formatadas[col].round(2)
            st.dataframe(metricas_formatadas, use_container_width=True)
        else:
            st.info("Nenhum dado disponível para esta visualização.")
    
    # TAB 2: Análise por Inversor
    with tab2:
        st.header("Análise por Inversor")
        
        if tipo_visualizacao == "Diária":
            metricas = df_metricas_equipment
        else:
            metricas = df_metricas_equipment_mensal
        
        if not metricas.empty:
            # Gráfico de energia
            grafico_energia = criar_grafico_barras_energia(
                metricas,
                titulo=f"Energia por Inversor - {tipo_visualizacao}"
            )
            if grafico_energia:
                components.html(renderizar_grafico_html(grafico_energia), height=550)
            
            st.markdown("---")
            
            # Tabela de dados
            st.subheader("📋 Dados Detalhados")
            # Formatar números com 2 casas decimais
            metricas_formatadas = metricas.sort_values('energia_perdida_kwh', ascending=False).copy()
            
            # Se tiver inversor_numero, ordenar por ele e renomear para exibição
            if 'inversor_numero' in metricas_formatadas.columns:
                metricas_formatadas = metricas_formatadas.sort_values('inversor_numero', ascending=True)
                # Criar coluna de exibição com número do inversor
                metricas_formatadas['Inversor'] = 'Inv ' + metricas_formatadas['inversor_numero'].astype(str)
                # Reordenar colunas para mostrar Inversor primeiro
                colunas_ordenadas = ['Inversor'] + [col for col in metricas_formatadas.columns if col != 'Inversor']
                metricas_formatadas = metricas_formatadas[colunas_ordenadas]
            
            # Aplicar formatação de 2 casas decimais em todas as colunas numéricas
            for col in metricas_formatadas.select_dtypes(include=['float64', 'float32']).columns:
                metricas_formatadas[col] = metricas_formatadas[col].round(2)
            st.dataframe(
                metricas_formatadas,
                use_container_width=True
            )
        else:
            st.info("Nenhum dado disponível para esta visualização.")
    
    # TAB 3: Análise por Skid
    with tab3:
        st.header("Análise por Skid - Mensal")
        
        # SEMPRE usar dados mensais agregados para evitar repetição de skids
        metricas = df_metricas_skid_mensal
        
        if not metricas.empty:
            col1, col2 = st.columns(2)
            
            with col1:
                # Skids que mais geraram
                grafico_gerada = criar_grafico_comparativo_skids(
                    metricas,
                    metrica='energia_gerada_kwh',
                    titulo="Análise por Skid - Energia Gerada"
                )
                if grafico_gerada:
                    components.html(renderizar_grafico_html(grafico_gerada), height=550)
            
            with col2:
                # Skids com mais perdas
                grafico_perdida = criar_grafico_comparativo_skids(
                    metricas,
                    metrica='energia_perdida_kwh',
                    titulo="Análise por Skid - Energia Perdida"
                )
                if grafico_perdida:
                    components.html(renderizar_grafico_html(grafico_perdida), height=550)
            
            st.markdown("---")
            
            # Tabela de dados
            st.subheader("📋 Dados Detalhados")
            # Formatar números com 2 casas decimais
            metricas_formatadas = metricas.copy()
            # Aplicar formatação de 2 casas decimais em todas as colunas numéricas
            for col in metricas_formatadas.select_dtypes(include=['float64', 'float32']).columns:
                metricas_formatadas[col] = metricas_formatadas[col].round(2)
            st.dataframe(metricas_formatadas, use_container_width=True)
        else:
            st.info("Nenhum dado disponível para esta visualização.")
    
    # TAB 4: Rankings e Comparativos
    with tab4:
        st.header("Rankings e Comparativos")
        
        if tipo_visualizacao == "Diária":
            metricas_inv = df_metricas_equipment
        else:
            metricas_inv = df_metricas_equipment_mensal
        
        if not metricas_inv.empty:
            # Ranking de inversores
            st.subheader("🏆 Top 10 Inversores com Maior Perda")
            grafico_ranking = criar_grafico_ranking_inversores(
                metricas_inv,
                top_n=10,
                titulo="Ranking de Perdas por Clipping"
            )
            if grafico_ranking:
                components.html(renderizar_grafico_html(grafico_ranking), height=550)
            
            st.markdown("---")
            
            # Pizza de distribuição
            st.subheader("🥧 Distribuição de Perdas")
            grafico_pizza = criar_grafico_pizza_percentual_perda(
                metricas_inv,
                titulo="Distribuição de Perdas entre Inversores"
            )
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


# ==================== EXECUTAR APLICAÇÃO ====================

if __name__ == "__main__":
    main()
