"""
Gerador de Dados Fictícios para Demonstração do Sistema de Clipping
====================================================================
Gera 3 meses de dados realistas (Jan-Mar 2025) para 1 usina solar com
10 inversores, medições a cada 5 minutos durante o dia (06:00 às 18:30).

Saída:
  - dados_power.csv      → ~135.000 registros de potência e irradiância
  - relacao_skid.csv     → mapeamento inversor → skid

Uso:
  python gerar_dados_ficticios.py
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta, date

# ==================== PARÂMETROS ====================

POWER_STATION_ID = 1
NUM_INVERSORES    = 10
POTENCIA_NOMINAL  = 253.0   # kW (máxima do inversor)
START_DATE        = date(2025, 1, 1)
END_DATE          = date(2025, 3, 31)
INTERVAL_MIN      = 5       # minutos entre medições
DAY_START         = (6, 0)  # 06:00
DAY_END           = (18, 30)  # 18:30

# Régua (irradiância de saturação) por inversor (W/m²)
# Cada inversor tem um limiar ligeiramente diferente
REGUA_BASE = {
    1: 918.0, 2: 922.5, 3: 915.0, 4: 924.0, 5: 919.5,   # Skid 01
    6: 928.0, 7: 932.5, 8: 926.0, 9: 930.0, 10: 927.0,  # Skid 02
}

# Skid por inversor
SKID_DE_INVERSOR = {inv: (1 if inv <= 5 else 2) for inv in range(1, 11)}


# ==================== FUNÇÕES AUXILIARES ====================

def get_timestamps_do_dia(day_date: date) -> list:
    """Retorna lista de timestamps a cada 5 min entre 06:00 e 18:30."""
    start = datetime(day_date.year, day_date.month, day_date.day, *DAY_START)
    end   = datetime(day_date.year, day_date.month, day_date.day, *DAY_END)
    result = []
    cur = start
    while cur <= end:
        result.append(cur)
        cur += timedelta(minutes=INTERVAL_MIN)
    return result


def get_condicao_do_dia(day_date: date):
    """
    Define a condição climática do dia de forma determinística.
    Distribuição: 48% limpo, 30% parcialmente nublado, 22% nublado.
    Retorna (sky_factor, tipo).
    """
    day_num = (day_date - START_DATE).days
    rng = np.random.RandomState(day_num * 31 + 7)
    r = rng.rand()

    if r < 0.48:
        return rng.uniform(0.88, 1.00), 'limpo'
    elif r < 0.78:
        return rng.uniform(0.55, 0.88), 'parcialmente_nublado'
    else:
        return rng.uniform(0.15, 0.55), 'nublado'


def gerar_irradiancia(timestamps: list, sky_factor: float,
                      sky_type: str, inv_rng) -> np.ndarray:
    """
    Gera curva de irradiância usando sino gaussiano centrado ao meio-dia.

    Parâmetros:
      - Pico: sky_factor × 1050 W/m²
      - σ = 3.5 h (o sol ilumina bem das ~8h30 às ~15h30)
      - Ruído gaussiano ±2%
      - Sombras aleatórias em dias nublados
    """
    n = len(timestamps)
    t_h = np.array([ts.hour + ts.minute / 60.0 for ts in timestamps])

    sigma = 3.5
    peak  = sky_factor * 1050.0
    irr   = peak * np.exp(-0.5 * ((t_h - 12.0) / sigma) ** 2)

    # Ruído suave
    irr *= (1 + inv_rng.normal(0, 0.02, n))

    # Sombras de nuvens passageiras
    if sky_type != 'limpo':
        num_nuvens = inv_rng.randint(3, 14)
        for _ in range(num_nuvens):
            centro = inv_rng.randint(0, n)
            largura = inv_rng.randint(2, 14)   # 10–70 min de sombra
            profundidade = inv_rng.uniform(0.15, 0.70)
            i0 = max(0, centro - largura // 2)
            i1 = min(n, centro + largura // 2)
            irr[i0:i1] *= (1 - profundidade)

    return np.maximum(0.0, irr)


def irradiancia_para_potencia(irr: np.ndarray, regua: float,
                              inv_rng) -> np.ndarray:
    """
    Converte irradiância em potência ativa:
      - Abaixo da régua: P = (Pnominal / régua) × irradiância  (região linear)
      - Acima da régua:  P = Pnominal                           (saturação / clipping)

    Ruído de ±0.05 kW para simular variações reais.
    """
    k     = POTENCIA_NOMINAL / regua
    power = np.where(irr >= regua, POTENCIA_NOMINAL, k * irr)
    power += inv_rng.normal(0, 0.05, len(irr))  # ruído físico
    return np.clip(power, 0.0, POTENCIA_NOMINAL + 0.2)


# ==================== GERAÇÃO PRINCIPAL ====================

def gerar_dados():
    print("=" * 60)
    print("  Gerador de Dados Fictícios — Usina Solar Demo")
    print("=" * 60)

    all_records = []
    row_id = 1

    total_dias = (END_DATE - START_DATE).days + 1

    for d in range(total_dias):
        day = START_DATE + timedelta(days=d)

        if d % 15 == 0 or d == total_dias - 1:
            print(f"  [{d+1:3d}/{total_dias}] Processando {day.strftime('%d/%m/%Y')}...")

        sky_factor, sky_type = get_condicao_do_dia(day)
        timestamps = get_timestamps_do_dia(day)

        for inv_id in range(1, NUM_INVERSORES + 1):
            # RNG único por dia+inversor (reprodutível)
            seed = d * 97 + inv_id * 13 + 7
            inv_rng = np.random.RandomState(seed)

            irr   = gerar_irradiancia(timestamps, sky_factor, sky_type, inv_rng)
            power = irradiancia_para_potencia(irr, REGUA_BASE[inv_id], inv_rng)

            for i, ts in enumerate(timestamps):
                all_records.append({
                    'id':               row_id,
                    'equipment_id':     inv_id,
                    'date_time':        ts.strftime('%Y-%m-%d %H:%M:%S'),
                    'active_power':     round(float(power[i]), 3),
                    'reactive_power':   round(float(power[i] * 0.04), 3),
                    'irradiance':       round(float(irr[i]), 2),
                    'power_station_id': POWER_STATION_ID,
                    'power_per_unit':   round(float(power[i] / POTENCIA_NOMINAL), 4),
                    'availability':     1,
                })
                row_id += 1

    import os
    dados_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'dados')
    os.makedirs(dados_dir, exist_ok=True)

    df = pd.DataFrame(all_records)
    df.to_csv(os.path.join(dados_dir, 'dados_power.csv'), index=False)
    print(f"\n✅ dados_power.csv gerado em 'dados/' com {len(df):,} registros.")

    # ---- Relação inversor → skid ----
    skid_rows = []
    for inv_id in range(1, NUM_INVERSORES + 1):
        skid_id = SKID_DE_INVERSOR[inv_id]
        skid_rows.append({
            'equipment_id':   inv_id,
            'equipment_name': f'Inversor {inv_id:02d}',
            'inversor_numero': inv_id,
            'skid_id':        skid_id,
            'skid_name':      f'Skid {skid_id:02d}',
        })

    df_skid = pd.DataFrame(skid_rows)
    df_skid.to_csv(os.path.join(dados_dir, 'relacao_skid.csv'), index=False)
    print(f"✅ relacao_skid.csv gerado em 'dados/' com {len(df_skid)} inversores.")

    # ---- Estatísticas rápidas ----
    df['date_time'] = pd.to_datetime(df['date_time'])
    dias_com_clipping = df[df['active_power'] >= 249.205]['date_time'].dt.date.nunique()
    print(f"\n📊 Estatísticas do dataset:")
    print(f"   Período:          {START_DATE} → {END_DATE}")
    print(f"   Dias:             {total_dias}")
    print(f"   Inversores:       {NUM_INVERSORES}")
    print(f"   Registros:        {len(df):,}")
    print(f"   Dias com saturação detectada: {dias_com_clipping}")
    print(f"   Potência máx:     {df['active_power'].max():.2f} kW")
    print(f"   Irradiância máx:  {df['irradiance'].max():.1f} W/m²")
    print("\nPróximo passo:")
    print("  streamlit run app_demo.py")


if __name__ == '__main__':
    gerar_dados()
