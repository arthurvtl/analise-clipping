/* ==========================================================================
   Lógica JavaScript Core — Sistema de Análise de Clipping (Stack 2)
   ========================================================================== */

// --- Parâmetros Técnicos dos Inversores (Conforme config.py) ---
const POTENCIA_NOMINAL = 253.0;     // kW
const POTENCIA_MINIMA = 249.205;    // kW (98.5% da nominal)
const MIN_VARIATION = -0.15;        // variação mínima aceitável (kW)
const MAX_VARIATION = 0.15;         // variação máxima aceitável (kW)

// --- Estado Global da Aplicação ---
let appState = {
    dadosPower: [],         // Registros de medição brutos
    relacaoSkid: {},        // Dicionário equipment_id -> skid info
    inversores: [],         // Lista de IDs de inversores disponíveis
    skids: [],              // Lista de skids
    datas: [],              // Datas únicas disponíveis
    dadosCarregados: false,
    
    // Filtros atuais
    dataInicio: '2025-01-01',
    dataFim: '2025-01-31',
    filtrarInversor: false,
    inversorFiltro: 1,
    filtrarSkid: false,
    skidFiltro: 1,
    
    // Parâmetros da Régua Calculados
    reguasInversores: {},   // dict equipment_id -> regua
    reguasSkids: {},        // dict skid_id -> regua
    
    // Parâmetros do Lab de Cálculo
    simDt: 5,               // Δt simulado em minutos
    metodoIntegracao: 'trapezio',
    mostrarFatias: true,
    labDia: '',             // Dia selecionado no Lab
    labInv: 1,              // Inversor selecionado no Lab
    
    // Instâncias ECharts para limpeza no resize
    chartInstances: {}
};

// --- Configuração das Cores para os Gráficos ---
const CORES = {
    energiaGerada: '#16A34A',      // Verde Corporativo
    energiaPerdida: '#DC2626',     // Vermelho Crimson
    irradiancia: '#D97706',        // Amber
    regua: '#475569',              // Slate
    chartBg: 'transparent',
    text: '#64748B',               // Texto secundário corporativo
    gridLine: '#E8ECF2'            // Grid claro
};

// ==================== 1. MÉTODOS DE INTEGRAÇÃO NUMÉRICA ====================

/**
 * Soma de Riemann (Esquerda ou Direita)
 */
function calcularRiemann(y, dx, method = 'left') {
    if (y.length <= 1) return 0;
    let soma = 0;
    if (method === 'left') {
        for (let i = 0; i < y.length - 1; i++) {
            soma += y[i];
        }
    } else {
        for (let i = 1; i < y.length; i++) {
            soma += y[i];
        }
    }
    return soma * dx;
}

/**
 * Regra dos Trapézios (Interpolação Linear)
 */
function calcularTrapezio(y, dx) {
    if (y.length <= 1) return 0;
    let soma = y[0] + y[y.length - 1];
    for (let i = 1; i < y.length - 1; i++) {
        soma += 2.0 * y[i];
    }
    return (dx / 2.0) * soma;
}

/**
 * Regra de Simpson 1/3 (Interpolação Quadrática)
 */
function calcularSimpson(y, dx) {
    let n = y.length;
    if (n <= 1) return 0;
    if (n === 2) return calcularTrapezio(y, dx);
    
    let intervalos = n - 1;
    if (intervalos % 2 === 0) {
        // Simpson 1/3 tradicional
        let soma = y[0] + y[n - 1];
        for (let i = 1; i < n - 1; i++) {
            soma += (i % 2 === 1 ? 4.0 : 2.0) * y[i];
        }
        return (dx / 3.0) * soma;
    } else {
        // Intervalo ímpar: aplica Simpson nos primeiros N-1 intervalos, e Trapézio no último
        let somaSimps = y[0] + y[n - 2];
        for (let i = 1; i < n - 2; i++) {
            somaSimps += (i % 2 === 1 ? 4.0 : 2.0) * y[i];
        }
        let intSimps = (dx / 3.0) * somaSimps;
        let intTrap = (dx / 2.0) * (y[n - 2] + y[n - 1]);
        return intSimps + intTrap;
    }
}

// ==================== 2. ALGORITMO DA RÉGUA DE SATURAÇÃO ====================

/**
 * Remove pontos com ruídos anômalos nas medições diárias (conforme regua_saturacao.py)
 */
function filtrarRuidoDiario(registros) {
    if (registros.length === 0) return [];
    
    // 1. Filtra medições negativas
    let filtrados = registros.filter(r => r.active_power >= 0 && r.irradiance >= 0);
    if (filtrados.length <= 1) return filtrados;
    
    // 2. Ordena por tempo
    filtrados.sort((a, b) => a.date_time.getTime() - b.date_time.getTime());
    
    // 3. Remove variações bruscas de potência (spikes)
    let finalData = [filtrados[0]];
    for (let i = 1; i < filtrados.length; i++) {
        let delta = filtrados[i].active_power - filtrados[i-1].active_power;
        if (delta >= MIN_VARIATION && delta <= MAX_VARIATION) {
            finalData.push(filtrados[i]);
        }
    }
    return finalData;
}

/**
 * Identifica o primeiro momento de saturação real (3 pontos consecutivos estáveis)
 */
function identificarSaturacaoReal(registros) {
    if (registros.length < 3) return null;
    
    // Ordena por data_time
    registros.sort((a, b) => a.date_time.getTime() - b.date_time.getTime());
    
    for (let i = 0; i < registros.length - 2; i++) {
        let p0 = registros[i].active_power;
        let p1 = registros[i+1].active_power;
        let p2 = registros[i+2].active_power;
        
        if (p0 >= POTENCIA_MINIMA && p1 >= POTENCIA_MINIMA && p2 >= POTENCIA_MINIMA) {
            // Saturação confirmada! Retorna irradiância do primeiro ponto da sequência
            return registros[i].irradiance;
        }
    }
    return null;
}

/**
 * Calcula a régua (irradiância de saturação típica) usando IQR e Mediana
 */
function calcularReguaInversor(registrosInv) {
    if (registrosInv.length === 0) return 0;
    
    // Agrupar registros por dia
    let registrosPorDia = {};
    registrosInv.forEach(r => {
        let diaStr = r.data_str;
        if (!registrosPorDia[diaStr]) registrosPorDia[diaStr] = [];
        registrosPorDia[diaStr].push(r);
    });
    
    let irradianciasSaturacao = [];
    
    Object.keys(registrosPorDia).forEach(dia => {
        let diaData = registrosPorDia[dia];
        let filtrados = filtrarRuidoDiario(diaData);
        let irrSat = identificarSaturacaoReal(filtrados);
        if (irrSat !== null) {
            irradianciasSaturacao.push(irrSat);
        }
    });
    
    // Filtrar valores baixos (dias nublados não servem para régua de pico)
    let valoresValidos = irradianciasSaturacao.filter(v => v >= 600.0);
    if (valoresValidos.length === 0) return 0;
    
    // Remover outliers usando IQR (Interquartile Range)
    valoresValidos.sort((a, b) => a - b);
    let n = valoresValidos.length;
    
    if (n >= 4) {
        let q1 = valoresValidos[Math.floor(n * 0.25)];
        let q3 = valoresValidos[Math.floor(n * 0.75)];
        let iqr = q3 - q1;
        let limInf = q1 - 1.5 * iqr;
        let limSup = q3 + 1.5 * iqr;
        valoresValidos = valoresValidos.filter(v => v >= limInf && v <= limSup);
    }
    
    if (valoresValidos.length === 0) return 0;
    
    // Régua = Mediana dos valores válidos
    valoresValidos.sort((a, b) => a - b);
    let mid = Math.floor(valoresValidos.length / 2);
    if (valoresValidos.length % 2 === 1) {
        return valoresValidos[mid];
    } else {
        return (valoresValidos[mid - 1] + valoresValidos[mid]) / 2.0;
    }
}

/**
 * Consolida todas as réguas calculando a régua de skids
 */
