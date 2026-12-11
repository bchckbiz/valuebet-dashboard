import streamlit as st
import pandas as pd
import numpy as np
import urllib.request
import json
from io import StringIO
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# --- KONFIGURACJA STRONY ---
st.set_page_config(page_title="ValueBet Bot Dashboard", page_icon="📈", layout="wide")
st.title("📈 ValueBet Bot - Analityka & Typy (v2.4)")

# --- OPIS PROJEKTU (MISJA, METODOLOGIA, ROADMAPA) ---
st.markdown(
    "Zautomatyzowany silnik analityczny oparty na matematyce (**Dixon-Coles + xG + Time Decay**), "
    "który wyszukuje rynkowe nieefektywności (*Value Bets*) w topowych ligach europejskich. "
    "**Pełna transparentność** — każdy typ jest zapisywany przed meczem i rozliczany automatycznie."
)

with st.expander("ℹ️ O projekcie: Misja, Metodologia i Plan Rozwoju", expanded=False):
    col_m1, col_m2, col_m3 = st.columns(3)

    with col_m1:
        st.markdown("### 🎯 Nasza Misja")
        st.markdown(
            "Koniec z „typowaniem na czuja” i kasowaniem przegranych kuponów. "
            "Budujemy w pełni jawny, oparty na danych system, w którym każda predykcja trafia do "
            "archiwum przed pierwszym gwizdkiem. Jakość modelu weryfikujemy nie tylko przez **Yield**, "
            "ale przede wszystkim przez **CLV (Closing Line Value)** — jedyny obiektywny dowód na to, "
            "że algorytm regularnie bije rynek."
        )

    with col_m2:
        st.markdown("### ⚙️ Jak działa silnik (v2.4)")
        st.markdown(
            "- **Dane:** Łączy rzeczywiste wyniki z **Expected Goals (xG)** oraz wagą czasową (**Time Decay**).\n"
            "- **Model:** Wylicza realne prawdopodobieństwa zmodyfikowanym rozkładem **Dixona-Colesa** "
            "z korektą o potwierdzone osłabienia kadrowe.\n"
            "- **Selekcja:** Porównuje model z kursami rynkowymi i wybiera wyłącznie zakłady z dodatnią "
            "wartością oczekiwaną (**EV**), z wliczonym polskim podatkiem 12%."
        )

    with col_m3:
        st.markdown("### 🗺️ Plan Rozwoju")
        st.markdown(
            "- **Etap 1 (Gotowe):** Pełna automatyzacja dla Anglii, Hiszpanii i Włoch + live dashboard z CLV.\n"
            "- **Etap 2 (W trakcie):** Tryb *Shadow* dla Niemiec (D1) i Francji (F1) oraz moduł **Player Props** (statystyki zawodników i korekta kontuzji).\n"
            "- **Etap 3 (Wkrótce):** Rozszerzenie o kolejne rynki, alerty w czasie rzeczywistym i start strefy dla subskrybentów."
        )

    st.caption(
        "⚠️ *Nota: Projekt ma charakter analityczno-badawczy i nie stanowi porady inwestycyjnej. "
        "Zakłady bukmacherskie wiążą się z ryzykiem utraty kapitału — graj odpowiedzialnie (18+).*"
    )

st.markdown("---")

# --- KONFIGURACJA REPOZYTORIÓW GITHUB ---
REPO_OWNER = "bchckbiz"
REPO_NAME = "valuebet-bot"
REPO_BRANCH = "main"
V24_START_DATE = "2026-12-04"

PLAYERS_REPO_NAME = "valuebet-players"
PLAYERS_REPO_BRANCH = "main"

# --- PANEL BOCZNY (FILTRY) ---
st.sidebar.header("⚙️ Filtry Analityczne")

engine_filter = st.sidebar.radio(
    "Wersja silnika modelu",
    options=[
        "Wszystkie kolejki (v1.0–v2.4)",
        "Tylko silnik v2.4 (z xG, od 2026-12-04)"
    ],
    index=0,
    help="Przełącza widok między pełnym archiwum historycznym a wyłącznie najnowszą generacją modelu v2.4 (xG + Time Decay)."
)

min_ev_pct = st.sidebar.slider(
    "Minimalny próg EV (%)",
    min_value=0.0,
    max_value=20.0,
    value=5.0,
    step=0.5,
    help="Filtruje wykresy, statystyki i tabele typów meczowych według minimalnej przewagi EV."
)
min_ev = min_ev_pct / 100.0

