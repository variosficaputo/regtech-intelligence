# ==============================================================================
# APLICAÇÃO WEB: REGTECH INTELLIGENCE HUB (V2.0 - FASES 1 & 2 INTEGRADAS)
# Fase 1: Entity Resolution, Risk Scoring (0-100) e Auditoria Top 50 Emendas
# Fase 2: Background Check / Due Diligence (CNPJ + QSA + CGU) e Precatórios (CNJ)
# Paleta: Branco Neutro (#FFFFFF) + Roxo Corporativo (#7C3AED / #5B21B6)
# ==============================================================================

import streamlit as st
import pandas as pd
import plotly.express as px
import requests
import os
import re

# ------------------------------------------------------------------------------
# 1. CONFIGURAÇÃO DA PÁGINA E IDENTIDADE VISUAL (BRANCO + ROXO)
# ------------------------------------------------------------------------------
st.set_page_config(
    page_title="Regtech Intelligence Hub",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
    <style>
    .main { background-color: #FFFFFF; }
    section[data-testid="stSidebar"] {
        background-color: #F8FAFC;
        border-right: 1px solid #E2E8F0;
    }
    div[data-testid="metric-container"] {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 4px solid #7C3AED;
        padding: 18px 22px;
        border-radius: 12px;
        box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
    }
    .hero-banner {
        background: linear-gradient(135deg, #4C1D95 0%, #7C3AED 100%);
        padding: 28px 32px;
        border-radius: 14px;
        margin-bottom: 26px;
        box-shadow: 0 10px 25px rgba(124, 58, 237, 0.15);
    }
    .hero-badge {
        display: inline-block;
        background-color: rgba(255, 255, 255, 0.18);
        color: #FFFFFF;
        font-size: 12px;
        font-weight: 600;
        padding: 4px 12px;
        border-radius: 20px;
        margin-bottom: 10px;
        letter-spacing: 0.5px;
        text-transform: uppercase;
    }
    .hero-title {
        color: #FFFFFF;
        font-size: 34px;
        font-weight: 800;
        margin: 0;
        letter-spacing: -0.6px;
    }
    .hero-subtitle {
        color: #EDE9FE;
        font-size: 15px;
        margin-top: 8px;
        font-weight: 400;
    }
    .source-item {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-left: 3px solid #7C3AED;
        padding: 8px 12px;
        border-radius: 8px;
        margin-bottom: 8px;
        font-size: 13px;
        color: #1E293B;
        font-weight: 500;
    }
    .info-card {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-left: 4px solid #7C3AED;
        padding: 16px 20px;
        border-radius: 10px;
        margin-bottom: 16px;
    }
    </style>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------------------
# 2. LEITURA AUTOMÁTICA DE SEGREDOS (st.secrets) E UTILITÁRIOS
# ------------------------------------------------------------------------------
def obter_segredo(nome_chave, valor_padrao=""):
    """
    Lê automaticamente chaves de API configuradas no Streamlit Cloud (st.secrets)
    ou em variáveis de ambiente, sem gerar erro caso o arquivo secrets.toml não exista.
    """
    try:
        if nome_chave in st.secrets:
            return str(st.secrets[nome_chave]).strip()
    except Exception:
        pass
    return os.environ.get(nome_chave, valor_padrao).strip()

# Chave pública oficial divulgada na documentação do CNJ DataJud
DATAJUD_PUBLIC_KEY_DEFAULT = "cDZHYzlZa0JadVREZDJCendQbXY6SkJlTzNjLV9TRENyQk1RdnFKZGRQdw=="

TOKEN_TRANSPARENCIA = obter_segredo("TRANSPARENCIA_API_KEY", "")
TOKEN_DATAJUD       = obter_segredo("DATAJUD_API_KEY", DATAJUD_PUBLIC_KEY_DEFAULT)

def limpar_numeros(texto):
    """Remove pontos, traços, barras e espaços deixando apenas dígitos."""
    return re.sub(r"\D", "", str(texto))

def formatar_cnpj(cnpj_limpo):
    """Formata 14 dígitos no padrão 00.000.000/0000-00."""
    c = limpar_numeros(cnpj_limpo)
    if len(c) == 14:
        return f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"
    return cnpj_limpo

def formatar_brl(valor):
    """Converte valores numéricos para o padrão monetário brasileiro (R$ 1.234,56)."""
    if pd.isna(valor) or valor is None or str(valor).strip() == "":
        return "R$ 0,00"
    texto = str(valor).strip()
    if texto.startswith("R$"):
        return texto
    try:
        num = float(texto)
        if num == 0:
            return "R$ 0,00"
        padrao_us = f"{num:,.2f}"
        padrao_br = padrao_us.replace(",", "X").replace(".", ",").replace("X", ".")
        return f"R$ {padrao_br}"
    except ValueError:
        return texto

def aplicar_moeda_brl(df):
    """Identifica colunas financeiras e aplica formatação BRL automaticamente."""
    if df.empty:
        return df
    df_mod = df.copy()
    palavras_chave = ["VALOR", "R$", "DIVIDA", "DÍVIDA", "ISENCAO", "ISENÇÃO", "PAGO", "CONSOLIDADO", "RENUNCIA", "RENÚNCIA"]
    for col in df_mod.columns:
        col_upper = str(col).upper()
        if any(k in col_upper for k in palavras_chave) and "SCORE" not in col_upper and "QTD" not in col_upper:
            amostra = df_mod[col].dropna().astype(str).head(5).str.upper().tolist()
            if not any(x in ["SIM", "NÃO", "NAO"] for x in amostra):
                df_mod[col] = df_mod[col].apply(formatar_brl)
    return df_mod

# ------------------------------------------------------------------------------
# 3. CARREGAMENTO DAS BASES DA FASE 1 (.pkl)
# ------------------------------------------------------------------------------
def localizar_caminho(nome_arquivo):
    if os.path.exists(nome_arquivo):
        return nome_arquivo
    caminho_subpasta = os.path.join("dados_portal", nome_arquivo)
    if os.path.exists(caminho_subpasta):
        return caminho_subpasta
    return None

def recalcular_parecer_exato(row):
    tem_emenda  = (str(row.get("Emenda_2024", "")).upper() == "SIM") or (str(row.get("Emenda_2025", "")).upper() == "SIM")
    tem_isencao = (str(row.get("Isencao_Fiscal_RFB", "")).upper() == "SIM")
    tem_divida  = (str(row.get("Devedor_PGFN", "")).upper() == "SIM")
    qtd_bases = sum([tem_emenda, tem_isencao, tem_divida])

    if qtd_bases == 3:
        return "CRÍTICO (Tripla: Emenda + Isenção + Dívida)"
    elif qtd_bases == 2:
        if tem_emenda and tem_divida:
            return "ALTO (Dupla: Emenda + Dívida PGFN)"
        elif tem_emenda and tem_isencao:
            return "ALTO (Dupla: Emenda + Isenção RFB)"
        else:
            return "ALTO (Dupla: Isenção RFB + Dívida PGFN)"
    else:
        return "BAIXO (Ocorrência Única)"

@st.cache_data
def carregar_bases():
    arq_risco = localizar_caminho("cruzamento_risco.pkl")
    arq_tab_a = localizar_caminho("top50_bancadas.pkl")
    arq_tab_b = localizar_caminho("top50_individuais.pkl")

    df_risco = pd.read_pickle(arq_risco) if arq_risco else pd.DataFrame()
    df_tab_a = pd.read_pickle(arq_tab_a) if arq_tab_a else pd.DataFrame()
    df_tab_b = pd.read_pickle(arq_tab_b) if arq_tab_b else pd.DataFrame()

    if not df_risco.empty:
        df_risco["Parecer_Compliance"] = df_risco.apply(recalcular_parecer_exato, axis=1)

    df_risco = aplicar_moeda_brl(df_risco)
    df_tab_a = aplicar_moeda_brl(df_tab_a)
    df_tab_b = aplicar_moeda_brl(df_tab_b)
    return df_risco, df_tab_a, df_tab_b

df_risco, df_tab_a, df_tab_b = carregar_bases()

# ------------------------------------------------------------------------------
# 4. CONECTORES DE APIs PÚBLICAS NACIONAIS (FASE 2)
# ------------------------------------------------------------------------------

# 4.1 Consulta Cadastral + QSA (BrasilAPI — 100% Gratuita e Aberta)
@st.cache_data(ttl=3600, show_spinner=False)
def consultar_cnpj_brasilapi(cnpj_limpo):
    """Consulta dados cadastrais completos e Quadro Societário (QSA) na BrasilAPI."""
    url = f"https://brasilapi.com.br/api/cnpj/v1/{cnpj_limpo}"
    try:
        resp = requests.get(url, timeout=15)
        if resp.status_code == 200:
            return resp.json(), None
        elif resp.status_code == 404:
            return None, "CNPJ não encontrado na base da Receita Federal / BrasilAPI."
        else:
            return None, f"BrasilAPI retornou status {resp.status_code}. Tente novamente em instantes."
    except requests.exceptions.RequestException as e:
        return None, f"Erro de conexão com a BrasilAPI: {e}"

# 4.2 Consulta de Sanções Federais (Portal da Transparência — CEIS, CNEP, CEPIM)
@st.cache_data(ttl=3600, show_spinner=False)
def consultar_sancoes_cgu(cnpj_limpo, api_key):
    """
    Consulta em tempo real os cadastros sancionatórios da CGU:
    - CEIS (Empresas Inidôneas e Suspensas)
    - CNEP (Empresas Punidas - Lei Anticorrupção)
    - CEPIM (Entidades Sem Fins Lucrativos Impedidas)
    """
    if not api_key:
        return None, "TOKEN_AUSENTE"

    headers = {"chave-api-dados": api_key, "accept": "application/json"}
    endpoints = {
        "CEIS": f"https://api.portaldatransparencia.gov.br/api-de-dados/ceis?codigoSancionado={cnpj_limpo}&pagina=1",
        "CNEP": f"https://api.portaldatransparencia.gov.br/api-de-dados/cnep?codigoSancionado={cnpj_limpo}&pagina=1",
        "CEPIM": f"https://api.portaldatransparencia.gov.br/api-de-dados/cepim?cnpjSancionado={cnpj_limpo}&pagina=1",
    }

    resultados = {}
    erros = []
    for nome_base, url in endpoints.items():
        try:
            r = requests.get(url, headers=headers, timeout=15)
            if r.status_code == 200:
                dados = r.json()
                resultados[nome_base] = dados if isinstance(dados, list) else []
            elif r.status_code in (401, 403):
                return None, "TOKEN_INVALIDO"
            else:
                resultados[nome_base] = []
                erros.append(f"{nome_base} (HTTP {r.status_code})")
        except requests.exceptions.RequestException as e:
            resultados[nome_base] = []
            erros.append(f"{nome_base} (Timeout/Conexão)")

    aviso = ", ".join(erros) if erros else None
    return resultados, aviso

# 4.3 Mapeamento Oficial de Tribunais para a API Pública do DataJud (CNJ)
MAPA_TRFS = {
    "01": ("trf1", "TRF 1ª Região (AC, AM, AP, BA, DF, GO, MA, MT, PA, PI, RO, RR, TO)"),
    "02": ("trf2", "TRF 2ª Região (RJ, ES)"),
    "03": ("trf3", "TRF 3ª Região (SP, MS)"),
    "04": ("trf4", "TRF 4ª Região (PR, SC, RS)"),
    "05": ("trf5", "TRF 5ª Região (AL, CE, PB, PE, RN, SE)"),
    "06": ("trf6", "TRF 6ª Região (MG)"),
}

MAPA_TJS = {
    "01": ("tjac", "TJAC - Acre"), "02": ("tjal", "TJAL - Alagoas"), "03": ("tjap", "TJAP - Amapá"),
    "04": ("tjam", "TJAM - Amazonas"), "05": ("tjba", "TJBA - Bahia"), "06": ("tjce", "TJCE - Ceará"),
    "07": ("tjdft", "TJDFT - Distrito Federal"), "08": ("tjes", "TJES - Espírito Santo"), "09": ("tjgo", "TJGO - Goiás"),
    "10": ("tjma", "TJMA - Maranhão"), "11": ("tjmt", "TJMT - Mato Grosso"), "12": ("tjms", "TJMS - Mato Grosso do Sul"),
    "13": ("tjmg", "TJMG - Minas Gerais"), "14": ("tjpa", "TJPA - Pará"), "15": ("tjpb", "TJPB - Paraíba"),
    "16": ("tjpr", "TJPR - Paraná"), "17": ("tjpe", "TJPE - Pernambuco"), "18": ("tjpi", "TJPI - Piauí"),
    "19": ("tjrj", "TJRJ - Rio de Janeiro"), "20": ("tjrn", "TJRN - Rio Grande do Norte"), "21": ("tjrs", "TJRS - Rio Grande do Sul"),
    "22": ("tjro", "TJRO - Rondônia"), "23": ("tjrr", "TJRR - Roraima"), "24": ("tjsc", "TJSC - Santa Catarina"),
    "25": ("tjse", "TJSE - Sergipe"), "26": ("tjsp", "TJSP - São Paulo"), "27": ("tjto", "TJTO - Tocantins"),
}

def identificar_tribunal_por_cnj(num_cnj_limpo):
    """
    Decodifica os 20 dígitos do padrão CNJ (NNNNNNN-DD.AAAA.J.TR.OOOO):
    - Posição 13 (J): 4 = Justiça Federal | 8 = Justiça Estadual/Municipal
    - Posições 14-15 (TR): Código do Tribunal
    """
    if len(num_cnj_limpo) != 20:
        return None, None, None
    ramo = num_cnj_limpo[13]
    cod_tr = num_cnj_limpo[14:16]

    if ramo == "4" and cod_tr in MAPA_TRFS:
        alias, nome = MAPA_TRFS[cod_tr]
        return alias, nome, "Federal"
    elif ramo == "8" and cod_tr in MAPA_TJS:
        alias, nome = MAPA_TJS[cod_tr]
        return alias, nome, "Estadual / Municipal"
    return None, None, None

@st.cache_data(ttl=1800, show_spinner=False)
def consultar_datajud(alias_tribunal, payload_query, api_key):
    """Executa consulta POST na API Pública do DataJud (CNJ)."""
    url = f"https://api-publica.datajud.cnj.jus.br/api_publica_{alias_tribunal}/_search"
    headers = {
        "Authorization": f"APIKey {api_key}",
        "Content-Type": "application/json"
    }
    try:
        resp = requests.post(url, headers=headers, json=payload_query, timeout=20)
        if resp.status_code == 200:
            hits = resp.json().get("hits", {}).get("hits", [])
            return [h.get("_source", {}) for h in hits], None
        elif resp.status_code in (401, 403):
            return [], "Chave de API do DataJud recusada pelo servidor do CNJ."
        else:
            return [], f"DataJud retornou status HTTP {resp.status_code}."
    except requests.exceptions.RequestException as e:
        return [], f"Erro de conexão com o DataJud (CNJ): {e}"

def formatar_processos_datajud(lista_fontes, esfera_padrao):
    """Converte a resposta JSON do DataJud em uma tabela limpa para auditoria."""
    linhas = []
    for proc in lista_fontes:
        num = proc.get("numeroProcesso", "")
        if len(num) == 20:
            num_fmt = f"{num[:7]}-{num[7:9]}.{num[9:13]}.{num[13]}.{num[14:16]}.{num[16:]}"
        else:
            num_fmt = num

        classe_nome = proc.get("classe", {}).get("nome", "Não informada")
        orgao_nome = proc.get("orgaoJulgador", {}).get("nome", "Não informado")
        data_aj = str(proc.get("dataAjuizamento", ""))[:10]
        if len(data_aj) == 8 and data_aj.isdigit():
            data_aj = f"{data_aj[:4]}-{data_aj[4:6]}-{data_aj[6:]}"

        assuntos_lista = [a.get("nome", "") for a in proc.get("assuntos", []) if isinstance(a, dict)]
        assuntos_txt = ", ".join([a for a in assuntos_lista if a]) or "Não especificado"

        movs = proc.get("movimentos", [])
        ultima_mov = "Sem movimentação registrada"
        if movs and isinstance(movs, list):
            # Ordena pela dataHora mais recente
            movs_ord = sorted(movs, key=lambda x: str(x.get("dataHora", "")), reverse=True)
            m0 = movs_ord[0]
            dt_m = str(m0.get("dataHora", ""))[:10]
            ultima_mov = f"{dt_m} — {m0.get('nome', '')}"

        # Identifica se há menção explícita a Município no órgão julgador ou assuntos
        esfera_detectada = esfera_padrao
        texto_busca = f"{orgao_nome} {assuntos_txt}".upper()
        if "MUNICIP" in texto_busca and esfera_padrao != "Federal":
            esfera_detectada = "Municipal (via TJ)"

        linhas.append({
            "Número do Processo (CNJ)": num_fmt,
            "Esfera": esfera_detectada,
            "Tribunal": proc.get("tribunal", "").upper(),
            "Classe Processual": classe_nome,
            "Data Ajuizamento": data_aj,
            "Órgão Julgador / Vara": orgao_nome,
            "Assuntos": assuntos_txt,
            "Última Movimentação": ultima_mov
        })
    return pd.DataFrame(linhas)

# ------------------------------------------------------------------------------
# 5. CABEÇALHO PRINCIPAL E BARRA LATERAL MINIMALISTA
# ------------------------------------------------------------------------------
st.markdown("""
    <div class="hero-banner">
        <span class="hero-badge">Fase 2 Ativa • Due Diligence & Precatórios</span>
        <p class="hero-title">🛡️ Regtech Intelligence Hub</p>
        <p class="hero-subtitle">Background Check (CNPJ & QSA) • Sanções Federais (CGU) • Precatórios (DataJud/CNJ) • Auditoria Pública</p>
    </div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### ⚙️ Painel de Controle")
    st.caption("STATUS DAS CONEXÕES (FASE 2)")

    st.markdown('<div class="source-item">✓ BrasilAPI (CNPJ + QSA) — Online</div>', unsafe_allow_html=True)
    st.markdown('<div class="source-item">✓ CNJ DataJud (Precatórios) — Online</div>', unsafe_allow_html=True)

    if TOKEN_TRANSPARENCIA:
        st.markdown('<div class="source-item">✓ API Transparência (CEIS/CNEP) — Ativa</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="source-item" style="border-left-color:#F59E0B;">⚠ API Transparência — Aguardando Chave</div>', unsafe_allow_html=True)

    st.markdown("---")
    st.caption("BASES ANALÍTICAS (FASE 1)")
    st.markdown('<div class="source-item">✓ Emendas 2024–2025 + PGFN + RFB</div>', unsafe_allow_html=True)

    st.markdown("---")
    st.caption("Desenvolvido por **Ericc Guimarães Ribeiro**\nRegTech & Financial Crime Analytics")

# ------------------------------------------------------------------------------
# 6. CARTÕES DE INDICADORES PRINCIPAIS (KPIs CONSOLIDADOS)
# ------------------------------------------------------------------------------
k1, k2, k3, k4 = st.columns(4)

total_grupos    = len(df_risco) if not df_risco.empty else 0
alertas_altos   = len(df_risco[df_risco["Parecer_Compliance"].str.startswith(("CRÍTICO", "ALTO"))]) if not df_risco.empty else 0
recorrentes_ind = int((df_tab_b["Repetiu_2024_e_2025"] == "SIM").sum()) if not df_tab_b.empty else 0
recorrentes_col = int((df_tab_a["Repetiu_2024_e_2025"] == "SIM").sum()) if not df_tab_a.empty else 0

k1.metric("Grupos Econômicos Mapeados", f"{total_grupos:,}", "Base Fase 1 (Raiz CNPJ)")
k2.metric("Alertas Alto / Crítico", f"{alertas_altos:,}", "Sobreposição Real")
k3.metric("APIs Públicas Conectadas", "3 Motores", "Receita • CGU • CNJ")
k4.metric("Esferas de Precatórios", "Fed / Est / Mun", "27 TJs + 6 TRFs (DataJud)")

st.markdown("<br>", unsafe_allow_html=True)

# ------------------------------------------------------------------------------
# 7. ABAS INTERATIVAS DO PORTAL (FASE 2 EM DESTAQUE + FASE 1 PRESERVADA)
# ------------------------------------------------------------------------------
aba_dd, aba_prec, aba1, aba2, aba3 = st.tabs([
    "🔎 Background Check & Due Diligence (CNPJ)",
    "⚖️ Consulta de Precatórios (Fed / Est / Mun)",
    "📊 Visão Analítica (Fase 1)",
    "🚨 Risk Scoring Raiz CNPJ (Fase 1)",
    "🏛️ Auditoria Top 50 Emendas (Fase 1)"
])

# ==============================================================================
# ABA 4 (DESTAQUE FASE 2): BACKGROUND CHECK & DUE DILIGENCE (CNPJ + QSA + CGU)
# ==============================================================================
with aba_dd:
    st.subheader("Motor de Background Check & Due Diligence Corporativa (KYB)")
    st.caption("Consulta em tempo real: Situação Cadastral, Capital Social, Quadro Societário (QSA), Sanções Federais (CEIS/CNEP/CEPIM) e Cruzamento com a Base de Risco Interna.")

    col_in, col_btn = st.columns([3, 1])
    with col_in:
        cnpj_digitado = st.text_input(
            "Digite o CNPJ completo (14 dígitos):",
            placeholder="Ex: 33.592.510/0001-54 ou 00000000000191",
            key="input_cnpj_dd"
        )
    with col_btn:
        st.markdown("<br>", unsafe_allow_html=True)
        executar_dd = st.button("🔍 Executar Due Diligence", type="primary", use_container_width=True)

    if executar_dd:
        cnpj_limpo = limpar_numeros(cnpj_digitado)
        if len(cnpj_limpo) != 14:
            st.error("Por favor, digite um CNPJ válido com exatamente 14 dígitos numéricos.")
        else:
            with st.spinner(f"Consultando bases públicas nacionais para o CNPJ {formatar_cnpj(cnpj_limpo)}..."):
                dados_rfb, erro_rfb = consultar_cnpj_brasilapi(cnpj_limpo)
                sancoes_cgu, status_cgu = consultar_sancoes_cgu(cnpj_limpo, TOKEN_TRANSPARENCIA)

            if erro_rfb:
                st.error(erro_rfb)
            elif dados_rfb:
                # 1. Cruzamento automático com a Base da Fase 1 pela Raiz de 8 dígitos
                raiz_8 = cnpj_limpo[:8]
                match_fase1 = pd.DataFrame()
                if not df_risco.empty and "Raiz_CNPJ" in df_risco.columns:
                    match_fase1 = df_risco[df_risco["Raiz_CNPJ"].astype(str).str.zfill(8) == raiz_8]

                # 2. Contagem de Sanções CGU
                total_sancoes = 0
                if isinstance(sancoes_cgu, dict):
                    total_sancoes = sum(len(v) for v in sancoes_cgu.values())

                # 3. KPIs da Empresa Consultada
                situacao = str(dados_rfb.get("descricao_situacao_cadastral", "N/A")).upper()
                capital_brl = formatar_brl(dados_rfb.get("capital_social", 0))
                lista_qsa = dados_rfb.get("qsa", []) or []

                st.markdown(f"### 🏢 {dados_rfb.get('razao_social', 'Razão Social não informada')}")
                st.caption(f"**CNPJ:** {formatar_cnpj(cnpj_limpo)}  |  **Nome Fantasia:** {dados_rfb.get('nome_fantasia') or 'Não informado'}  |  **Raiz Econômica:** `{raiz_8}`")

                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Situação Cadastral", situacao, f"Abertura: {dados_rfb.get('data_inicio_atividade', '-')}")
                m2.metric("Capital Social", capital_brl, f"Porte: {dados_rfb.get('porte', '-')}")
                m3.metric("Quadro Societário (QSA)", f"{len(lista_qsa)} sócio(s)", "Estrutura Societária")

                if status_cgu == "TOKEN_AUSENTE":
                    m4.metric("Sanções CGU (CEIS/CNEP)", "Chave pendente", "Configure em st.secrets")
                elif status_cgu == "TOKEN_INVALIDO":
                    m4.metric("Sanções CGU (CEIS/CNEP)", "Token inválido", "Verifique st.secrets")
                else:
                    m4.metric("Sanções CGU (CEIS/CNEP)", f"{total_sancoes} alerta(s)", "Consulta em tempo real")

                st.markdown("---")

                # 4. Dados Cadastrais Detalhados
                c_cad1, c_cad2 = st.columns(2)
                with c_cad1:
                    st.markdown("**📋 Dados Cadastrais & Atividade**")
                    st.write(f"- **Natureza Jurídica:** {dados_rfb.get('natureza_juridica', '-')}")
                    st.write(f"- **CNAE Principal:** {dados_rfb.get('cnae_fiscal', '')} — {dados_rfb.get('cnae_fiscal_descricao', '-')}")
                    st.write(f"- **Simples Nacional:** {'Sim' if dados_rfb.get('opcao_pelo_simples') else 'Não'} | **MEI:** {'Sim' if dados_rfb.get('opcao_pelo_mei') else 'Não'}")

                with c_cad2:
                    st.markdown("**📍 Localização & Contato**")
                    logradouro = f"{dados_rfb.get('descricao_tipo_de_logradouro', '')} {dados_rfb.get('logradouro', '')}, {dados_rfb.get('numero', 'S/N')}".strip()
                    st.write(f"- **Endereço:** {logradouro}")
                    st.write(f"- **Bairro / Cidade / UF:** {dados_rfb.get('bairro', '-')} — {dados_rfb.get('municipio', '-')}/{dados_rfb.get('uf', '-')}")
                    st.write(f"- **CEP:** {dados_rfb.get('cep', '-')} | **Telefone:** {dados_rfb.get('ddd_telefone_1', '-')}")

                st.markdown("---")

                # 5. Quadro de Sócios e Administradores (QSA)
                st.markdown("#### 👥 Quadro de Sócios e Administradores (QSA)")
                if lista_qsa:
                    df_qsa = pd.DataFrame([
                        {
                            "Nome do Sócio / Administrador": s.get("nome_socio", "-"),
                            "Qualificação": s.get("qualificacao_socio", "-"),
                            "CPF/CNPJ (Mascarado RFB)": s.get("cnpj_cpf_do_socio", "-"),
                            "Data de Entrada": s.get("data_entrada_sociedade", "-"),
                            "Faixa Etária": s.get("faixa_etaria", "-"),
                            "País": s.get("pais") or "BRASIL"
                        }
                        for s in lista_qsa
                    ])
                    st.dataframe(df_qsa, use_container_width=True, hide_index=True)
                else:
                    st.info("Nenhum sócio listado no QSA público da Receita Federal (comum em empresas individuais, órgãos públicos ou S/A de capital aberto).")

                st.markdown("---")

                # 6. Verificação de Sanções Federais (CEIS / CNEP / CEPIM)
                st.markdown("#### 🚨 Sanções e Listas Restritivas Federais (Portal da Transparência / CGU)")
                if status_cgu == "TOKEN_AUSENTE":
                    st.markdown("""
                        <div class="info-card">
                            <b>ℹ️ Chave da API do Portal da Transparência ainda não configurada.</b><br>
                            Para ativar a consulta automática em tempo real no <b>CEIS, CNEP e CEPIM</b>, cadastre sua chave gratuita em
                            <i>Settings → Secrets</i> no Streamlit Cloud com o nome <code>TRANSPARENCIA_API_KEY</code>.
                        </div>
                    """, unsafe_allow_html=True)
                elif status_cgu == "TOKEN_INVALIDO":
                    st.warning("A chave configurada em `TRANSPARENCIA_API_KEY` foi recusada pela API da CGU. Verifique se o token foi copiado sem espaços.")
                else:
                    if total_sancoes == 0:
                        st.success("✅ Nenhuma sanção ativa encontrada para este CNPJ nos cadastros federais CEIS, CNEP e CEPIM.")
                    else:
                        st.error(f"⚠️ Atenção! Foram encontrados **{total_sancoes} registro(s)** nos cadastros sancionatórios da CGU.")
                        linhas_sanc = []
                        for base_nome, lista_reg in sancoes_cgu.items():
                            for reg in lista_reg:
                                linhas_sanc.append({
                                    "Cadastro": base_nome,
                                    "Tipo de Sanção": reg.get("tipoSancao", {}).get("descricaoResumida", "Sanção Registrada") if isinstance(reg.get("tipoSancao"), dict) else str(reg.get("motivo", "-")),
                                    "Órgão Sancionador": reg.get("orgaoSancionador", {}).get("nome", "-") if isinstance(reg.get("orgaoSancionador"), dict) else "-",
                                    "Data Início": reg.get("dataInicioSancao", "-"),
                                    "Data Fim": reg.get("dataFimSancao", "-")
                                })
                        st.dataframe(pd.DataFrame(linhas_sanc), use_container_width=True, hide_index=True)

                # 7. Cruzamento com a Base de Risco Interna (Fase 1)
                st.markdown("#### 🛡️ Cruzamento Automático com a Base Interna (Raiz CNPJ — Fase 1)")
                if not match_fase1.empty:
                    st.warning(f"📌 A Raiz de CNPJ `{raiz_8}` consta na base consolidada da Fase 1 (Emendas / RFB / PGFN):")
                    st.dataframe(match_fase1, use_container_width=True, hide_index=True)
                else:
                    st.success(f"A Raiz de CNPJ `{raiz_8}` não apresenta registros na base de cruzamento da Fase 1.")

# ==============================================================================
# ABA 5 (DESTAQUE FASE 2): CONSULTA DE PRECATÓRIOS (FEDERAL, ESTADUAL E MUNICIPAL)
# ==============================================================================
with aba_prec:
    st.subheader("Inteligência de Precatórios & RPVs — Federal, Estadual e Municipal (DataJud / CNJ)")
    st.caption("Conexão direta à API Pública do Conselho Nacional de Justiça (CNJ) cobrindo os 6 TRFs (Federal) e os 27 Tribunais de Justiça (Estadual e Municipal).")

    modo_prec = st.radio(
        "Selecione o modo de consulta:",
        [
            "🔍 Consulta por Número do Processo (Padrão CNJ — Auto-detecção de Esfera)",
            "📡 Radar de Precatórios & RPVs por Esfera (Federal, Estadual e Municipal)"
        ],
        horizontal=True
    )

    st.markdown("---")

    # --- MODO 1: BUSCA DIRETA POR NÚMERO DO PROCESSO CNJ ---
    if "Número do Processo" in modo_prec:
        cp1, cp2 = st.columns([3, 1])
        with cp1:
            num_proc_input = st.text_input(
                "Número do Processo (20 dígitos — Padrão CNJ):",
                placeholder="Ex: 0001234-56.2023.8.26.0053 ou 5001234-12.2022.4.03.6100",
                key="input_cnj"
            )
        with cp2:
            st.markdown("<br>", unsafe_allow_html=True)
            btn_cnj = st.button("⚖️ Consultar Processo", type="primary", use_container_width=True)

        if btn_cnj:
            cnj_limpo = limpar_numeros(num_proc_input)
            alias_tr, nome_tr, esfera_tr = identificar_tribunal_por_cnj(cnj_limpo)

            if not alias_tr:
                st.error("Número CNJ inválido ou tribunal fora da Justiça Federal (J=4) / Estadual-Municipal (J=8). Verifique os 20 dígitos.")
            else:
                st.info(f"🏛️ **Tribunal identificado automaticamente:** {nome_tr} | **Esfera:** {esfera_tr}")
                payload_cnj = {"query": {"match": {"numeroProcesso": cnj_limpo}}}

                with st.spinner(f"Consultando o processo no DataJud ({alias_tr.upper()})..."):
                    registros, erro_dj = consultar_datajud(alias_tr, payload_cnj, TOKEN_DATAJUD)

                if erro_dj:
                    st.error(erro_dj)
                elif not registros:
                    st.warning("Processo não localizado na base pública do DataJud (pode estar sob segredo de justiça ou ainda não indexado pelo tribunal).")
                else:
                    df_proc = formatar_processos_datajud(registros, esfera_tr)
                    st.success(f"✅ {len(df_proc)} registro(s) localizado(s) no DataJud!")
                    st.dataframe(df_proc, use_container_width=True, hide_index=True)

                    # Exibe linha do tempo das últimas movimentações
                    movs_raw = registros[0].get("movimentos", [])
                    if movs_raw:
                        with st.expander("📜 Ver Histórico Recente de Movimentações (Últimas 15)"):
                            movs_ord = sorted(movs_raw, key=lambda x: str(x.get("dataHora", "")), reverse=True)[:15]
                            df_movs = pd.DataFrame([
                                {
                                    "Data/Hora": str(m.get("dataHora", ""))[:19].replace("T", " "),
                                    "Código": m.get("codigo", "-"),
                                    "Movimentação": m.get("nome", "-")
                                }
                                for m in movs_ord
                            ])
                            st.dataframe(df_movs, use_container_width=True, hide_index=True)

    # --- MODO 2: RADAR DE PRECATÓRIOS & RPVs POR ESFERA ---
    else:
        r1, r2, r3 = st.columns([1.2, 1.8, 1])

        with r1:
            esfera_sel = st.selectbox(
                "Esfera Federativa:",
                ["Federal (TRFs)", "Estadual (Tribunais de Justiça)", "Municipal (Fazenda Municipal nos TJs)"]
            )

        with r2:
            if "Federal" in esfera_sel:
                opcoes_trib = {nome: alias for _, (alias, nome) in MAPA_TRFS.items()}
                esfera_label = "Federal"
            else:
                opcoes_trib = {nome: alias for _, (alias, nome) in MAPA_TJS.items()}
                esfera_label = "Municipal (via TJ)" if "Municipal" in esfera_sel else "Estadual"

            # Define SP ou TRF3 como padrão amigável
            lista_nomes_trib = list(opcoes_trib.keys())
            idx_padrao = next((i for i, n in enumerate(lista_nomes_trib) if "TJSP" in n or "TRF 3" in n), 0)
            trib_escolhido_nome = st.selectbox("Tribunal de Origem:", lista_nomes_trib, index=idx_padrao)
            alias_escolhido = opcoes_trib[trib_escolhido_nome]

        with r3:
            qtd_resultados = st.selectbox("Qtd. de Registros:", [20, 50, 100], index=0)

        f1, f2, f3 = st.columns([1.5, 2, 1])
        with f1:
            tipos_req = st.multiselect(
                "Classe Processual (CNJ):",
                ["Precatório (1265)", "RPV - Pequeno Valor (1266)"],
                default=["Precatório (1265)", "RPV - Pequeno Valor (1266)"]
            )
        with f2:
            filtro_palavra = st.text_input(
                "Filtro opcional (Município, Vara ou Assunto):",
                placeholder="Ex: Sorocaba, Fazenda Pública, Municipal, Saúde..."
            )
        with f3:
            st.markdown("<br>", unsafe_allow_html=True)
            btn_radar = st.button("📡 Buscar Precatórios", type="primary", use_container_width=True)

        if "Municipal" in esfera_sel:
            st.caption("💡 **Nota Técnica:** Precatórios contra Prefeituras tramitam nos Tribunais de Justiça Estaduais (TJs). Use o campo de filtro acima para digitar o nome do **Município** ou da **Vara da Fazenda Pública**.")

        if btn_radar:
            codigos_classe = []
            if "Precatório (1265)" in tipos_req:
                codigos_classe.append(1265)
            if "RPV - Pequeno Valor (1266)" in tipos_req:
                codigos_classe.append(1266)

            if not codigos_classe:
                st.warning("Selecione pelo menos uma classe processual (Precatório ou RPV).")
            else:
                # Monta consulta Elasticsearch oficial do DataJud
                clausulas_must = [{"terms": {"classe.codigo": codigos_classe}}]
                if filtro_palavra.strip():
                    clausulas_must.append({
                        "multi_match": {
                            "query": filtro_palavra.strip(),
                            "fields": ["orgaoJulgador.nome", "assuntos.nome"]
                        }
                    })
                elif "Municipal" in esfera_sel:
                    # Quando esfera Municipal é selecionada sem palavra específica, prioriza órgãos municipais
                    clausulas_must.append({
                        "multi_match": {
                            "query": "Municipal",
                            "fields": ["orgaoJulgador.nome", "assuntos.nome"]
                        }
                    })

                payload_radar = {
                    "size": qtd_resultados,
                    "query": {"bool": {"must": clausulas_must}},
                    "sort": [{"dataAjuizamento": {"order": "desc"}}]
                }

                with st.spinner(f"Consultando {trib_escolhido_nome} via API DataJud (CNJ)..."):
                    registros_radar, erro_radar = consultar_datajud(alias_escolhido, payload_radar, TOKEN_DATAJUD)

                if erro_radar:
                    st.error(erro_radar)
                elif not registros_radar:
                    st.warning("Nenhum Precatório/RPV retornado com esses filtros exatos. Tente remover a palavra-chave ou testar outro Tribunal.")
                else:
                    df_radar = formatar_processos_datajud(registros_radar, esfera_label)
                    st.success(f"✅ {len(df_radar)} Precatório(s) / RPV(s) recentes carregados de **{trib_escolhido_nome}**!")
                    st.dataframe(df_radar, use_container_width=True, height=480, hide_index=True)

# ==============================================================================
# ABAS DA FASE 1 (100% PRESERVADAS)
# ==============================================================================

# --- ABA 1: PAINEL GRÁFICO INTERATIVO ---
with aba1:
    st.subheader("Distribuição de Riscos e Concentração Partidária (Fase 1)")
    g1, g2 = st.columns(2)

    with g1:
        st.markdown("**Grupos Econômicos por Tipo de Sobreposição**")
        if not df_risco.empty:
            df_chart_risco = df_risco["Parecer_Compliance"].value_counts().reset_index()
            df_chart_risco.columns = ["Classificação", "Quantidade"]
            fig1 = px.bar(
                df_chart_risco, x="Quantidade", y="Classificação", orientation="h",
                text="Quantidade", color="Classificação",
                color_discrete_sequence=["#7C3AED", "#5B21B6", "#94A3B8", "#C4B5FD", "#DDD6FE"]
            )
            fig1.update_traces(textposition="outside")
            fig1.update_layout(
                showlegend=False, plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF",
                font_color="#0F172A", yaxis_title="", xaxis_title="Total de Grupos (Raiz CNPJ)",
                xaxis=dict(gridcolor="#F1F5F9"), height=370, margin=dict(l=10, r=40, t=20, b=20)
            )
            st.plotly_chart(fig1, use_container_width=True)
        else:
            st.warning("Base de risco não carregada.")

    with g2:
        st.markdown("**Top 10 Partidos no Ranking Individual (2024–2025)**")
        if not df_tab_b.empty and "Partido_UF" in df_tab_b.columns:
            partidos = df_tab_b["Partido_UF"].apply(lambda x: str(x).split("/")[0].strip())
            df_chart_part = partidos.value_counts().head(10).reset_index()
            df_chart_part.columns = ["Partido", "Ocorrências"]
            fig2 = px.bar(
                df_chart_part, x="Partido", y="Ocorrências", text="Ocorrências",
                color_discrete_sequence=["#7C3AED"]
            )
            fig2.update_traces(textposition="outside")
            fig2.update_layout(
                plot_bgcolor="#FFFFFF", paper_bgcolor="#FFFFFF", font_color="#0F172A",
                xaxis_title="Partido Político", yaxis_title="Qtd. no Top 50",
                yaxis=dict(gridcolor="#F1F5F9"), height=370, margin=dict(l=10, r=20, t=20, b=20)
            )
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.warning("Base partidária não carregada.")

# --- ABA 2: CRUZAMENTO & RISK SCORING ---
with aba2:
    st.subheader("Motor de Entity Resolution & Risk Scoring (0 a 100)")
    st.caption("Cruzamento integral por Raiz de CNPJ (8 primeiros dígitos) entre Emendas, Renúncias Fiscais (RFB) e Dívida Ativa (PGFN).")

    if not df_risco.empty:
        c1, c2, c3 = st.columns([2, 2, 1])
        with c1:
            termo_busca = st.text_input("🔍 Pesquisar Empresa ou Raiz CNPJ:", placeholder="Ex: VALE, RAIZEN, 33592510...")
        with c2:
            lista_parecer = ["Todos"] + list(df_risco["Parecer_Compliance"].unique())
            parecer_sel = st.selectbox("Filtrar por Parecer:", lista_parecer)
        with c3:
            st.markdown("<br>", unsafe_allow_html=True)
            filtro_emenda = st.checkbox("Apenas c/ Emendas", value=False)

        df_view = df_risco.copy()
        if termo_busca:
            df_view = df_view[
                df_view["Grupo_Economico_Favorecido"].str.contains(termo_busca, case=False, na=False) |
                df_view["Raiz_CNPJ"].str.contains(termo_busca, case=False, na=False)
            ]
        if parecer_sel != "Todos":
            df_view = df_view[df_view["Parecer_Compliance"] == parecer_sel]
        if filtro_emenda:
            df_view = df_view[(df_view["Emenda_2024"] == "SIM") | (df_view["Emenda_2025"] == "SIM")]

        st.markdown(f"**Registros encontrados:** `{len(df_view):,}`")
        st.dataframe(df_view, use_container_width=True, height=480)
    else:
        st.warning("Nenhum dado de cruzamento encontrado.")

# --- ABA 3: TOP 50 EMENDAS ---
with aba3:
    st.subheader("Auditoria Comparativa: Emendas Pagas (2024 vs. 2025)")
    escolha_tabela = st.radio(
        "Escolha a visualização:",
        [
            "👤 Tabela B: Top 50 Parlamentares Individuais (Deputados e Senadores)",
            "🏛️ Tabela A: Top 50 Emendas Coletivas (Bancadas, Comissões e Relatoria)"
        ],
        horizontal=True
    )
    st.markdown("---")

    if "Tabela B" in escolha_tabela:
        if not df_tab_b.empty:
            fb1, fb2 = st.columns([2, 1])
            with fb1:
                busca_b = st.text_input("🔍 Buscar Parlamentar, Partido ou Favorecido:", placeholder="Ex: MDB, PL, EDUARDO BRAGA, FUNDO...")
            with fb2:
                st.markdown("<br>", unsafe_allow_html=True)
                rec_b = st.checkbox("Somente Recorrentes (2024 e 2025)", key="chk_b")

            view_b = df_tab_b.copy()
            if busca_b:
                view_b = view_b[
                    view_b["Parlamentar_Autor"].str.contains(busca_b, case=False, na=False) |
                    view_b["Partido_UF"].str.contains(busca_b, case=False, na=False) |
                    view_b["Favorecido_Recebedor"].str.contains(busca_b, case=False, na=False)
                ]
            if rec_b:
                view_b = view_b[view_b["Repetiu_2024_e_2025"] == "SIM"]

            st.dataframe(view_b, use_container_width=True, height=500)
        else:
            st.warning("Tabela B não encontrada.")
    else:
        if not df_tab_a.empty:
            rec_a = st.checkbox("Somente Recorrentes (2024 e 2025)", key="chk_a")
            view_a = df_tab_a[df_tab_a["Repetiu_2024_e_2025"] == "SIM"] if rec_a else df_tab_a
            st.dataframe(view_a, use_container_width=True, height=500)
        else:
            st.warning("Tabela A não encontrada.")