function calcularReguasGlobais() {
    let reguasInversores = {};
    
    // 1. Calcular para cada inversor individualmente
    appState.inversores.forEach(invId => {
        let registrosInv = appState.dadosPower.filter(r => r.equipment_id === invId);
        let regua = calcularReguaInversor(registrosInv);
        reguasInversores[invId] = regua;
    });
    
    appState.reguasInversores = reguasInversores;
    
    // 2. Calcular para cada Skid (mediana dos inversores do skid)
    let reguasSkids = {};
    let skidsDict = {};
    
    Object.keys(appState.relacaoSkid).forEach(invId => {
        let info = appState.relacaoSkid[invId];
        if (!skidsDict[info.skid_id]) skidsDict[info.skid_id] = [];
        let reguaInv = reguasInversores[invId] || 0;
        if (reguaInv > 0) {
            skidsDict[info.skid_id].push(reguaInv);
        }
    });
    
    Object.keys(skidsDict).forEach(skidId => {
        let listaReguas = skidsDict[skidId];
        if (listaReguas.length > 0) {
            listaReguas.sort((a, b) => a - b);
            let mid = Math.floor(listaReguas.length / 2);
            let mediana = listaReguas.length % 2 === 1 ? listaReguas[mid] : (listaReguas[mid - 1] + listaReguas[mid]) / 2.0;
            reguasSkids[skidId] = mediana;
        } else {
            reguasSkids[skidId] = 0;
        }
    });
    
    appState.reguasSkids = reguasSkids;
}

// ==================== 3. CÁLCULO DE MÉTRICAS GLOBAIS E DIÁRIAS ====================

/**
 * Processa a janela de análise (saturação até as 18:30)
 */
function obterDadosJanela(dadosBrutos) {
    // Agrupa por dia e inversor
    let agrupado = {};
    dadosBrutos.forEach(r => {
        let key = `${r.data_str}_${r.equipment_id}`;
        if (!agrupado[key]) agrupado[key] = [];
        agrupado[key].push(r);
    });
    
    let dadosJanela = [];
    
    Object.keys(agrupado).forEach(key => {
        let registros = agrupado[key];
        registros.sort((a, b) => a.date_time.getTime() - b.date_time.getTime());
        
        // Encontra o primeiro momento de potência >= POTENCIA_MINIMA
        let idxInicio = -1;
        for (let i = 0; i < registros.length; i++) {
            if (registros[i].active_power >= POTENCIA_MINIMA) {
                idxInicio = i;
                break;
            }
        }
        
        if (idxInicio !== -1) {
            // Filtra da primeira saturação até as 18:30
            for (let i = idxInicio; i < registros.length; i++) {
                let r = registros[i];
                let hora = r.date_time.getHours();
                let min = r.date_time.getMinutes();
                if (hora < 18 || (hora === 18 && min <= 30)) {
                    dadosJanela.push(r);
                }
            }
        }
    });
    
    return dadosJanela;
}

/**
 * Calcula a energia perdida por clipping para um conjunto de registros
 */
function processarClippingRegistros(registros) {
    let totalGerada = 0;
    let totalPerdida = 0;
    
    const dx = 5 / 60; // 5 min em horas
    
    // Agrupar registros por inversor e dia
    let agrupado = {};
    registros.forEach(r => {
        let key = `${r.data_str}_${r.equipment_id}`;
        if (!agrupado[key]) agrupado[key] = [];
        agrupado[key].push(r);
    });
    
    Object.keys(agrupado).forEach(key => {
        let pts = agrupado[key];
        pts.sort((a, b) => a.date_time.getTime() - b.date_time.getTime());
        
        let equipId = pts[0].equipment_id;
        
        // Obtém o skid do inversor
        let infoSkid = appState.relacaoSkid[equipId];
        let reguaSkid = infoSkid ? (appState.reguasSkids[infoSkid.skid_id] || 0) : 0;
        
        if (reguaSkid > 0) {
            let k = POTENCIA_NOMINAL / reguaSkid;
            
            let pReal = pts.map(p => Math.max(0, p.active_power));
            let pTeo = pts.map(p => Math.min(k * p.irradiance, POTENCIA_NOMINAL + 20));
            let pPerdida = pts.map((p, i) => {
                let valida = p.active_power >= POTENCIA_MINIMA && p.irradiance >= reguaSkid;
                return valida ? Math.max(0, pTeo[i] - p.active_power) : 0;
            });
            
            // Usa Trapézio para o cálculo da energia diária padrão
            totalGerada += calcularTrapezio(pReal, dx);
            totalPerdida += calcularTrapezio(pPerdida, dx);
        } else {
            let pReal = pts.map(p => Math.max(0, p.active_power));
            totalGerada += calcularTrapezio(pReal, dx);
        }
    });
    
    return {
        gerada: totalGerada,
        perdida: totalPerdida
    };
}

// ==================== 4. INTERFACE E GERENCIAMENTO DE ABAS ====================

function switchTab(tabId) {
    if (!appState.dadosCarregados) return;
    
    // Atualiza classes ativas nos botões
    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.classList.remove('active');
        if (btn.getAttribute('onclick').includes(tabId)) {
            btn.classList.add('active');
        }
    });
    
    // Atualiza painéis ativos
    document.querySelectorAll('.tab-content').forEach(panel => {
        panel.classList.remove('active');
    });
    document.getElementById(tabId).classList.add('active');
    
    // Exibe ou oculta controles do Lab de Cálculo na Sidebar
    const calcControls = document.getElementById('sidebar-calc-controls');
    if (tabId === 'tab-calculo') {
        calcControls.style.display = 'block';
    } else {
        calcControls.style.display = 'none';
    }
    
    // Trata renders de gráficos específicos
    setTimeout(() => {
        renderTabCharts(tabId);
    }, 50);
}

// ==================== 5. CARREGAMENTO DOS CSVs (PAPAPARSE) ====================

function exibirLoader(msg) {
    document.getElementById('loader-message').innerText = msg;
    document.getElementById('loader').style.display = 'flex';
}

function ocultarLoader() {
    document.getElementById('loader').style.display = 'none';
}

// Botão para reaplicar filtros de data/inversor/skid após auto-load
document.getElementById('btn-load-data').addEventListener('click', () => {
    if (!appState.dadosCarregados) return;

    appState.dataInicio = document.getElementById('filter-date-start').value;
    appState.dataFim = document.getElementById('filter-date-end').value;

    if (appState.filtrarInversor) {
        appState.inversorFiltro = parseInt(document.getElementById('filter-inv-id').value);
    }
    if (appState.filtrarSkid) {
        appState.skidFiltro = parseInt(document.getElementById('filter-skid-id').value);
    }

    let activeTabBtn = document.querySelector('.tab-btn.active');
    let activeTabId = activeTabBtn ? activeTabBtn.getAttribute('onclick').match(/'([^']+)'/)[1] : 'tab-total';
    switchTab(activeTabId);
});

// Listener dos Checkboxes de Filtros
document.getElementById('checkbox-filter-inv').addEventListener('change', (e) => {
    document.getElementById('filter-inv-id').style.display = e.target.checked ? 'block' : 'none';
    appState.filtrarInversor = e.target.checked;
});

document.getElementById('checkbox-filter-skid').addEventListener('change', (e) => {
    document.getElementById('filter-skid-id').style.display = e.target.checked ? 'block' : 'none';
    appState.filtrarSkid = e.target.checked;
});