st.sidebar.markdown("---")
st.sidebar.caption("Pełna automatyzacja: dashboard sam wykrywa nowe pliki CSV w obu repozytoriach (cache 30 min).")

# --- AUTOMATYCZNE POBIERANIE DANYCH PRZEZ GITHUB API ---
def _get_gh_headers(token_key="github_token"):
    headers = {
        'User-Agent': 'Mozilla/5.0',
        'Accept': 'application/vnd.github.v3+json'
    }
    token = st.secrets.get(token_key) or st.secrets.get("github_token")
    if token:
        headers['Authorization'] = f"token {token}"
    return headers


@st.cache_data(ttl=1800)
def load_all_from_github(owner, repo, branch):
    headers = _get_gh_headers("github_token")
    api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/?ref={branch}"

    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as response:
            files = json.loads(response.read().decode('utf-8'))
    except Exception as e:
        st.error(f"Nie udało się połączyć z GitHub API ({repo}): {e}")
        return pd.DataFrame(), []

    csv_files = sorted([
        f['name'] for f in files
        if f.get('type') == 'file'
        and f['name'].startswith('prognozy_kolejka_')
        and f['name'].endswith('.csv')
    ])

    df_list = []
    for filename in csv_files:
        raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{filename}"
        try:
            req_csv = urllib.request.Request(raw_url, headers=headers)
            with urllib.request.urlopen(req_csv, timeout=10) as resp_csv:
                csv_data = resp_csv.read().decode('utf-8')
                df = pd.read_csv(StringIO(csv_data), sep=';', decimal=',')
                data_kol = filename.replace('prognozy_kolejka_', '').replace('.csv', '')
                df['Kolejka'] = data_kol
                df_list.append(df)
        except Exception as e:
            st.warning(f"Pominięto plik {filename} (błąd odczytu: {e})")

    if df_list:
        return pd.concat(df_list, ignore_index=True), csv_files
    return pd.DataFrame(), csv_files


@st.cache_data(ttl=1800)
def load_players_data_from_github(owner, repo, branch):
    headers = _get_gh_headers("players_github_token")
    api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/?ref={branch}"

    df_player_preds = pd.DataFrame()
    df_squad_impact = pd.DataFrame()
    player_files = []

    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as response:
            files = json.loads(response.read().decode('utf-8'))

        player_files = sorted([
            f['name'] for f in files
            if f.get('type') == 'file'
            and f['name'].startswith('prognozy_zawodnicy_')
            and f['name'].endswith('.csv')
        ])

        p_list = []
        for filename in player_files:
            raw_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{filename}"
            try:
                req_csv = urllib.request.Request(raw_url, headers=headers)
                with urllib.request.urlopen(req_csv, timeout=10) as resp_csv:
                    csv_data = resp_csv.read().decode('utf-8')
                    if len(csv_data.strip()) > 5:
                        df_p = pd.read_csv(StringIO(csv_data), sep=';', decimal=',')
                        df_p['Plik_Dnia'] = filename.replace('prognozy_zawodnicy_', '').replace('.csv', '')
                        p_list.append(df_p)
            except Exception:
                pass

        if p_list:
            df_player_preds = pd.concat(p_list, ignore_index=True)
    except Exception:
        pass

    # Pobranie raportu osłabień kadrowych data/team_squad_impact.csv
    impact_url = f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/data/team_squad_impact.csv"
    try:
        req_imp = urllib.request.Request(impact_url, headers=headers)
        with urllib.request.urlopen(req_imp, timeout=10) as resp_imp:
            imp_text = resp_imp.read().decode('utf-8')
            if len(imp_text.strip()) > 5:
                df_squad_impact = pd.read_csv(StringIO(imp_text), sep=';', decimal=',')
    except Exception:
        pass

    return df_player_preds, df_squad_impact, player_files


df_all, loaded_files = load_all_from_github(REPO_OWNER, REPO_NAME, REPO_BRANCH)
df_players_all, df_impact_all, loaded_player_files = load_players_data_from_github(
    REPO_OWNER, PLAYERS_REPO_NAME, PLAYERS_REPO_BRANCH
)

if loaded_files:
    st.sidebar.success(f"Mecze: załadowano {len(loaded_files)} kolejek")
if loaded_player_files or not df_impact_all.empty:
    st.sidebar.info(f"Zawodnicy: {len(loaded_player_files)} dni prognoz | {len(df_impact_all)} drużyn w raporcie")

