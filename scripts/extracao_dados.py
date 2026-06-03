#!/usr/bin/env python3
"""
Extração de Dados para Integração Python → C++
==============================================
Camada de orquestração que:
- Coleta parâmetros via CLI
- Chama funções existentes do projeto
- Agrega resultados por dia
- Exporta JSON para consumo externo

NÃO contém regras de negócio, apenas orquestração.
"""

import json
import sys
import os
from datetime import datetime

# Adiciona diretório src do sistema ao path
projeto_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(projeto_dir, 'src'))

from database.consultas import (
    obter_dados_potencia,
    obter_dados_generation,
    obter_irradiancia_diaria,
    obter_nome_usina,
    obter_anos_meses_disponiveis
)
from database.conexao import testar_conexao
from calculos.janela_analise import identificar_janela_analise, adicionar_marcadores_dia
from calculos.irradiancia_referencia import calcular_irradiancia_referencia_diaria
from calculos.clipping import calcular_metricas_total_dia


def solicitar_entrada_usuario():
    """
    Solicita parâmetros via terminal interativo.
    
    Returns:
        tuple: (id_usina, mes, ano) como inteiros
    """
    print("\n" + "=" * 60)
    print("  EXTRAÇÃO DE DADOS - Sistema de Análise de Clipping")
    print("=" * 60 + "\n")
    
    try:
        id_usina = int(input("Digite o ID da usina: ").strip())
        mes = int(input("Digite o mês (MM): ").strip())
        ano = int(input("Digite o ano (AAAA): ").strip())
        
        # Validações básicas
        if mes < 1 or mes > 12:
            raise ValueError("Mês deve estar entre 1 e 12")
        if ano < 2000 or ano > 2100:
            raise ValueError("Ano deve estar entre 2000 e 2100")
        
        return id_usina, mes, ano
        
    except ValueError as e:
        print(f"\n❌ Erro: {e}")
        print("Por favor, digite valores numéricos válidos.")
        sys.exit(1)


def processar_dados(id_usina, mes, ano):
    """
    Processa os dados usando as funções existentes do sistema.
    
    Args:
        id_usina (int): ID da usina
        mes (int): Mês (1-12)
        ano (int): Ano (AAAA)
        
    Returns:
        dict: Dicionário com dados formatados para JSON
    """
    print(f"\n📊 Processando dados da usina {id_usina} para {mes:02d}/{ano}...")
    
    # Carrega dados brutos de potência
    print("   → Carregando dados de potência...")
    dados_brutos = obter_dados_potencia(id_usina, ano, mes)
    
    if dados_brutos.empty:
        raise ValueError(f"Nenhum dado encontrado para usina {id_usina} em {mes:02d}/{ano}")
    
    # Identifica janela de análise (início da saturação até 18:30)
    print("   → Identificando janela de análise...")
    dados_janela = identificar_janela_analise(dados_brutos)
    dados_janela = adicionar_marcadores_dia(dados_janela)
    
    if dados_janela.empty:
        raise ValueError("Nenhum dado válido após aplicação da janela de análise")
    
    # Calcula régua de saturação por inversor
    print("   → Calculando régua de saturação...")
    parametros_regua = calcular_irradiancia_referencia_diaria(dados_janela)
    
    # Calcula métricas totais por dia
    print("   → Calculando métricas diárias...")
    df_metricas = calcular_metricas_total_dia(dados_janela, parametros_regua, dados_brutos)
    
    # Obtém energia do banco (tabela generation)
    print("   → Obtendo dados de geração do banco...")
    try:
        df_generation = obter_dados_generation(id_usina, ano, mes)
    except Exception:
        df_generation = None
        print("   ⚠️ Dados de generation não disponíveis")
    
    # Obtém irradiância diária
    print("   → Obtendo irradiância diária...")
    try:
        df_irradiancia = obter_irradiancia_diaria(id_usina, ano, mes)
    except Exception:
        df_irradiancia = None
        print("   ⚠️ Dados de irradiância não disponíveis")
    
    # Monta estrutura de dados diários
    print("   → Montando estrutura de dados...")
    dados_diarios = []
    
    for _, row in df_metricas.iterrows():
        data = row['data']
        data_str = data.strftime('%Y-%m-%d') if hasattr(data, 'strftime') else str(data)
        
        # Energia calculada pelo sistema
        energia_gerada = float(row.get('energia_gerada_kwh', 0))
        energia_perdida = float(row.get('energia_perdida_kwh', 0))
        
        # Energia do banco de dados
        energia_bd = 0.0
        if df_generation is not None and not df_generation.empty and 'data' in df_generation.columns:
            mask = df_generation['data'] == data
            if mask.any():
                energia_bd = float(df_generation.loc[mask, 'generated_energy'].sum())
        
        # Irradiância do banco
        irradiancia = 0.0
        if df_irradiancia is not None and not df_irradiancia.empty and 'data' in df_irradiancia.columns:
            mask = df_irradiancia['data'] == data
            if mask.any():
                irradiancia = float(df_irradiancia.loc[mask, 'irradiancia_total'].sum())
        
        dados_diarios.append({
            "data": data_str,
            "energia_gerada_kwh": round(energia_gerada, 2),
            "energia_perdida_kwh": round(energia_perdida, 2),
            "energia_gerada_bd_kwh": round(energia_bd, 2),
            "irradiancia_wm2": round(irradiancia, 2)
        })
    
    # Ordena por data
    dados_diarios.sort(key=lambda x: x['data'])
    
    return {
        "usina_id": id_usina,
        "ano": ano,
        "mes": mes,
        "dados_diarios": dados_diarios
    }