// Preencher seletores dinâmicos na aba de Cálculo
function preencherSeletoresLab() {
    let dateSelect = document.getElementById('lab-date-select');
    dateSelect.innerHTML = "";
    appState.datas.forEach(d => {
        let opt = document.createElement('option');
        opt.value = d;
        opt.innerText = d.split('-').reverse().join('/');
        dateSelect.appendChild(opt);
    });
    appState.labDia = appState.datas[0];
    
    let invSelect = document.getElementById('lab-inv-select');
    invSelect.innerHTML = "";
    appState.inversores.forEach(inv => {
        let opt = document.createElement('option');
        opt.value = inv;
        opt.innerText = `Inversor ${String(inv).padStart(2, '0')}`;
        invSelect.appendChild(opt);
    });
    appState.labInv = appState.inversores[0];
    
    // Adiciona listeners para atualizar Lab dinamicamente
    dateSelect.addEventListener('change', (e) => {
        appState.labDia = e.target.value;
        atualizarLabCalculo();
    });
    
    invSelect.addEventListener('change', (e) => {
        appState.labInv = parseInt(e.target.value);
        atualizarLabCalculo();
    });
    
    // Listeners para os controles do Lab na Sidebar
    document.getElementById('sim-dt').addEventListener('input', (e) => {
        appState.simDt = parseInt(e.target.value);
        document.getElementById('label-sim-dt').innerText = `${appState.simDt} min`;
        atualizarLabCalculo();
    });
    
    document.getElementById('sim-method').addEventListener('change', (e) => {
        appState.metodoIntegracao = e.target.value;
        atualizarLabCalculo();
    });
    
    document.getElementById('show-fatias').addEventListener('change', (e) => {
        appState.mostrarFatias = e.target.checked;
        atualizarLabCalculo();
    });
}

// Fetch automático local (se rodando via server)
window.addEventListener('DOMContentLoaded', () => {
    exibirLoader("Tentando auto-carregamento de dados locais...");
    
    // Tenta fetch relativo do CSV
    Promise.all([
        fetch('../dados/dados_power.csv').then(r => { if (!r.ok) throw new Error(); return r.text(); }),
        fetch('../dados/relacao_skid.csv').then(r => { if (!r.ok) throw new Error(); return r.text(); })
    ]).then(([textPower, textSkid]) => {
        // Relação Skid
        let resultSkid = Papa.parse(textSkid, { header: true, dynamicTyping: true, skipEmptyLines: true });
        let relacao = {};
        let skids = [];
        resultSkid.data.forEach(row => {
            relacao[row.equipment_id] = {
                equipment_name: row.equipment_name,
                inversor_numero: row.inversor_numero,
                skid_id: row.skid_id,
                skid_name: row.skid_name
            };
            if (!skids.find(s => s.id === row.skid_id)) {
                skids.push({ id: row.skid_id, name: row.skid_name });
            }
        });
        appState.relacaoSkid = relacao;
        appState.skids = skids;
        
        // Dados Power
        let resultPower = Papa.parse(textPower, { header: true, dynamicTyping: true, skipEmptyLines: true });
        let registros = [];
        let inversores = new Set();
        let datas = new Set();
        
        resultPower.data.forEach(row => {
            let dt = new Date(row.date_time);
            let dataStr = row.date_time.split(' ')[0];
            registros.push({
                id: row.id,
                equipment_id: row.equipment_id,
                date_time: dt,
                data_str: dataStr,
                active_power: row.active_power,
                irradiance: row.irradiance
            });
            inversores.add(row.equipment_id);
            datas.add(dataStr);
        });
        
        appState.dadosPower = registros;
        appState.inversores = Array.from(inversores).sort((a,b)=>a-b);
        appState.datas = Array.from(datas).sort();
        
        appState.dataInicio = appState.datas[0];
        appState.dataFim = appState.datas[Math.min(appState.datas.length-1, 30)];
        
        document.getElementById('filter-date-start').value = appState.dataInicio;
        document.getElementById('filter-date-end').value = appState.dataFim;
        
        calcularReguasGlobais();
        appState.dadosCarregados = true;
        
        document.getElementById('data-status-badge').className = "data-badge";
        document.getElementById('data-status-badge').innerHTML = '<i class="fa-solid fa-circle-check"></i> Auto-Load OK';
        document.getElementById('welcome-panel').style.display = 'none';
        document.getElementById('dashboard-content').style.display = 'flex';
        
        preencherSeletoresLab();
        ocultarLoader();
        switchTab('tab-total');
    }).catch(() => {
        // Se falhar (ex: CORS no file://), limpa loader e espera manual
        ocultarLoader();
    });
});

// (handler consolidado acima)

// ==================== 6. PROCESSAMENTO E FILTRAGEM DOS DADOS SELECIONADOS ====================

function obterDadosFiltrados() {
    let df = appState.dadosPower.filter(r => r.data_str >= appState.dataInicio && r.data_str <= appState.dataFim);
    
    if (appState.filtrarInversor) {
        df = df.filter(r => r.equipment_id === appState.inversorFiltro);
    }
    if (appState.filtrarSkid) {
        let invsNoSkid = Object.keys(appState.relacaoSkid).filter(id => appState.relacaoSkid[id].skid_id === appState.skidFiltro).map(Number);
        df = df.filter(r => invsNoSkid.includes(r.equipment_id));
    }
    
    return df;
}

// ==================== 7. RENDERIZADORES DE GRÁFICOS (ECHARTS) ====================

function getChartInstance(domId) {
    let dom = document.getElementById(domId);
    if (!dom) return null;
    
    // Limpa instância antiga se existir
    if (appState.chartInstances[domId]) {
        appState.chartInstances[domId].dispose();
    }
    
    let chart = echarts.init(dom, null, { renderer: 'canvas' });
    appState.chartInstances[domId] = chart;
    return chart;
}

// Garante redimensionamento responsivo de todos os gráficos
window.addEventListener('resize', () => {
    Object.keys(appState.chartInstances).forEach(key => {
        appState.chartInstances[key]?.resize();
    });
});

function renderTabCharts(tabId) {
    let df = obterDadosFiltrados();
    let dfJanela = obterDadosJanela(df);
    
    // Títulos do período
    let pStr = `${appState.dataInicio.split('-').reverse().slice(0,2).join('/')} a ${appState.dataFim.split('-').reverse().join('/')}`;
    document.getElementById('header-period-title').innerText = `Análise Solar — Período: ${pStr}`;
    document.getElementById('header-period-sub').innerText = `Filtros Ativos: Inversor=${appState.filtrarInversor ? appState.inversorFiltro : 'Todos'} | Skid=${appState.filtrarSkid ? 'Skid 0' + appState.skidFiltro : 'Todos'}`;
    
    if (tabId === 'tab-total') {
        renderTabTotal(df, dfJanela);
    } else if (tabId === 'tab-inversor') {
        renderTabInversor(df, dfJanela);
    } else if (tabId === 'tab-skid') {
        renderTabSkid(df, dfJanela);
    } else if (tabId === 'tab-rankings') {
        renderTabRankings(df, dfJanela);
    } else if (tabId === 'tab-calculo') {
        atualizarLabCalculo();
    }
}