# --- FUNKCJE POMOCNICZE ---
def get_kurs(row):
    klucz = 'Kurs_' + str(row['Zalecany_Typ']).replace(' ', '')
    if klucz in row.index and pd.notna(row[klucz]):
        try:
            val = float(row[klucz])
            return val if val > 1.0 else 0.0
        except Exception:
            return 0.0
    return 0.0


def format_wynik(row):
    if 'Gole_Dom' in row.index and 'Gole_Wyjazd' in row.index:
        if pd.notna(row['Gole_Dom']) and pd.notna(row['Gole_Wyjazd']):
            try:
                return f"{int(float(row['Gole_Dom']))}:{int(float(row['Gole_Wyjazd']))}"
            except Exception:
                return "-"
    return "-"


def map_rynek(typ):
    t = str(typ).strip()
    if t == 'Over 2.5':
        return 'Over 2.5'
    elif t == 'Under 2.5':
        return 'Under 2.5'
    elif t in ['1', 'X', '2']:
        return '1X2'
    return t


def build_market_comparison_chart(df_settled_priced):
    df_m = df_settled_priced.copy()
    df_m['Rynek'] = df_m['Zalecany_Typ'].apply(map_rynek)
    df_m['CLV_Num'] = pd.to_numeric(df_m['CLV'], errors='coerce') if 'CLV' in df_m.columns else np.nan

    markets_order = ['Over 2.5', 'Under 2.5', '1X2']
    rows = []
    for m in markets_order:
        sub = df_m[df_m['Rynek'] == m]
        n = len(sub)
        if n > 0:
            wins = (sub['Rozliczenie_Kuponu'] == '✅ WYGRANA').sum()
            wr = wins / n * 100.0
            zysk_netto = sub['Zysk_Netto_12%'].sum()
            zysk_brutto = sub['Zysk_Brutto'].sum()
            clv_valid = sub['CLV_Num'].dropna()
            avg_clv = clv_valid.mean() * 100.0 if not clv_valid.empty else 0.0
        else:
            wins, wr, zysk_netto, zysk_brutto, avg_clv = 0, 0.0, 0.0, 0.0, 0.0

        rows.append({
            'Rynek': m,
            'Liczba': n,
            'Wygrane': wins,
            'Skutecznosc': wr,
            'Zysk_Netto': zysk_netto,
            'Zysk_Brutto': zysk_brutto,
            'Avg_CLV': avg_clv
        })

    summary_df = pd.DataFrame(rows)

    fig = make_subplots(
        rows=1,
        cols=2,
        subplot_titles=("Zysk Netto 12% wg Rynku (j)", "Średnie CLV wg Rynku (%)"),
        horizontal_spacing=0.12
    )

    colors_zysk = ['#27ae60' if val >= 0 else '#e74c3c' for val in summary_df['Zysk_Netto']]
    colors_clv = ['#2980b9' if val >= 0 else '#e67e22' for val in summary_df['Avg_CLV']]

    fig.add_trace(
        go.Bar(
            x=summary_df['Rynek'],
            y=summary_df['Zysk_Netto'],
            marker_color=colors_zysk,
            text=[f"{v:+.2f} j" if n > 0 else "0.00 j" for v, n in zip(summary_df['Zysk_Netto'], summary_df['Liczba'])],
            textposition='outside',
            customdata=np.stack([summary_df['Liczba'], summary_df['Skutecznosc'], summary_df['Zysk_Brutto']], axis=-1),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Zysk Netto (12%): %{y:+.2f} j<br>"
                "Zysk Brutto: %{customdata[2]:+.2f} j<br>"
                "Skuteczność: %{customdata[1]:.1f}% (n=%{customdata[0]})<extra></extra>"
            ),
            name="Zysk Netto (j)",
            showlegend=False
        ),
        row=1, col=1
    )

    fig.add_trace(
        go.Bar(
            x=summary_df['Rynek'],
            y=summary_df['Avg_CLV'],
            marker_color=colors_clv,
            text=[f"{v:+.2f}%" if n > 0 else "0.00%" for v, n in zip(summary_df['Avg_CLV'], summary_df['Liczba'])],
            textposition='outside',
            customdata=np.stack([summary_df['Liczba'], summary_df['Skutecznosc']], axis=-1),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Średnie CLV: %{y:+.2f}%<br>"
                "Liczba typów: %{customdata[0]} (trafione %{customdata[1]:.1f}%)<extra></extra>"
            ),
            name="Średnie CLV (%)",
            showlegend=False
        ),
        row=1, col=2
    )

    fig.add_hline(y=0, line_width=1, line_dash="dash", line_color="gray", row=1, col=1)
    fig.add_hline(y=0, line_width=1, line_dash="dash", line_color="gray", row=1, col=2)

    max_z = max(summary_df['Zysk_Netto'].max(), 0.5)
    min_z = min(summary_df['Zysk_Netto'].min(), 0.0)
    pad_z = max((max_z - min_z) * 0.22, 0.5)
    fig.update_yaxes(
        title_text="Zysk Netto (j)",
        range=[min_z - pad_z if min_z < 0 else 0, max_z + pad_z],
        row=1, col=1
    )

    max_c = max(summary_df['Avg_CLV'].max(), 1.0)
    min_c = min(summary_df['Avg_CLV'].min(), 0.0)
    pad_c = max((max_c - min_c) * 0.22, 1.0)
    fig.update_yaxes(
        title_text="Średnie CLV (%)",
        range=[min_c - pad_c if min_c < 0 else 0, max_c + pad_c],
        row=1, col=2
    )

    fig.update_layout(
        height=400,
        margin=dict(t=50, b=30, l=40, r=20)
    )
    return fig


