import streamlit as st
import pandas as pd
import urllib.request
import json
from io import StringIO
import plotly.express as px

# --- KONFIGURACJA STRONY ---
st.set_page_config(page_title="ValueBet Bot Dashboard", page_icon="📈", layout="wide")
st.title("📈 ValueBet Bot - Analityka & Typy (v2.4)")

# --- OPIS PROJEKTU (MISJA, METODOLOGIA, ROADMAPA) ---
st.markdown(
    "Zautomatyzowany silnik analityczny oparty na matematyce (**Dixon-Coles + xG + Time Decay**), "
    "który wyszukuje rynkowe nieefektywności (*Value Bets*) w topowych ligach europejskich. "
    "**100% transparentności** — każdy typ jest zapisywany przed meczem i rozliczany automatycznie."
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
            "- **Model:** Wylicza realne prawdopodobieństwa zmodyfikowanym rozkładem **Dixona-Colesa**.\n"
            "- **Selekcja:** Porównuje model z kursami rynkowymi i wybiera wyłącznie zakłady z dodatnią "
            "wartością oczekiwaną (**EV**), z wliczonym polskim podatkiem 12%."
        )

    with col_m3:
        st.markdown("### 🗺️ Plan Rozwoju")
        st.markdown(
            "- **Etap 1 (Gotowe):** Pełna automatyzacja dla Anglii, Hiszpanii i Włoch + live dashboard z CLV.\n"
            "- **Etap 2 (W trakcie):** Zbieranie próby w trybie *Shadow* dla Niemiec (D1) i Francji (F1) przed ich aktywacją.\n"
            "- **Etap 3 (Wkrótce):** Rozszerzenie o kolejne rynki, alerty w czasie rzeczywistym i start strefy dla subskrybentów."
        )

    st.caption(
        "⚠️ *Nota: Projekt ma charakter analityczno-badawczy i nie stanowi porady inwestycyjnej. "
        "Zakłady bukmacherskie wiążą się z ryzykiem utraty kapitału — graj odpowiedzialnie (18+).*"
    )

st.markdown("---")

# --- KONFIGURACJA REPOZYTORIUM GITHUB ---
REPO_OWNER = "bchckbiz"
REPO_NAME = "valuebet-bot"
REPO_BRANCH = "main"

# --- PANEL BOCZNY (FILTRY I ODŚWIEŻANIE) ---
st.sidebar.header("⚙️ Filtry Analityczne")
min_ev_pct = st.sidebar.slider(
    "Minimalny próg EV (%)",
    min_value=0.0,
    max_value=20.0,
    value=5.0,
    step=0.5,
    help="Filtruje wszystkie wykresy, statystyki i tabele typów według minimalnej przewagi EV."
)
min_ev = min_ev_pct / 100.0

if st.sidebar.button("🔄 Odśwież dane z GitHuba"):
    st.cache_data.clear()
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.caption("Pełna automatyzacja: dashboard sam wykrywa nowe pliki prognozy_kolejka_*.csv w repozytorium (cache 1h).")

# --- AUTOMATYCZNE POBIERANIE DANYCH PRZEZ GITHUB API ---
@st.cache_data(ttl=3600)
def load_all_from_github(owner, repo, branch):
    headers = {
        'User-Agent': 'Mozilla/5.0',
        'Accept': 'application/vnd.github.v3+json'
    }
    if "github_token" in st.secrets:
        headers['Authorization'] = f"token {st.secrets['github_token']}"

    api_url = f"https://api.github.com/repos/{owner}/{repo}/contents/?ref={branch}"
    
    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as response:
            files = json.loads(response.read().decode('utf-8'))
    except Exception as e:
        st.error(f"Nie udało się połączyć z GitHub API: {e}")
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

df_all, loaded_files = load_all_from_github(REPO_OWNER, REPO_NAME, REPO_BRANCH)

if loaded_files:
    st.sidebar.success(f"Załadowano automatycznie: {len(loaded_files)} kolejek")

# --- FUNKCJE POMOCNICZE ---
def get_kurs(row):
    klucz = 'Kurs_' + str(row['Zalecany_Typ']).replace(' ', '')
    if klucz in row.index and pd.notna(row[klucz]):
        try:
            return float(row[klucz])
        except Exception:
            return 0.0
    return 0.0

