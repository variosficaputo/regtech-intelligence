# ==============================================================================
# APLICAÇÃO WEB: REGTECH INTELLIGENCE HUB (V1.5 - FORMATAÇÃO MONETÁRIA BRL)
# Paleta: Branco Neutro (#FFFFFF) + Roxo Corporativo (#7C3AED / #5B21B6)
# ==============================================================================

import streamlit as st
import pandas as pd
import plotly.express as px
import os

# ------------------------------------------------------------------------------
# 1. CONFIGURAÇÃO DA PÁGINA E CSS REFINADO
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
    </style>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------------------
# 2. FUNÇÕES DE FORMATAÇÃO BRL, BUSCA DE ARQUIVOS E LÓGICA DE RISCO
# ------------------------------------------------------------------------------
def formatar_brl(valor):
    """Converte valores numéricos para o padrão monetário brasileiro (R$ 1.234,56)."""
    if pd.isna(valor):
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
    """Identifica todas as colunas financeiras do DataFrame e formata em R$."""
    if df.empty:
        return df
    df_mod = df.copy()
    palavras_chave_moeda = ["VALOR", "R$", "DIVIDA", "DÍVIDA", "ISENCAO", "ISENÇÃO", "PAGO", "CONSOLIDADO", "RENUNCIA", "RENÚNCIA"]
    
    for col in df_mod.columns:
        col_upper = str(col).upper()
        if any(k in col_upper for k in palavras_chave_moeda) and "SCORE" not in col_upper and "QTD" not in col_upper:
            amostra = df_mod[col].dropna().astype(str).head(5).str.upper().tolist()
            if not any(x in ["SIM", "NÃO", "NAO"] for x in amostra):
                df_mod[col] = df_mod[col].apply(formatar_brl)
    return df_mod

def localizar_caminho(nome_arquivo):
    if os.path.exists(nome_arquivo):
        return nome_arquivo
    caminho_subpasta = os.path.join("dados_portal", nome_arquivo)
    if os.path.exists(caminho_subpasta):
        return caminho_subpasta
    return None

def recalcular_parecer_exato(row):
    """Verifica exatamente quantas bases distintas apontam ocorrência."""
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
# 3. CABEÇALHO PRINCIPAL E BARRA LATERAL MINIMALISTA
# ------------------------------------------------------------------------------
st.markdown("""
    <div class="hero-banner">
        <span class="hero-badge">Compliance & Public Data Analytics</span>
        <p class="hero-title">🛡️ Regtech Intelligence Hub</p>
        <p class="hero-subtitle">Entity Resolution por Raiz de CNPJ • Risk Scoring (0–100) • Auditoria de Recursos Públicos (2024–2025)</p>
    </div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### ⚙️ Painel de Controle")
    st.caption("FONTES INTEGRADAS NA BASE")
    
    st.markdown('<div class="source-item">✓ Portal da Transparência (2024–2025)</div>', unsafe_allow_html=True)
    st.markdown('<div class="source-item">✓ Dívida Ativa da União (PGFN)</div>', unsafe_allow_html=True)
    st.markdown('<div class="source-item">✓ Renúncias Fiscais (Receita Federal)</div>', unsafe_allow_html=True)
    st.markdown('<div class="source-item">✓ APIs Câmara dos Deputados & Senado</div>', unsafe_allow_html=True)
    
    st.markdown("---")
    st.markdown("**Próximas Atualizações (Roadmap):**")
    st.caption("• Conexão direta com APIs públicas gratuitas\n• Upload de arquivos em lote\n• Exportação de Dossiê PDF")
    st.markdown("---")
    st.caption("Desenvolvido por **Ericc Guimarães Ribeiro**\nRegTech & Financial Crime Analytics")

# ------------------------------------------------------------------------------
# 4. CARTÕES DE INDICADORES PRINCIPAIS (KPIs)
# ------------------------------------------------------------------------------
k1, k2, k3, k4 = st.columns(4)

total_grupos    = len(df_risco) if not df_risco.empty else 0
alertas_altos   = len(df_risco[df_risco["Parecer_Compliance"].str.startswith(("CRÍTICO", "ALTO"))]) if not df_risco.empty else 0
recorrentes_ind = int((df_tab_b["Repetiu_2024_e_2025"] == "SIM").sum()) if not df_tab_b.empty else 0
recorrentes_col = int((df_tab_a["Repetiu_2024_e_2025"] == "SIM").sum()) if not df_tab_a.empty else 0

k1.metric("Grupos Econômicos Mapeados", f"{total_grupos:,}", "Raiz CNPJ (8 dígitos)")
k2.metric("Alertas Alto / Crítico (2 ou 3 Bases)", f"{alertas_altos:,}", "Sobreposição Real")
k3.metric("Top 50 Parlamentares Recorrentes", f"{recorrentes_ind} / 50", "Pagos em 2024 e 2025")
k4.metric("Top 50 Bancadas Recorrentes", f"{recorrentes_col} / 50", "Pagos em 2024 e 2025")

st.markdown("<br>", unsafe_allow_html=True)

# ------------------------------------------------------------------------------
# 5. ABAS INTERATIVAS DO PORTAL
# ------------------------------------------------------------------------------
aba1, aba2, aba3 = st.tabs([
    "📊 Visão Analítica & Gráficos",
    "🚨 Cruzamento & Risk Scoring (0–100)",
    "🏛️ Auditoria Top 50 Emendas (2024 vs. 2025)"
])

# --- ABA 1: PAINEL GRÁFICO INTERATIVO ---
with aba1:
    st.subheader("Distribuição de Riscos e Concentração Partidária")
    g1, g2 = st.columns(2)
    
    with g1:
        st.markdown("**Grupos Econômicos por Tipo de Sobreposição**")
        if not df_risco.empty:
            df_chart_risco = df_risco["Parecer_Compliance"].value_counts().reset_index()
            df_chart_risco.columns = ["Classificação", "Quantidade"]
            fig1 = px.bar(
                df_chart_risco,
                x="Quantidade",
                y="Classificação",
                orientation="h",
                text="Quantidade",
                color="Classificação",
                color_discrete_sequence=["#7C3AED", "#5B21B6", "#94A3B8", "#C4B5FD", "#DDD6FE"]
            )
            fig1.update_traces(textposition="outside")
            fig1.update_layout(
                showlegend=False,
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                font_color="#0F172A",
                yaxis_title="",
                xaxis_title="Total de Grupos (Raiz CNPJ)",
                xaxis=dict(gridcolor="#F1F5F9"),
                height=370,
                margin=dict(l=10, r=40, t=20, b=20)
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
                df_chart_part,
                x="Partido",
                y="Ocorrências",
                text="Ocorrências",
                color_discrete_sequence=["#7C3AED"]
            )
            fig2.update_traces(textposition="outside")
            fig2.update_layout(
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                font_color="#0F172A",
                xaxis_title="Partido Político",
                yaxis_title="Qtd. no Top 50",
                yaxis=dict(gridcolor="#F1F5F9"),
                height=370,
                margin=dict(l=10, r=20, t=20, b=20)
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

# --- ABA 3: TOP 50 EMENDAS (TABELA A vs TABELA B) ---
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