def render_dashboard_tab(df_subset, label_prefix, is_v24_only):
    if df_subset.empty:
        st.info(f"Brak typów dla widoku '{label_prefix}' przy wybranym progu EV >= {min_ev_pct:.1f}%.")
        return

    df_sub = df_subset.copy()
    df_sub['Kurs_Num'] = df_sub.apply(get_kurs, axis=1)

    def calc_netto(row):
        kurs = row['Kurs_Num']
        if kurs <= 1.0:
            return np.nan
        if row['Rozliczenie_Kuponu'] == '✅ WYGRANA':
            return kurs * 0.88 - 1.0
        elif row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA':
            return -1.0
        return np.nan

    def calc_brutto(row):
        kurs = row['Kurs_Num']
        if kurs <= 1.0:
            return np.nan
        if row['Rozliczenie_Kuponu'] == '✅ WYGRANA':
            return kurs - 1.0
        elif row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA':
            return -1.0
        return np.nan

    df_sub['Zysk_Netto_12%'] = df_sub.apply(calc_netto, axis=1)
    df_sub['Zysk_Brutto'] = df_sub.apply(calc_brutto, axis=1)

    df_settled = df_sub[df_sub['Rozliczenie_Kuponu'].isin(['✅ WYGRANA', '❌ PRZEGRANA'])].copy()
    df_settled_priced = df_settled[df_settled['Kurs_Num'] > 1.0].copy()

    # --- KARTY ZE WSKAŹNIKAMI (KPI) ---
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric(label="Łącznie Typów", value=len(df_sub))
    with col2:
        trafione = len(df_settled[df_settled['Rozliczenie_Kuponu'] == '✅ WYGRANA'])
        rozliczone = len(df_settled)
        skutecznosc = (trafione / rozliczone * 100) if rozliczone > 0 else 0.0
        st.metric(label="Skuteczność", value=f"{skutecznosc:.1f}%", delta=f"{trafione}/{rozliczone} rozl.")
    with col3:
        zysk_netto = df_settled_priced['Zysk_Netto_12%'].sum() if not df_settled_priced.empty else 0.0
        rozl_z_kursem = len(df_settled_priced)
        yield_netto = (zysk_netto / rozl_z_kursem * 100) if rozl_z_kursem > 0 else 0.0
        st.metric(label="Zysk Netto (12%)", value=f"{zysk_netto:+.2f} j", delta=f"Yield {yield_netto:+.1f}%")
    with col4:
        valid_odds = df_sub[df_sub['Kurs_Num'] > 1.0]['Kurs_Num']
        sredni_kurs = valid_odds.mean() if not valid_odds.empty else 0.0
        st.metric(label="Średni Kurs", value=f"{sredni_kurs:.2f}")
    with col5:
        if 'CLV' in df_sub.columns:
            clv_series = pd.to_numeric(df_sub['CLV'], errors='coerce').dropna()
            if not clv_series.empty:
                avg_clv = clv_series.mean() * 100
                st.metric(label="Średnie CLV", value=f"{avg_clv:+.2f}%", delta=f"n={len(clv_series)}")
            else:
                st.metric(label="Średnie CLV", value="Brak danych")
        else:
            st.metric(label="Średnie CLV", value="Brak danych")

    st.markdown("---")

    # --- WYKRESY (Plotly) ---
    if not df_settled_priced.empty:
        if is_v24_only:
            st.success(
                "🚀 **Aktywny filtr: Silnik v2.4 (od 2026-12-04)** — wyświetlasz wyłącznie wyniki generacji modelu "
                "opartej na danych **xG**, wadze czasowej **Time Decay** oraz zaostrzonym progu **EV >= 5%**."
            )
        else:
            st.info(
                "ℹ️ **Ewolucja modelu i kontekst wykresów:** Pierwsze kolejki w archiwum (wrzesień–listopad) pochodzą ze starszych "
                "wersji silnika (**v1.0–v2.3**), które działały bez danych **xG** i nadreprezentowały rynek `Under 2.5`. "
                "Od kolejki **2026-12-04** pracuje obecny silnik **v2.4** (xG + Time Decay + filtr `MIN_EV = 5%`) — "
                "możesz odfiltrować jego wyniki w panelu bocznym."
            )

        zysk_kolejka = df_settled_priced.groupby('Kolejka')[['Zysk_Brutto', 'Zysk_Netto_12%']].sum().reset_index()
        zysk_kolejka = zysk_kolejka.sort_values('Kolejka')
        zysk_kolejka['Zysk_Skumulowany_Netto'] = zysk_kolejka['Zysk_Netto_12%'].cumsum()

        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Krzywa Kapitału (Netto 12%)")
            fig_equity = px.line(
                zysk_kolejka, x="Kolejka", y="Zysk_Skumulowany_Netto", markers=True,
                title="Skumulowany Zysk (j)", labels={"Zysk_Skumulowany_Netto": "Zysk (j)"}
            )
            fig_equity.update_traces(line_color='#27ae60')
            st.plotly_chart(fig_equity, use_container_width=True)

        with c2:
            st.subheader("Zysk z podziałem na Ligi")
            zysk_liga = df_settled_priced.groupby('Liga')['Zysk_Netto_12%'].sum().reset_index()
            fig_liga = px.bar(
                zysk_liga, x="Liga", y="Zysk_Netto_12%", color="Liga",
                title="Profit Netto na Ligę (j)", text_auto='.2f'
            )
            st.plotly_chart(fig_liga, use_container_width=True)

        st.subheader("📊 Porównanie Rynków: Zysk Netto (12%) vs Średnie CLV (Over 2.5, Under 2.5, 1X2)")
        fig_markets = build_market_comparison_chart(df_settled_priced)
        st.plotly_chart(fig_markets, use_container_width=True)
    else:
        st.info("Brak rozliczonych typów z zapisanym kursem do wygenerowania wykresów.")

    st.markdown("---")

    # --- TABELA 1: TYPY NA BIEŻĄCĄ KOLEJKĘ (OCZEKUJĄCE) ---
    st.subheader("🗓️ Typy na Bieżącą Kolejkę (Oczekujące)")
    df_oczekujace = df_sub[df_sub['Status'] == 'Oczekuje'].copy()

    if not df_oczekujace.empty:
        if 'Data_Meczu' in df_oczekujace.columns:
            df_oczekujace['Data_Wyswietlana'] = df_oczekujace['Data_Meczu'].fillna(df_oczekujace['Kolejka'])
        else:
            df_oczekujace['Data_Wyswietlana'] = df_oczekujace['Kolejka']

        df_display = df_oczekujace[['Data_Wyswietlana', 'Liga', 'Mecz', 'Zalecany_Typ', 'Przewaga_EV']].copy()
        kursy, szanse, buki = [], [], []
        for _, row in df_oczekujace.iterrows():
            typ = str(row['Zalecany_Typ'])
            kursy.append(f"{row['Kurs_Num']:.2f}" if row['Kurs_Num'] > 1.0 else "-")

            klucz_szansa = 'Szansa_' + typ.replace(' ', '')
            if klucz_szansa in row.index and pd.notna(row[klucz_szansa]):
                szanse.append(f"{float(row[klucz_szansa]) * 100:.1f}%")
            else:
                szanse.append("Brak")

            klucz_buk = 'Buk_' + typ.replace(' ', '')
            buki.append(row[klucz_buk] if klucz_buk in row.index and pd.notna(row[klucz_buk]) else "-")

        df_display['Kurs'] = kursy
        df_display['Bukmacher'] = buki
        df_display['Szansa Modelu'] = szanse
        df_display['EV'] = df_display['Przewaga_EV'].apply(lambda ev: f"+{ev*100:.2f}%" if pd.notna(ev) else "")

        df_display = df_display[['Data_Wyswietlana', 'Liga', 'Mecz', 'Zalecany_Typ', 'Kurs', 'Bukmacher', 'Szansa Modelu', 'EV']]
        df_display.columns = ['Data meczu', 'Liga', 'Spotkanie', 'Nasz Typ', 'Kurs', 'Bukmacher', 'Szansa', 'Value (EV)']
        st.dataframe(df_display, use_container_width=True, hide_index=True)
    else:
        st.info("Brak oczekujących typów spełniających wybrany próg EV.")

    st.markdown("---")

    # --- TABELA 2: HISTORYCZNE TYPY I WYNIKI (ROZLICZONE) ---
    st.subheader("📜 Archiwum i Historia Rozliczonych Typów")
    st.caption(
        "Pełny, nieedytowany rejestr wszystkich rozliczonych predykcji — od pierwszych testów silnika (v1.0–v2.3) "
        "po najnowsze kolejki na modelu v2.4 (sortowanie od najnowszych)."
    )

    if not df_settled.empty:
        df_hist = df_settled.sort_values(by=['Kolejka'], ascending=False).copy()

        if 'Data_Meczu' in df_hist.columns:
            df_hist['Data_Wyswietlana'] = df_hist['Data_Meczu'].fillna(df_hist['Kolejka'])
        else:
            df_hist['Data_Wyswietlana'] = df_hist['Kolejka']

        kursy_h, buki_h, wyniki_h, clv_h, bilans_h = [], [], [], [], []
        for _, row in df_hist.iterrows():
            typ = str(row['Zalecany_Typ'])
            kurs_val = row['Kurs_Num']
            kursy_h.append(f"{kurs_val:.2f}" if kurs_val > 1.0 else "-")

            klucz_buk = 'Buk_' + typ.replace(' ', '')
            buki_h.append(row[klucz_buk] if klucz_buk in row.index and pd.notna(row[klucz_buk]) else "-")

            wyniki_h.append(format_wynik(row))

            if 'CLV' in row.index and pd.notna(row['CLV']):
                try:
                    clv_val = float(row['CLV'])
                    clv_h.append(f"{clv_val * 100:+.2f}%")
                except Exception:
                    clv_h.append("-")
            else:
                clv_h.append("-")

            if kurs_val > 1.0 and pd.notna(row['Zysk_Netto_12%']):
                bilans_h.append(f"{row['Zysk_Netto_12%']:+.2f} j")
            else:
                bilans_h.append("-")

        df_hist_display = pd.DataFrame({
            'Data / Kolejka': df_hist['Data_Wyswietlana'],
            'Liga': df_hist['Liga'],
            'Spotkanie': df_hist['Mecz'],
            'Wynik': wyniki_h,
            'Nasz Typ': df_hist['Zalecany_Typ'],
            'Kurs': kursy_h,
            'Bukmacher': buki_h,
            'Value (EV)': df_hist['Przewaga_EV'].apply(lambda ev: f"+{ev*100:.2f}%" if pd.notna(ev) else "-"),
            'CLV': clv_h,
            'Rozliczenie': df_hist['Rozliczenie_Kuponu'],
            'Bilans (12%)': bilans_h
        })

        st.dataframe(df_hist_display, use_container_width=True, hide_index=True)
    else:
        st.info("Brak rozliczonych typów historycznych spełniających wybrany próg EV.")