def render_dashboard_tab(df_subset, label_prefix):
    if df_subset.empty:
        st.info(f"Brak typów dla widoku '{label_prefix}' przy wybranym progu EV >= {min_ev_pct:.1f}%.")
        return

    df_sub = df_subset.copy()

    # Obliczanie zysków/strat
    df_sub['Zysk_Netto_12%'] = df_sub.apply(
        lambda row: (get_kurs(row) * 0.88 - 1) if row['Rozliczenie_Kuponu'] == '✅ WYGRANA'
        else (-1 if row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA' else 0), axis=1
    )
    df_sub['Zysk_Brutto'] = df_sub.apply(
        lambda row: (get_kurs(row) - 1) if row['Rozliczenie_Kuponu'] == '✅ WYGRANA'
        else (-1 if row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA' else 0), axis=1
    )

    # Tylko rozliczone mecze do statystyk zysku i krzywej kapitału
    df_settled = df_sub[df_sub['Rozliczenie_Kuponu'].isin(['✅ WYGRANA', '❌ PRZEGRANA'])].copy()
    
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
        zysk_netto = df_settled['Zysk_Netto_12%'].sum()
        yield_netto = (zysk_netto / rozliczone * 100) if rozliczone > 0 else 0.0
        st.metric(label="Zysk Netto (12%)", value=f"{zysk_netto:+.2f} j", delta=f"Yield {yield_netto:+.1f}%")
    with col4:
        sredni_kurs = df_sub.apply(get_kurs, axis=1).mean()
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
    if not df_settled.empty:
        zysk_kolejka = df_settled.groupby('Kolejka')[['Zysk_Brutto', 'Zysk_Netto_12%']].sum().reset_index()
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
            zysk_liga = df_settled.groupby('Liga')['Zysk_Netto_12%'].sum().reset_index()
            fig_liga = px.bar(
                zysk_liga, x="Liga", y="Zysk_Netto_12%", color="Liga",
                title="Profit Netto na Ligę (j)", text_auto='.2f'
            )
            st.plotly_chart(fig_liga, use_container_width=True)
    else:
        st.info("Brak rozliczonych typów do wygenerowania wykresów.")

    st.markdown("---")

    # --- TABELA Z TYPAMI NA BIEŻĄCĄ KOLEJKĘ ---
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
            kursy.append(get_kurs(row))
            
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

# --- GŁÓWNE PRZETWARZANIE ---
if not df_all.empty:
    if 'Tryb_Ligi' not in df_all.columns:
        df_all['Tryb_Ligi'] = 'Aktywna'
    else:
        df_all['Tryb_Ligi'] = df_all['Tryb_Ligi'].fillna('Aktywna')

    df_all['Przewaga_EV'] = pd.to_numeric(df_all['Przewaga_EV'], errors='coerce').fillna(0.0)

    # Wspólny filtr bazowy (tylko mecze z typem + wybrany suwakiem próg EV)
    df_valid = df_all[
        (~df_all['Zalecany_Typ'].astype(str).str.startswith('Brak')) &
        (df_all['Przewaga_EV'] >= min_ev)
    ].copy()

    df_aktywne = df_valid[df_valid['Tryb_Ligi'] == 'Aktywna']
    df_shadow = df_valid[df_valid['Tryb_Ligi'] == 'Shadow']

    tab1, tab2 = st.tabs(["🏆 Ligi Aktywne (Anglia, Hiszpania, Włochy)", "👻 Tryb Shadow (Niemcy & Francja)"])

    with tab1:
        render_dashboard_tab(df_aktywne, "Ligi Aktywne")

    with tab2:
        st.caption("Tryb testowy – typy zbierane w tle bez wysyłki na Telegram. Służą do weryfikacji CLV i Yield przed aktywacją.")
        render_dashboard_tab(df_shadow, "Tryb Shadow")
else:
    st.warning("Nie udało się wczytać żadnych danych. Sprawdź token w Streamlit Secrets oraz nazwę repozytorium.")