def gerar_json(dados, id_usina, ano, mes):
    """
    Gera arquivo JSON com os dados processados.
    
    Returns:
        str: Caminho do arquivo gerado
    """
    nome_arquivo = f"resultado_usina_{id_usina}_{ano}_{mes:02d}.json"
    
    with open(nome_arquivo, 'w', encoding='utf-8') as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)
    
    return nome_arquivo


def main():
    """Função principal - ponto de entrada do CLI."""
    
    # Testa conexão com banco
    print("\n🔌 Verificando conexão com o banco de dados...")
    if not testar_conexao():
        print("❌ Não foi possível conectar ao banco de dados.")
        print("   Verifique as configurações em config.py")
        sys.exit(1)
    print("✅ Conexão estabelecida com sucesso!")
    
    # Solicita entrada do usuário
    id_usina, mes, ano = solicitar_entrada_usuario()
    
    # Verifica se o período existe
    print(f"\n🔍 Verificando disponibilidade de dados...")
    try:
        df_periodos = obter_anos_meses_disponiveis(id_usina)
        if df_periodos.empty:
            print(f"❌ Nenhum período disponível para a usina {id_usina}")
            sys.exit(1)
        
        periodo_existe = (
            (df_periodos['ano'] == ano) & 
            (df_periodos['mes'] == mes)
        ).any()
        
        if not periodo_existe:
            print(f"❌ O período {mes:02d}/{ano} não está disponível para a usina {id_usina}")
            print(f"   Períodos disponíveis:")
            for _, row in df_periodos.iterrows():
                print(f"      - {row['mes']:02d}/{row['ano']}")
            sys.exit(1)
            
    except Exception as e:
        print(f"❌ Erro ao verificar períodos: {e}")
        sys.exit(1)
    
    # Obtém nome da usina
    try:
        nome_usina = obter_nome_usina(id_usina)
        print(f"✅ Usina encontrada: {nome_usina}")
    except Exception:
        nome_usina = f"Usina ID {id_usina}"
    
    # Processa dados
    try:
        dados = processar_dados(id_usina, mes, ano)
    except Exception as e:
        print(f"\n❌ Erro ao processar dados: {e}")
        sys.exit(1)
    
    # Gera arquivo JSON
    try:
        arquivo_json = gerar_json(dados, id_usina, ano, mes)
        print(f"\n✅ Arquivo JSON gerado com sucesso!")
        print(f"   📁 {arquivo_json}")
        print(f"   📊 {len(dados['dados_diarios'])} dias processados")
    except Exception as e:
        print(f"\n❌ Erro ao gerar arquivo JSON: {e}")
        sys.exit(1)
    
    # Resumo final
    print("\n" + "=" * 60)
    print("  RESUMO DA EXTRAÇÃO")
    print("=" * 60)
    print(f"  Usina:        {nome_usina} (ID: {id_usina})")
    print(f"  Período:      {mes:02d}/{ano}")
    print(f"  Dias:         {len(dados['dados_diarios'])}")
    
    if dados['dados_diarios']:
        total_gerada = sum(d['energia_gerada_kwh'] for d in dados['dados_diarios'])
        total_perdida = sum(d['energia_perdida_kwh'] for d in dados['dados_diarios'])
        total_bd = sum(d['energia_gerada_bd_kwh'] for d in dados['dados_diarios'])
        
        print(f"  Energia Gerada (calc): {total_gerada:,.2f} kWh")
        print(f"  Energia Perdida:       {total_perdida:,.2f} kWh")
        print(f"  Energia Gerada (BD):   {total_bd:,.2f} kWh")
    
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