def render_players_and_injuries_tab(df_players: pd.DataFrame, df_impact: pd.DataFrame):
    st.caption(
        "Moduł Player Props & Symbiozy Kadrowej (`valuebet-players`): wyceny na potwierdzonych składach wyjściowych "
        "(okno T-65m → T-10m) oraz raport kontuzji korygujący parametry λ w głównym silniku meczowym."
    )

    # --- KPI MODUŁU ZAWODNIKÓW ---
    p_total = len(df_players) if not df_players.empty else 0
    p_settled = df_players[df_players['Status'] == 'Rozegrany'].copy() if (not df_players.empty and 'Status' in df_players.columns) else pd.DataFrame()
    p_wins = len(p_settled[p_settled['Rozliczenie'] == '✅ WYGRANA']) if not p_settled.empty else 0
    p_losses = len(p_settled[p_settled['Rozliczenie'] == '❌ PRZEGRANA']) if not p_settled.empty else 0
    p_graded = p_wins + p_losses
    p_wr = (p_wins / p_graded * 100.0) if p_graded > 0 else 0.0

    weakened_teams = 0
    if not df_impact.empty and 'korekta_lambda_att' in df_impact.columns:
        att_s = pd.to_numeric(df_impact['korekta_lambda_att'], errors='coerce').fillna(1.0)
        def_s = pd.to_numeric(df_impact['korekta_lambda_def_rywala'], errors='coerce').fillna(1.0)
        weakened_teams = int(((att_s < 1.0) | (def_s > 1.0)).sum())

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.metric(label="Prognozy Zawodników (Shadow)", value=p_total)
    with k2:
        st.metric(label="Skuteczność Player Props", value=f"{p_wr:.1f}%", delta=f"{p_wins}/{p_graded} rozl.")
    with k3:
        p_pending = len(df_players[df_players['Status'] == 'Oczekuje']) if (not df_players.empty and 'Status' in df_players.columns) else 0
        st.metric(label="Oczekujące na mecz", value=p_pending)
    with k4:
        st.metric(label="Drużyny z korektą kontuzji", value=weakened_teams, delta=f"z {len(df_impact)} monitorowanych")

    st.markdown("---")

    # --- SEKCJA 1: PROGNOZY ZAWODNIKÓW (OCZEKUJĄCE I ROZLICZONE) ---
    st.subheader("🎯 Prognozy Statystyk Zawodników (Faule & Celne Strzały)")
    if not df_players.empty:
        df_p_disp = df_players.copy()
        if 'Data_Meczu' in df_p_disp.columns:
            df_p_disp = df_p_disp.sort_values(by=['Status', 'Data_Meczu'], ascending=[True, False])

        cols_map = {
            'Data_Meczu': 'Data meczu',
            'Liga': 'Liga',
            'Mecz': 'Spotkanie',
            'Druzyna': 'Drużyna',
            'Zawodnik': 'Zawodnik',
            'Pozycja': 'Poz.',
            'xMins': 'xMins',
            'Rynek': 'Rynek',
            'Oczekiwana_Wartosc': 'Projekcja',
            'Szansa_Modelu': 'Szansa',
            'Fair_Kurs': 'Fair Kurs',
            'Bukmacher': 'Źródło kursu',
            'Rzeczywisty_Wynik': 'Wynik',
            'Rozliczenie': 'Status'
        }
        available_cols = [c for c in cols_map.keys() if c in df_p_disp.columns]
        df_view = df_p_disp[available_cols].copy()

        if 'Szansa_Modelu' in df_view.columns:
            df_view['Szansa_Modelu'] = pd.to_numeric(df_view['Szansa_Modelu'], errors='coerce').apply(
                lambda x: f"{x * 100:.1f}%" if pd.notna(x) else "-"
            )
        if 'Rzeczywisty_Wynik' in df_view.columns:
            df_view['Rzeczywisty_Wynik'] = df_view['Rzeczywisty_Wynik'].apply(
                lambda x: str(int(float(x))) if pd.notna(x) and str(x).strip() != "" else "-"
            )

        df_view.columns = [cols_map[c] for c in available_cols]
        st.dataframe(df_view, use_container_width=True, hide_index=True)
    else:
        st.info(
            "Brak jeszcze zapisanych plików `prognozy_zawodnicy_*.csv` — pierwsze prognozy pojawią się automatycznie "
            "w oknie 65–10 minut przed pierwszym gwizdkiem po opublikowaniu oficjalnych składów wyjściowych."
        )

    st.markdown("---")

    # --- SEKCJA 2: RAPORT OSŁABIEŃ KADROWYCH (SYMBIOZA Z VALUEBET-BOT) ---
    st.subheader("🩺 Raport Osłabień Kadrowych i Korekt λ (Symbioza z Silnikiem Meczowym)")
    st.caption(
        "Zestawienie aktualnych kontuzji i zawieszeń połączone z udziałem zawodników w celnych strzałach oraz minutach zespołu. "
        "Współczynniki `Korekta λ Ataku` i `Korekta λ Obrony Rywala` zasilają bezpośrednio silnik Dixon-Coles."
    )

    if not df_impact.empty:
        df_imp = df_impact.copy()
        df_imp['strata_ofensywna_pct'] = pd.to_numeric(df_imp['strata_ofensywna_pct'], errors='coerce').fillna(0.0)
        df_imp['strata_defensywna_pct'] = pd.to_numeric(df_imp['strata_defensywna_pct'], errors='coerce').fillna(0.0)
        df_imp['korekta_lambda_att'] = pd.to_numeric(df_imp['korekta_lambda_att'], errors='coerce').fillna(1.0)
        df_imp['korekta_lambda_def_rywala'] = pd.to_numeric(df_imp['korekta_lambda_def_rywala'], errors='coerce').fillna(1.0)

        col_f1, col_f2 = st.columns([1, 2])
        with col_f1:
            only_weakened = st.checkbox("Pokaż tylko drużyny z aktywną korektą kontuzji", value=True)
        with col_f2:
            ligi_avail = ["Wszystkie"] + sorted(df_imp['liga'].dropna().unique().tolist())
            selected_liga = st.selectbox("Filtruj ligę", options=ligi_avail, index=0)

        if only_weakened:
            df_imp = df_imp[(df_imp['korekta_lambda_att'] < 1.0) | (df_imp['korekta_lambda_def_rywala'] > 1.0)]
        if selected_liga != "Wszystkie":
            df_imp = df_imp[df_imp['liga'] == selected_liga]

        df_imp = df_imp.sort_values(by=['strata_ofensywna_pct', 'strata_defensywna_pct'], ascending=False)

        if not df_imp.empty:
            df_imp_disp = pd.DataFrame({
                'Aktualizacja': df_imp['data_aktualizacji'],
                'Liga': df_imp['liga'],
                'Drużyna': df_imp['druzyna'],
                'Brakujący kluczowi gracze': df_imp['brakujacy_kluczowi'],
                'Strata ataku (%)': df_imp['strata_ofensywna_pct'].apply(lambda v: f"{v:.1f}%"),
                'Strata obrony (%)': df_imp['strata_defensywna_pct'].apply(lambda v: f"{v:.1f}%"),
                'Korekta λ Ataku': df_imp['korekta_lambda_att'].apply(lambda v: f"×{v:.3f}"),
                'Korekta λ Obrony Rywala': df_imp['korekta_lambda_def_rywala'].apply(lambda v: f"×{v:.3f}")
            })
            st.dataframe(df_imp_disp, use_container_width=True, hide_index=True)
        else:
            st.success("Brak istotnych osłabień kadrowych spełniających wybrane filtry.")
    else:
        st.info(
            "Nie udało się wczytać pliku `data/team_squad_impact.csv` z repozytorium `valuebet-players`. "
            "Jeśli repozytorium jest prywatne, dodaj w Streamlit Secrets klucz `players_github_token` (token Read-only dla `valuebet-players`)."
        )