// --- ABA 1: RENDER TOTAL ---
function renderTabTotal(df, dfJanela) {
    let metricas = processarClippingRegistros(dfJanela);
    
    // Calcula irradiância média
    let irrMedia = dfJanela.reduce((acc, r) => acc + r.irradiance, 0) / (dfJanela.length || 1);
    let pctPerda = (metricas.perdida / (metricas.gerada + metricas.perdida) * 100) || 0;
    
    // Atualiza cards de métricas
    let metricsRow = document.getElementById('total-metrics');
    metricsRow.innerHTML = `
        <div class="metric-card gerada">
            <div class="metric-label">⚡ Energia Gerada</div>
            <div class="metric-value">${metricas.gerada.toLocaleString('pt-BR', {maximumFractionDigits:1})} kWh</div>
            <div class="metric-delta positive"><i class="fa-solid fa-arrow-trend-up"></i> Produção Ativa</div>
        </div>
        <div class="metric-card perdida">
            <div class="metric-label">📉 Energia Perdida (Clipping)</div>
            <div class="metric-value">${metricas.perdida.toLocaleString('pt-BR', {maximumFractionDigits:1})} kWh</div>
            <div class="metric-delta negative"><i class="fa-solid fa-arrow-trend-down"></i> -${pctPerda.toFixed(2)}%</div>
        </div>
        <div class="metric-card irrad">
            <div class="metric-label">☀️ Irradiância Média</div>
            <div class="metric-value">${irrMedia.toFixed(1)} W/m²</div>
            <div class="metric-delta positive"><i class="fa-solid fa-cloud-sun"></i> Período Solar</div>
        </div>
        <div class="metric-card regua">
            <div class="metric-label">📊 Taxa de Clipping</div>
            <div class="metric-value">${pctPerda.toFixed(2)}%</div>
            <div class="metric-delta negative"><i class="fa-solid fa-circle-exclamation"></i> Saturação Térmica</div>
        </div>
    `;
    
    // Gráfico de Área Total
    let chart = getChartInstance('chart-total-energy');
    if (!chart) return;
    
    // Agrupa por dia
    let diasList = [...new Set(dfJanela.map(r => r.data_str))].sort();
    let yGerada = [];
    let yPerdida = [];
    let yTeorica = [];
    let yIrr = [];
    
    diasList.forEach(d => {
        let ptsDia = dfJanela.filter(r => r.data_str === d);
        let c = processarClippingRegistros(ptsDia);
        yGerada.push(c.gerada);
        yPerdida.push(c.perdida);
        yTeorica.push(c.gerada + c.perdida);
        
        let irr = ptsDia.reduce((acc, r) => acc + r.irradiance, 0) / (ptsDia.length || 1);
        yIrr.push(irr);
    });
    
    let opt = {
        backgroundColor: CORES.chartBg,
        tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'cross', crossStyle: { color: '#CBD5E1' } },
            backgroundColor: '#FFFFFF',
            borderColor: '#E2E8F0',
            borderWidth: 1,
            textStyle: { color: '#1E293B', fontSize: 12 },
            formatter: (params) => {
                let label = params[0]?.axisValue ?? '';
                let gerada = params.find(p => p.seriesName === 'Energia Gerada');
                let perdida = params.find(p => p.seriesName === 'Energia Perdida');
                let ideal = params.find(p => p.seriesName === 'Energia Ideal');
                let irr = params.find(p => p.seriesName === 'Irradiância');
                let pct = gerada && perdida ? ((perdida.value / (gerada.value + perdida.value)) * 100).toFixed(1) : 0;
                return `<div style="font-weight:600;margin-bottom:6px;color:#64748B;font-size:11px">${label}</div>
                    ${gerada ? `<div style="display:flex;justify-content:space-between;gap:16px"><span>${gerada.marker} Gerada</span><strong>${gerada.value.toLocaleString('pt-BR')} kWh</strong></div>` : ''}
                    ${ideal ? `<div style="display:flex;justify-content:space-between;gap:16px"><span>${ideal.marker} Ideal</span><strong>${ideal.value.toLocaleString('pt-BR')} kWh</strong></div>` : ''}
                    ${perdida ? `<div style="display:flex;justify-content:space-between;gap:16px"><span>${perdida.marker} Perdida (clipping)</span><strong style="color:#DC2626">${perdida.value.toLocaleString('pt-BR')} kWh</strong></div>` : ''}
                    ${perdida ? `<div style="margin-top:5px;padding-top:5px;border-top:1px solid #E2E8F0;color:#DC2626;font-weight:700;font-size:11px">Taxa de clipping: ${pct}%</div>` : ''}
                    ${irr ? `<div style="color:#64748B;font-size:11px;margin-top:3px">${irr.marker} Irradiância: ${irr.value} W/m²</div>` : ''}`;
            }
        },
        legend: {
            data: ['Energia Gerada', 'Energia Perdida', 'Energia Ideal', 'Irradiância'],
            textStyle: { color: CORES.text, fontSize: 12 },
            icon: 'roundRect',
            itemWidth: 14, itemHeight: 6,
            top: 4
        },
        dataZoom: [
            { type: 'inside', xAxisIndex: 0 },
            { type: 'slider', xAxisIndex: 0, height: 18, bottom: 4,
              borderColor: '#E2E8F0', fillerColor: 'rgba(37,99,235,0.06)',
              handleStyle: { color: '#2563EB' },
              textStyle: { color: CORES.text, fontSize: 10 }
            }
        ],
        grid: { left: '3%', right: '5%', bottom: '14%', top: '10%', containLabel: true },
        xAxis: {
            type: 'category',
            data: diasList.map(d => d.split('-').reverse().slice(0,2).join('/')),
            axisLabel: { color: CORES.text, fontSize: 11 },
            axisLine: { lineStyle: { color: '#E2E8F0' } },
            axisTick: { show: false }
        },
        yAxis: [
            { type: 'value', name: 'Energia (kWh)',
              nameTextStyle: { color: CORES.text, fontSize: 11 },
              axisLabel: { color: CORES.text, fontSize: 11, formatter: v => (v/1000).toFixed(0) + 'k' },
              splitLine: { lineStyle: { color: CORES.gridLine } },
              axisLine: { show: false }, axisTick: { show: false }
            },
            { type: 'value', name: 'W/m²', position: 'right',
              nameTextStyle: { color: '#D97706', fontSize: 11 },
              axisLabel: { color: '#D97706', fontSize: 10 },
              splitLine: { show: false },
              axisLine: { show: false }, axisTick: { show: false }
            }
        ],
        series: [
            {
                name: 'Energia Gerada', type: 'line', smooth: true,
                data: yGerada.map(v => Math.round(v)), color: CORES.energiaGerada,
                lineStyle: { width: 2.5 },
                symbol: 'circle', symbolSize: 4,
                areaStyle: { color: { type: 'linear', x:0,y:0,x2:0,y2:1,
                    colorStops: [{offset:0, color:'rgba(22,163,74,0.18)'},{offset:1,color:'rgba(22,163,74,0.01)'}]
                }},
                z: 4
            },
            {
                name: 'Energia Ideal', type: 'line', smooth: true,
                data: yTeorica.map(v => Math.round(v)), color: '#3B82F6',
                lineStyle: { type: 'dashed', width: 1.5 },
                symbol: 'none', z: 3
            },
            {
                name: 'Energia Perdida', type: 'bar',
                data: yPerdida.map(v => Math.round(v)), color: CORES.energiaPerdida,
                barWidth: '35%', opacity: 0.75,
                itemStyle: { borderRadius: [3, 3, 0, 0] }, z: 2
            },
            {
                name: 'Irradiância', type: 'line', yAxisIndex: 1, smooth: true,
                data: yIrr.map(v => Math.round(v)), color: CORES.irradiancia,
                lineStyle: { width: 1.5, opacity: 0.7 },
                symbol: 'none',
                areaStyle: { color: { type: 'linear', x:0,y:0,x2:0,y2:1,
                    colorStops: [{offset:0, color:'rgba(217,119,6,0.10)'},{offset:1,color:'rgba(217,119,6,0)'}]
                }},
                z: 1
            }
        ]
    };
    chart.setOption(opt);
    
    // Atualiza tabela diária
    let tbody = document.querySelector('#table-total-data tbody');
    tbody.innerHTML = "";
    diasList.forEach((d, idx) => {
        let row = document.createElement('tr');
        let ger = yGerada[idx];
        let perd = yPerdida[idx];
        let pct = (perd / (ger + perd) * 100) || 0;
        
        row.innerHTML = `
            <td><strong>${d.split('-').reverse().join('/')}</strong></td>
            <td>${yIrr[idx].toFixed(1)}</td>
            <td>${(dfJanela.filter(r => r.data_str === d).reduce((acc, r) => acc + r.active_power, 0) / (dfJanela.filter(r => r.data_str === d).length || 1)).toFixed(1)}</td>
            <td style="color:var(--accent-emerald); font-weight:600;">${ger.toLocaleString('pt-BR', {maximumFractionDigits:1})}</td>
            <td style="color:var(--accent-red); font-weight:600;">${perd.toLocaleString('pt-BR', {maximumFractionDigits:1})}</td>
            <td>${pct.toFixed(2)}%</td>
        `;
        tbody.appendChild(row);
    });
}