# --- GŁÓWNE PRZETWARZANIE ---
tab1, tab2, tab3 = st.tabs([
    "🏆 Ligi Aktywne (Anglia, Hiszpania, Włochy)",
    "👻 Tryb Shadow (Niemcy & Francja)",
    "🏃 Statystyki Zawodników & Kontuzje"
])

if not df_all.empty:
    if 'Tryb_Ligi' not in df_all.columns:
        df_all['Tryb_Ligi'] = 'Aktywna'
    else:
        df_all['Tryb_Ligi'] = df_all['Tryb_Ligi'].fillna('Aktywna')

    df_all['Przewaga_EV'] = pd.to_numeric(df_all['Przewaga_EV'], errors='coerce').fillna(0.0)

    is_v24_only = engine_filter.startswith("Tylko silnik v2.4")
    if is_v24_only:
        df_filtered_engine = df_all[df_all['Kolejka'] >= V24_START_DATE].copy()
    else:
        df_filtered_engine = df_all.copy()

    df_valid = df_filtered_engine[
        (~df_filtered_engine['Zalecany_Typ'].astype(str).str.startswith('Brak')) &
        (df_filtered_engine['Przewaga_EV'] >= min_ev)
    ].copy()

    df_aktywne = df_valid[df_valid['Tryb_Ligi'] == 'Aktywna']
    df_shadow = df_valid[df_valid['Tryb_Ligi'] == 'Shadow']

    with tab1:
        render_dashboard_tab(df_aktywne, "Ligi Aktywne", is_v24_only)

    with tab2:
        st.caption("Tryb testowy – typy zbierane w tle bez wysyłki na Telegram. Służą do weryfikacji CLV i Yield przed aktywacją.")
        render_dashboard_tab(df_shadow, "Tryb Shadow", is_v24_only)
else:
    with tab1:
        st.warning("Nie udało się wczytać danych z `valuebet-bot`. Sprawdź `github_token` w Streamlit Secrets.")
    with tab2:
        st.warning("Brak danych z `valuebet-bot`.")

with tab3:
    render_players_and_injuries_tab(df_players_all, df_impact_all)