// --- ABA 2: RENDER POR INVERSOR ---
function renderTabInversor(df, dfJanela) {
    let chart = getChartInstance('chart-inverter-energy');
    if (!chart) return;
    
    let yGerada = [];
    let yPerdida = [];
    let invNames = [];
    
    let tbody = document.querySelector('#table-inverter-data tbody');
    tbody.innerHTML = "";
    
    appState.inversores.forEach(invId => {
        let ptsInv = dfJanela.filter(r => r.equipment_id === invId);
        let c = processarClippingRegistros(ptsInv);
        
        yGerada.push(c.gerada);
        yPerdida.push(c.perdida);
        invNames.push(`Inversor ${String(invId).padStart(2, '0')}`);
        
        // Adiciona linha na tabela
        let row = document.createElement('tr');
        let activePowerMed = ptsInv.reduce((acc, r) => acc + r.active_power, 0) / (ptsInv.length || 1);
        let irrMed = ptsInv.reduce((acc, r) => acc + r.irradiance, 0) / (ptsInv.length || 1);
        let regua = appState.reguasInversores[invId] || 0;
        let pct = (c.perdida / (c.gerada + c.perdida) * 100) || 0;
        
        row.innerHTML = `
            <td><strong>Inversor ${String(invId).padStart(2, '0')}</strong></td>
            <td>${irrMed.toFixed(1)}</td>
            <td>${activePowerMed.toFixed(1)}</td>
            <td style="color:var(--accent-emerald); font-weight:600;">${c.gerada.toLocaleString('pt-BR', {maximumFractionDigits:1})}</td>
            <td style="color:var(--accent-red); font-weight:600;">${c.perdida.toLocaleString('pt-BR', {maximumFractionDigits:1})}</td>
            <td style="color:var(--accent-purple); font-weight:600;">${regua > 0 ? regua.toFixed(1) + " W/m²" : "N/A"}</td>
            <td>${pct.toFixed(2)}%</td>
        `;
        tbody.appendChild(row);
    });
    
    let opt = {
        backgroundColor: CORES.chartBg,
        tooltip: {
            trigger: 'axis', axisPointer: { type: 'shadow' },
            backgroundColor: '#FFFFFF', borderColor: '#E2E8F0', borderWidth: 1,
            textStyle: { color: '#1E293B', fontSize: 12 },
            formatter: (params) => {
                let label = params[0]?.axisValue ?? '';
                let ger = params.find(p => p.seriesName === 'Energia Gerada');
                let perd = params.find(p => p.seriesName === 'Energia Perdida');
                let total = (ger?.value ?? 0) + (perd?.value ?? 0);
                let pct = total > 0 ? ((perd?.value ?? 0) / total * 100).toFixed(1) : '0.0';
                return `<div style="font-weight:600;margin-bottom:6px;font-size:11px;color:#64748B">${label}</div>
                    ${ger ? `<div style="display:flex;justify-content:space-between;gap:16px">${ger.marker} Gerada <strong>${ger.value.toLocaleString('pt-BR')} kWh</strong></div>` : ''}
                    ${perd ? `<div style="display:flex;justify-content:space-between;gap:16px">${perd.marker} Clipping <strong style="color:#DC2626">${perd.value.toLocaleString('pt-BR')} kWh</strong></div>` : ''}
                    <div style="margin-top:5px;padding-top:5px;border-top:1px solid #E2E8F0;font-size:11px;color:#DC2626;font-weight:700">Taxa: ${pct}%</div>`;
            }
        },
        legend: { data: ['Energia Gerada', 'Energia Perdida'], textStyle: { color: CORES.text, fontSize: 12 }, top: 4 },
        grid: { left: '3%', right: '3%', bottom: '8%', top: '12%', containLabel: true },
        xAxis: {
            type: 'category', data: invNames,
            axisLabel: { color: CORES.text, fontSize: 11 },
            axisLine: { lineStyle: { color: '#E2E8F0' } },
            axisTick: { show: false }
        },
        yAxis: {
            type: 'value', name: 'Energia (kWh)',
            nameTextStyle: { color: CORES.text, fontSize: 11 },
            axisLabel: { color: CORES.text, fontSize: 11, formatter: v => (v/1000).toFixed(0) + 'k' },
            splitLine: { lineStyle: { color: CORES.gridLine } },
            axisLine: { show: false }, axisTick: { show: false }
        },
        series: [
            {
                name: 'Energia Gerada', type: 'bar', stack: 'total',
                data: yGerada.map(v => Math.round(v)),
                color: CORES.energiaGerada, barWidth: '44%',
                itemStyle: { borderRadius: [0, 0, 0, 0] }
            },
            {
                name: 'Energia Perdida', type: 'bar', stack: 'total',
                data: yPerdida.map(v => Math.round(v)),
                color: CORES.energiaPerdida,
                itemStyle: { borderRadius: [4, 4, 0, 0] }
            }
        ]
    };
    chart.setOption(opt);
}

// --- ABA 3: RENDER POR SKID ---
function renderTabSkid(df, dfJanela) {
    let chartGen = getChartInstance('chart-skid-generated');
    let chartLost = getChartInstance('chart-skid-lost');
    if (!chartGen || !chartLost) return;
    
    let skidNames = [];
    let valGerada = [];
    let valPerdida = [];
    
    let tbody = document.querySelector('#table-skid-data tbody');
    tbody.innerHTML = "";
    
    appState.skids.forEach(skid => {
        let invsNoSkid = Object.keys(appState.relacaoSkid).filter(id => appState.relacaoSkid[id].skid_id === skid.id).map(Number);
        let ptsSkid = dfJanela.filter(r => invsNoSkid.includes(r.equipment_id));
        
        let c = processarClippingRegistros(ptsSkid);
        
        skidNames.push(skid.name);
        valGerada.push(c.gerada);
        valPerdida.push(c.perdida);
        
        let irrMed = ptsSkid.reduce((acc, r) => acc + r.irradiance, 0) / (ptsSkid.length || 1);
        let reguaSkid = appState.reguasSkids[skid.id] || 0;
        let pct = (c.perdida / (c.gerada + c.perdida) * 100) || 0;
        
        let row = document.createElement('tr');
        row.innerHTML = `
            <td><strong>${skid.name}</strong></td>
            <td style="color:var(--accent-emerald); font-weight:600;">${c.gerada.toLocaleString('pt-BR', {maximumFractionDigits:1})}</td>
            <td style="color:var(--accent-red); font-weight:600;">${c.perdida.toLocaleString('pt-BR', {maximumFractionDigits:1})}</td>
            <td>${irrMed.toFixed(1)}</td>
            <td style="color:var(--accent-purple); font-weight:600;">${reguaSkid.toFixed(1)} W/m²</td>
            <td>${pct.toFixed(2)}%</td>
        `;
        tbody.appendChild(row);
    });
    
    let totalGeradaSkid = valGerada.reduce((a, b) => a + b, 0);
    let totalPerdidaSkid = valPerdida.reduce((a, b) => a + b, 0);

    const pieTooltip = {
        trigger: 'item',
        backgroundColor: '#FFFFFF', borderColor: '#E2E8F0', borderWidth: 1,
        textStyle: { color: '#1E293B', fontSize: 12 },
        formatter: p => `<div style="font-weight:600;margin-bottom:4px">${p.name}</div>
            <div>${p.marker} ${p.value.toLocaleString('pt-BR')} kWh</div>
            <div style="font-size:11px;color:#64748B;margin-top:2px">${p.percent}% do total</div>`
    };

    // Gráfico Gerada
    chartGen.setOption({
        backgroundColor: CORES.chartBg,
        tooltip: pieTooltip,
        graphic: [{
            type: 'text', left: 'center', top: 'middle',
            style: {
                text: `${(totalGeradaSkid/1000).toFixed(0)}k\nkWh`,
                textAlign: 'center', fill: '#1E293B',
                fontSize: 16, fontWeight: 700, lineHeight: 22
            }
        }],
        series: [{
            name: 'Energia Gerada', type: 'pie',
            radius: ['44%', '68%'],
            center: ['50%', '50%'],
            data: valGerada.map((v, i) => ({ value: Math.round(v), name: skidNames[i] })),
            color: ['#16A34A', '#22C55E'],
            label: { color: CORES.text, fontSize: 12, formatter: '{b}\n{c} kWh' },
            labelLine: { length: 10, length2: 12 },
            itemStyle: { borderRadius: 4, borderWidth: 2, borderColor: '#FFFFFF' },
            emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.1)' } }
        }]
    });

    // Gráfico Perdida
    chartLost.setOption({
        backgroundColor: CORES.chartBg,
        tooltip: pieTooltip,
        graphic: [{
            type: 'text', left: 'center', top: 'middle',
            style: {
                text: `${(totalPerdidaSkid/1000).toFixed(1)}k\nkWh`,
                textAlign: 'center', fill: '#DC2626',
                fontSize: 16, fontWeight: 700, lineHeight: 22
            }
        }],
        series: [{
            name: 'Energia Perdida', type: 'pie',
            radius: ['44%', '68%'],
            center: ['50%', '50%'],
            data: valPerdida.map((v, i) => ({ value: Math.round(v), name: skidNames[i] })),
            color: ['#DC2626', '#F87171'],
            label: { color: CORES.text, fontSize: 12, formatter: '{b}\n{c} kWh' },
            labelLine: { length: 10, length2: 12 },
            itemStyle: { borderRadius: 4, borderWidth: 2, borderColor: '#FFFFFF' },
            emphasis: { itemStyle: { shadowBlur: 10, shadowColor: 'rgba(0,0,0,0.1)' } }
        }]
    });
}

// --- ABA 4: RENDER RANKINGS ---
function renderTabRankings(df, dfJanela) {
    let chartBar = getChartInstance('chart-ranking-bar');
    let chartPie = getChartInstance('chart-ranking-pie');
    if (!chartBar || !chartPie) return;
    
    // Consolida perdas por inversor
    let rankings = [];
    appState.inversores.forEach(invId => {
        let pts = dfJanela.filter(r => r.equipment_id === invId);
        let c = processarClippingRegistros(pts);
        rankings.push({
            id: invId,
            name: `Inv ${String(invId).padStart(2, '0')}`,
            perdida: c.perdida
        });
    });
    
    // Ordena do maior para o menor
    rankings.sort((a, b) => b.perdida - a.perdida);
    
    let xNames = rankings.map(r => r.name).reverse();
    let yVals = rankings.map(r => Math.round(r.perdida)).reverse();
    
    // Gradiente de intensidade: mais vermelho = maior perda
    const nRank = yVals.length;
    const barDataRank = yVals.map((v, i) => ({
        value: v,
        itemStyle: {
            color: { type: 'linear', x:0,y:0,x2:1,y2:0,
                colorStops: [
                    { offset: 0, color: `rgba(220,38,38,${1 - (i/nRank)*0.5})` },
                    { offset: 1, color: `rgba(248,113,113,${0.8 - (i/nRank)*0.4})` }
                ]
            },
            borderRadius: [0, 4, 4, 0]
        }
    }));

    chartBar.setOption({
        backgroundColor: CORES.chartBg,
        tooltip: {
            trigger: 'axis', axisPointer: { type: 'shadow' },
            backgroundColor: '#FFFFFF', borderColor: '#E2E8F0', borderWidth: 1,
            textStyle: { color: '#1E293B', fontSize: 12 },
            formatter: p => `<div style="font-weight:600;margin-bottom:4px">${p[0]?.axisValue}</div>
                ${p[0]?.marker} <strong style="color:#DC2626">${p[0]?.value?.toLocaleString('pt-BR')} kWh</strong> perdidos`
        },
        grid: { left: '3%', right: '8%', bottom: '4%', top: '4%', containLabel: true },
        xAxis: {
            type: 'value',
            axisLabel: { color: CORES.text, fontSize: 11, formatter: v => (v/1000).toFixed(1) + 'k' },
            splitLine: { lineStyle: { color: CORES.gridLine } },
            axisLine: { show: false }, axisTick: { show: false }
        },
        yAxis: {
            type: 'category', data: xNames,
            axisLabel: { color: CORES.text, fontSize: 11 },
            axisLine: { lineStyle: { color: '#E2E8F0' } }, axisTick: { show: false }
        },
        series: [{
            name: 'Energia Perdida (kWh)', type: 'bar',
            data: barDataRank, barWidth: '55%',
            label: { show: true, position: 'right', color: '#64748B', fontSize: 11,
                formatter: p => p.value.toLocaleString('pt-BR') }
        }]
    });

    chartPie.setOption({
        backgroundColor: CORES.chartBg,
        tooltip: {
            trigger: 'item',
            backgroundColor: '#FFFFFF', borderColor: '#E2E8F0', borderWidth: 1,
            textStyle: { color: '#1E293B', fontSize: 12 },
            formatter: p => `<div style="font-weight:600;margin-bottom:4px">${p.name}</div>
                ${p.marker} ${p.value.toLocaleString('pt-BR')} kWh<br>
                <span style="font-size:11px;color:#64748B">${p.percent}% das perdas totais</span>`
        },
        series: [{
            name: 'Clipping por Inversor', type: 'pie',
            radius: ['38%', '66%'],
            data: rankings.slice(0, 5).map(r => ({ value: Math.round(r.perdida), name: r.name })),
            color: ['#DC2626','#EF4444','#F87171','#FCA5A5','#FECACA'],
            label: { color: CORES.text, fontSize: 11, formatter: '{b}: {d}%' },
            labelLine: { length: 8, length2: 10 },
            itemStyle: { borderRadius: 4, borderWidth: 2, borderColor: '#FFFFFF' },
            emphasis: { itemStyle: { shadowBlur: 12, shadowColor: 'rgba(220,38,38,0.15)' } }
        }]
    });
}

// --- ABA 5: LABORATÓRIO DE CÁLCULO 1 ---
function atualizarLabCalculo() {
    if (!appState.dadosCarregados) return;
    
    // Função para interpolar linearmente um array de dados de dfSim para a timeline completa dfDia
    function interpolarDados(dfDia, dfSim, ySim) {
        let yInterpolado = [];
        dfDia.forEach(rDia => {
            let t = rDia.date_time.getTime();
            let leftIdx = -1;
            for (let i = 0; i < dfSim.length; i++) {
                if (dfSim[i].date_time.getTime() <= t) {
                    leftIdx = i;
                } else {
                    break;
                }
            }
            if (leftIdx === -1) {
                yInterpolado.push(0);
            } else if (leftIdx === dfSim.length - 1 || dfSim[leftIdx].date_time.getTime() === t) {
                yInterpolado.push(ySim[leftIdx]);
            } else {
                let tLeft = dfSim[leftIdx].date_time.getTime();
                let tRight = dfSim[leftIdx + 1].date_time.getTime();
                let yLeft = ySim[leftIdx];
                let yRight = ySim[leftIdx + 1];
                let val = yLeft + (yRight - yLeft) * (t - tLeft) / (tRight - tLeft);
                yInterpolado.push(Math.round(val));
            }
        });
        return yInterpolado;
    }
    
    let dia = appState.labDia;
    let invId = appState.labInv;
    
    // Filtrar dados reais do dia e inversor
    let dfDia = appState.dadosPower.filter(r => r.data_str === dia && r.equipment_id === invId);
    if (dfDia.length === 0) return;
    
    dfDia.sort((a, b) => a.date_time.getTime() - b.date_time.getTime());
    
    // Obtém o skid do inversor
    let infoSkid = appState.relacaoSkid[invId];
    let reguaSkid = infoSkid ? (appState.reguasSkids[infoSkid.skid_id] || 0) : 0;
    
    document.getElementById('lab-regua-val').innerText = `${reguaSkid.toFixed(1)} W/m²`;
    
    let k = POTENCIA_NOMINAL / reguaSkid;
    let dxReal = 5 / 60; // 5 minutos de referência
    
    // Mapear arrays de potência diários de referência
    let pRealReal = dfDia.map(r => Math.max(0, r.active_power));
    let pTeoReal = dfDia.map(r => Math.min(k * r.irradiance, POTENCIA_NOMINAL + 20));
    let pPerdReal = dfDia.map((p, i) => {
        let valida = p.active_power >= POTENCIA_MINIMA && p.irradiance >= reguaSkid;
        return valida ? Math.max(0, pTeoReal[i] - p.active_power) : 0;
    });
    
    // Valores de referência (alta resolução usando Trapézio)
    let eGenRef = calcularTrapezio(pRealReal, dxReal);
    let ePerdRef = calcularTrapezio(pPerdReal, dxReal);
    
    // Amostragem Simulada (Δt)
    let simDt = appState.simDt;
    let passo = simDt / 5;
    let dfSim = dfDia.filter((_, idx) => idx % passo === 0);
    
    let dxSim = simDt / 60;
    let pRealSim = dfSim.map(r => Math.max(0, r.active_power));
    let pTeoSim = dfSim.map(r => Math.min(k * r.irradiance, POTENCIA_NOMINAL + 20));
    let pPerdSim = dfSim.map((p, i) => {
        let valida = p.active_power >= POTENCIA_MINIMA && p.irradiance >= reguaSkid;
        return valida ? Math.max(0, pTeoSim[i] - p.active_power) : 0;
    });
    
    // Calcular aproximação conforme método selecionado
    let eGenSim = 0;
    let ePerdSim = 0;
    let metodo = appState.metodoIntegracao;
    
    if (metodo === 'riemann_esquerda') {
        eGenSim = calcularRiemann(pRealSim, dxSim, 'left');
        ePerdSim = calcularRiemann(pPerdSim, dxSim, 'left');
    } else if (metodo === 'riemann_direita') {
        eGenSim = calcularRiemann(pRealSim, dxSim, 'right');
        ePerdSim = calcularRiemann(pPerdSim, dxSim, 'right');
    } else if (metodo === 'trapezio') {
        eGenSim = calcularTrapezio(pRealSim, dxSim);
        ePerdSim = calcularTrapezio(pPerdSim, dxSim);
    } else if (metodo === 'simpson') {
        eGenSim = calcularSimpson(pRealSim, dxSim);
        ePerdSim = calcularSimpson(pPerdSim, dxSim);
    }
    
    // Exibir Cards de Métricas do Lab
    let errGenAbs = eGenSim - eGenRef;
    let errGenPct = (errGenAbs / eGenRef * 100) || 0;
    let errPerdAbs = ePerdSim - ePerdRef;
    let errPerdPct = (errPerdAbs / ePerdRef * 100) || 0;
    
    let cardRow = document.getElementById('lab-metrics-row');
    cardRow.innerHTML = `
        <div class="metric-card gerada">
            <div class="metric-label">⚡ Energia Gerada (Aprox.)</div>
            <div class="metric-value">${eGenSim.toFixed(2)} kWh</div>
            <div class="metric-delta ${errGenAbs >= 0 ? 'positive' : 'negative'}">
                <i class="fa-solid ${errGenAbs >= 0 ? 'fa-arrow-up' : 'fa-arrow-down'}"></i>
                ${simDt === 5 ? 'Resolução Máxima' : `${errGenAbs >= 0 ? '+' : ''}${errGenAbs.toFixed(2)} kWh (${errGenPct.toFixed(1)}%) vs Ref.`}
            </div>
        </div>
        <div class="metric-card perdida">
            <div class="metric-label">📉 Energia Perdida (Aprox.)</div>
            <div class="metric-value">${ePerdSim.toFixed(2)} kWh</div>
            <div class="metric-delta ${errPerdAbs >= 0 ? 'positive' : 'negative'}">
                <i class="fa-solid ${errPerdAbs >= 0 ? 'fa-arrow-up' : 'fa-arrow-down'}"></i>
                ${simDt === 5 ? 'Resolução Máxima' : `${errPerdAbs >= 0 ? '+' : ''}${errPerdAbs.toFixed(2)} kWh (${errPerdPct.toFixed(1)}%) vs Ref.`}
            </div>
        </div>
        <div class="metric-card regua">
            <div class="metric-label">📏 Partição Simulada</div>
            <div class="metric-value">Δt = ${simDt} min</div>
            <div class="metric-delta positive"><i class="fa-solid fa-calculator"></i> ${dfSim.length} Pontos de Integração</div>
        </div>
    `;
    
    // --- Tabela Comparativa de Erros ---
    let compBody = document.querySelector('#table-lab-errors tbody');
    compBody.innerHTML = "";
    
    let metodosLista = {
        'riemann_esquerda': "Soma de Riemann (Esquerda)",
        'riemann_direita': "Soma de Riemann (Direita)",
        'trapezio': "Regra dos Trapézios",
        'simpson': "Regra de Simpson (1/3)"
    };
    
    Object.keys(metodosLista).forEach(mKey => {
        let mNome = metodosLista[mKey];
        let valGen = 0, valPerd = 0;
        
        if (mKey === 'riemann_esquerda') {
            valGen = calcularRiemann(pRealSim, dxSim, 'left');
            valPerd = calcularRiemann(pPerdSim, dxSim, 'left');
        } else if (mKey === 'riemann_direita') {
            valGen = calcularRiemann(pRealSim, dxSim, 'right');
            valPerd = calcularRiemann(pPerdSim, dxSim, 'right');
        } else if (mKey === 'trapezio') {
            valGen = calcularTrapezio(pRealSim, dxSim);
            valPerd = calcularTrapezio(pPerdSim, dxSim);
        } else if (mKey === 'simpson') {
            valGen = calcularSimpson(pRealSim, dxSim);
            valPerd = calcularSimpson(pPerdSim, dxSim);
        }
        
        let dGen = valGen - eGenRef;
        let pGen = (dGen / eGenRef * 100) || 0;
        let dPerd = valPerd - ePerdRef;
        let pPerd = (dPerd / ePerdRef * 100) || 0;
        
        let row = document.createElement('tr');
        row.innerHTML = `
            <td><strong>${mNome}</strong></td>
            <td>${valGen.toFixed(2)} kWh</td>
            <td style="color:${dGen >= 0 ? 'var(--accent-emerald)' : 'var(--accent-red)'}; font-weight:600;">
                ${simDt === 5 ? 'Referência' : `${dGen >= 0 ? '+' : ''}${dGen.toFixed(2)} (${dGen >= 0 ? '+' : ''}${pGen.toFixed(2)}%)`}
            </td>
            <td>${valPerd.toFixed(2)} kWh</td>
            <td style="color:${dPerd >= 0 ? 'var(--accent-emerald)' : 'var(--accent-red)'}; font-weight:600;">
                ${simDt === 5 ? 'Referência' : `${dPerd >= 0 ? '+' : ''}${dPerd.toFixed(2)} (${dPerd >= 0 ? '+' : ''}${pPerd.toFixed(2)}%)`}
            </td>
        `;
        compBody.appendChild(row);
    });
    
    // --- Renderizar Gráfico de Integração do Lab (ECharts) ---
    let chart = getChartInstance('chart-lab-integral');
    if (!chart) return;
    
    let xAxisTimes = dfDia.map(r => r.date_time.toLocaleTimeString('pt-BR', {hour:'2-digit', minute:'2-digit'}));
    
    // Pontos de amostragem simulada para marcar no gráfico
    const xAxisTimesSet = new Set(dfSim.map(r => r.date_time.toLocaleTimeString('pt-BR', {hour:'2-digit', minute:'2-digit'})));

    // Séries e fatias
    let series = [
        {
            name: 'Potência Gerada Real (kW)',
            type: 'line',
            data: pRealReal.map(v => Math.round(v)),
            color: CORES.energiaGerada,
            smooth: true,
            lineStyle: { width: 2.5 },
            symbol: (val, params) => xAxisTimesSet.has(xAxisTimes[params.dataIndex]) ? 'circle' : 'none',
            symbolSize: 5,
            areaStyle: { color: { type:'linear',x:0,y:0,x2:0,y2:1,
                colorStops:[{offset:0,color:'rgba(22,163,74,0.18)'},{offset:1,color:'rgba(22,163,74,0.01)'}]
            }},
            z: 5
        },
        {
            name: 'Potência Teórica (kW)',
            type: 'line',
            data: pTeoReal.map(v => Math.round(v)),
            color: '#3B82F6',
            lineStyle: { type: 'dashed', width: 1.5 },
            symbol: 'none',
            z: 4
        }
    ];
    
    // Adiciona as fatias geométricas
    if (appState.mostrarFatias) {
        if (metodo === 'riemann_esquerda' || metodo === 'riemann_direita') {
            // Riemann: fatias em retângulos contínuos e literais usando step line de ECharts
            let riemannVals = dfDia.map(rDia => {
                let timeVal = rDia.date_time.getTime();
                
                // Encontra qual ponto em dfSim iniciou este intervalo de amostragem
                let simIdx = -1;
                for (let i = 0; i < dfSim.length; i++) {
                    if (dfSim[i].date_time.getTime() <= timeVal) {
                        simIdx = i;
                    } else {
                        break;
                    }
                }
                
                if (simIdx !== -1) {
                    let h = 0;
                    if (metodo === 'riemann_esquerda') {
                        // Esquerda: altura = valor REAL no ponto ESQUERDO do intervalo
                        h = pRealSim[simIdx];
                    } else if (metodo === 'riemann_direita') {
                        // Direita: altura = valor REAL no ponto DIREITO do intervalo
                        if (timeVal > dfSim[simIdx].date_time.getTime() && simIdx + 1 < dfSim.length) {
                            h = pRealSim[simIdx + 1];
                        } else {
                            h = pRealSim[simIdx];
                        }
                    }
                    return Math.round(h);
                }
                return 0;
            });

            // Marca os pontos de amostragem no eixo x
            const riemannSimSet = new Set(dfSim.map(r => r.date_time.getTime()));

            series.push({
                name: 'Fatias de Integração (Riemann)',
                type: 'line',
                step: metodo === 'riemann_esquerda' ? 'end' : 'start',
                data: riemannVals,
                color: 'rgba(22, 163, 74, 0.9)',
                symbol: (val, params) => riemannSimSet.has(dfDia[params.dataIndex]?.date_time.getTime()) ? 'circle' : 'none',
                symbolSize: 7,
                areaStyle: {
                    color: {
                        type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
                        colorStops: [
                            { offset: 0, color: 'rgba(22, 163, 74, 0.22)' },
                            { offset: 1, color: 'rgba(22, 163, 74, 0.02)' }
                        ]
                    }
                },
                lineStyle: { color: 'rgba(22, 163, 74, 0.95)', width: 2.5 },
                z: 3
            });
        } else if (metodo === 'trapezio') {
            // Trapézio: pontos amostrados ligados por retas + paredes verticais em cada ponto.
            // Estrutura de cada trapézio: parede esq | topo inclinado | parede dir | base (eixo X)
            const simTimesMap = new Map(dfSim.map((r, i) => [r.date_time.getTime(), i]));

            let trapValsNull = dfDia.map(r => {
                let i = simTimesMap.get(r.date_time.getTime());
                return i !== undefined ? pRealSim[i] : null;
            });

            // Topo dos trapézios: retas conectando os pontos amostrados
            series.push({
                name: 'Fatias de Integração (Trapézio)',
                type: 'line',
                data: trapValsNull,
                connectNulls: true,
                smooth: false,
                color: 'rgba(37, 99, 235, 1)',
                symbol: 'circle',
                symbolSize: 9,
                areaStyle: {
                    color: {
                        type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
                        colorStops: [
                            { offset: 0, color: 'rgba(37, 99, 235, 0.20)' },
                            { offset: 1, color: 'rgba(37, 99, 235, 0.03)' }
                        ]
                    }
                },
                lineStyle: { color: 'rgba(37, 99, 235, 1)', width: 2.5 },
                z: 3
            });

            // Paredes verticais: barras finas em cada ponto amostrado (de 0 até o valor)
            // Criam o contorno completo do trapézio e ficam mais visíveis conforme Δt diminui
            series.push({
                name: '_trapWalls',
                type: 'bar',
                data: trapValsNull,
                barWidth: 3,
                itemStyle: { color: 'rgba(37, 99, 235, 0.55)', borderRadius: 0 },
                silent: true,
                emphasis: { disabled: true },
                legendHoverLink: false,
                z: 4
            });
        } else if (metodo === 'simpson') {
            // Simpson: apenas os pontos amostrados com curva suave entre eles (aproximação parabólica).
            const simTimesSimp = new Set(dfSim.map(r => r.date_time.getTime()));
            let simValMapSimp = {};
            dfSim.forEach((r, i) => { simValMapSimp[r.date_time.getTime()] = pRealSim[i]; });

            let simpValsNull = dfDia.map(r => {
                let t = r.date_time.getTime();
                return simTimesSimp.has(t) ? simValMapSimp[t] : null;
            });

            series.push({
                name: 'Fatias de Integração (Simpson)',
                type: 'line',
                data: simpValsNull,
                connectNulls: true,   // liga os pontos amostrados com curva suave → parábola
                smooth: true,
                color: 'rgba(124, 58, 237, 0.9)',
                symbol: (val) => val !== null ? 'diamond' : 'none',
                symbolSize: 8,
                areaStyle: { color: 'rgba(124, 58, 237, 0.08)' },
                lineStyle: { color: 'rgba(124, 58, 237, 0.85)', width: 2.5 },
                z: 3
            });
        }
    }
    
    let opt = {
        backgroundColor: CORES.chartBg,
        tooltip: {
            trigger: 'axis',
            axisPointer: { type: 'line', lineStyle: { color: '#CBD5E1', type: 'dashed' } },
            backgroundColor: '#FFFFFF', borderColor: '#E2E8F0', borderWidth: 1,
            textStyle: { color: '#1E293B', fontSize: 12 },
            formatter: (params) => {
                let label = params[0]?.axisValue ?? '';
                let isSamplePoint = xAxisTimesSet.has(label);
                let rows = params
                    .filter(p => !p.seriesName.startsWith('_') && p.value !== null && p.value !== undefined)
                    .map(p =>
                        `<div style="display:flex;justify-content:space-between;gap:14px;padding:1px 0">
                            <span style="color:#64748B">${p.marker} ${p.seriesName.replace(' (kW)','')}</span>
                            <strong>${p.value} kW</strong>
                        </div>`
                    ).join('');
                return `<div style="font-weight:600;font-size:11px;color:#64748B;margin-bottom:5px">${label}${isSamplePoint ? ' <span style=\"background:#EFF6FF;color:#2563EB;border-radius:3px;padding:1px 5px;font-size:10px\">ponto Δt</span>' : ''}</div>${rows}`;
            }
        },
        legend: {
            data: ['Potência Gerada Real (kW)', 'Potência Teórica (kW)', 'Fatias de Integração (Riemann)', 'Fatias de Integração (Trapézio)', 'Fatias de Integração (Simpson)'],
            textStyle: { color: CORES.text, fontSize: 11 },
            itemGap: 14, top: 4, icon: 'roundRect', itemWidth: 14, itemHeight: 5
        },
        grid: { left: '3%', right: '3%', bottom: '6%', top: '12%', containLabel: true },
        xAxis: {
            type: 'category', data: xAxisTimes,
            axisLabel: { color: CORES.text, fontSize: 10, interval: Math.floor(xAxisTimes.length / 8) },
            axisLine: { lineStyle: { color: '#E2E8F0' } }, axisTick: { show: false }
        },
        yAxis: {
            type: 'value', name: 'Potência (kW)', max: 285,
            nameTextStyle: { color: CORES.text, fontSize: 11 },
            axisLabel: { color: CORES.text, fontSize: 11 },
            splitLine: { lineStyle: { color: CORES.gridLine } },
            axisLine: { show: false }, axisTick: { show: false }
        },
        series: series
    };
    chart.setOption(opt);
    
    // Atualiza fórmulas matemáticas do LaTeX na tela via MathJax
    if (window.MathJax) {
        MathJax.typesetPromise();
    }
}
