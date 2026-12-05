import streamlit as st
import pandas as pd
import glob
import urllib.request
from io import StringIO
import plotly.express as px
import plotly.graph_objects as go

# --- KONFIGURACJA STRONY ---
st.set_page_config(page_title="ValueBet Bot Dashboard", page_icon="📈", layout="wide")
st.title("📈 ValueBet Bot - Analityka & Typy (v2.4)")

# --- POBIERANIE DANYCH Z GITHUBA ---
@st.cache_data(ttl=3600) # Cache'owanie danych na godzinę
def load_data(urls):
    df_list = []
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            # Jeśli podałeś token w ustawieniach Streamlit, skrypt użyje go do otwarcia kłódki:
            if "github_token" in st.secrets:
                req.add_header("Authorization", f"token {st.secrets['github_token']}")
                
            response = urllib.request.urlopen(req)
            csv_data = response.read().decode('utf-8')
            df = pd.read_csv(StringIO(csv_data), sep=';', decimal=',')
            # Wyciągnięcie daty kolejki z URL-a (zakładając strukturę nazwy pliku)
            data_kol = url.split('_')[-1].replace('.csv', '')
            df['Kolejka'] = data_kol
            df_list.append(df)
        except Exception as e:
            st.error(f"Nie udało się pobrać pliku: {url}. Błąd: {e}")
            
    if df_list:
        return pd.concat(df_list, ignore_index=True)
    return pd.DataFrame()

GITHUB_URLS = [
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-09-18.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-10-09.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-10-16.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-10-23.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-10-30.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-11-06.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-11-20.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-11-27.csv",
    "https://raw.githubusercontent.com/bchckbiz/valuebet-bot/main/prognozy_kolejka_2026-12-04.csv"
]

df_all = load_data(GITHUB_URLS)

# --- OBLICZENIA I PRZETWARZANIE ---
if not df_all.empty:
    
    # Dodanie brakującej kolumny dla starych plików v1.x (przed integracją D1/F1)
    if 'Tryb_Ligi' not in df_all.columns:
        df_all['Tryb_Ligi'] = 'Aktywna'
    else:
        df_all['Tryb_Ligi'] = df_all['Tryb_Ligi'].fillna('Aktywna')

    # Filtrujemy tylko aktywne typy (odrzucamy te bez zaleconego typu i tryb Shadow)
    df_active = df_all[(~df_all['Zalecany_Typ'].astype(str).str.startswith('Brak')) & (df_all['Tryb_Ligi'] == 'Aktywna')].copy()
    
    # Funkcja pomocnicza do bezpiecznego wyciągania kursu (odporna na spacje)
    def get_kurs(row):
        klucz = 'Kurs_' + str(row['Zalecany_Typ']).replace(' ', '')
        if klucz in row.index:
            return float(row[klucz]) if pd.notna(row[klucz]) else 0.0
        return 0.0

    # Obliczamy zyski/straty (przykład z podatkiem 12%)
    df_active['Zysk_Netto_12%'] = df_active.apply(
        lambda row: (get_kurs(row) * 0.88 - 1) if row['Rozliczenie_Kuponu'] == '✅ WYGRANA' 
        else (-1 if row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA' else 0), axis=1
    )
    df_active['Zysk_Brutto'] = df_active.apply(
        lambda row: (get_kurs(row) - 1) if row['Rozliczenie_Kuponu'] == '✅ WYGRANA' 
        else (-1 if row['Rozliczenie_Kuponu'] == '❌ PRZEGRANA' else 0), axis=1
    )

    # Obliczanie agregatów dla kolejek
    zysk_kolejka = df_active.groupby('Kolejka')[['Zysk_Brutto', 'Zysk_Netto_12%']].sum().reset_index()
    zysk_kolejka['Zysk_Skumulowany_Netto'] = zysk_kolejka['Zysk_Netto_12%'].cumsum()

    # --- KARTY ZE WSKAŹNIKAMI (KPI) ---
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(label="Łącznie Typów (v2)", value=len(df_active))
    with col2:
        trafione = len(df_active[df_active['Rozliczenie_Kuponu'] == '✅ WYGRANA'])
        rozliczone = len(df_active[df_active['Rozliczenie_Kuponu'].isin(['✅ WYGRANA', '❌ PRZEGRANA'])])
        skutecznosc = (trafione / rozliczone * 100) if rozliczone > 0 else 0
        st.metric(label="Skuteczność", value=f"{skutecznosc:.1f}%")
    with col3:
        zysk_calkowity = df_active['Zysk_Netto_12%'].sum()
        st.metric(label="Zysk Netto (1j = 100 zł)", value=f"{zysk_calkowity:.2f} j")
    with col4:
         sredni_kurs = df_active.apply(get_kurs, axis=1).mean()
         st.metric(label="Średni Kurs", value=f"{sredni_kurs:.2f}")

    st.markdown("---")

    # --- WYKRESY (Plotly) ---
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("Krzywa Kapitału (Netto)")
        fig_equity = px.line(zysk_kolejka, x="Kolejka", y="Zysk_Skumulowany_Netto", markers=True, 
                             title="Skumulowany Zysk (j)", labels={"Zysk_Skumulowany_Netto": "Zysk (j)"})
        fig_equity.update_traces(line_color='#27ae60')
        st.plotly_chart(fig_equity, use_container_width=True)

    with col2:
        st.subheader("Zysk z podziałem na Ligi")
        zysk_liga = df_active.groupby('Liga')['Zysk_Netto_12%'].sum().reset_index()
        fig_liga = px.bar(zysk_liga, x="Liga", y="Zysk_Netto_12%", color="Liga",
                          title="Profit Netto na Ligę (j)", text_auto='.2f')
        st.plotly_chart(fig_liga, use_container_width=True)

    st.markdown("---")

    # --- TABELA Z TYPAMI NA BIEŻĄCĄ KOLEJKĘ ---
    st.subheader("🗓️ Typy na Bieżącą Kolejkę (Oczekujące)")
    
    # Wybieramy tylko mecze nierozliczone
    df_oczekujace = df_active[df_active['Status'] == 'Oczekuje'].copy()
    
    if not df_oczekujace.empty:
        # Formatujemy tabelę do wyświetlenia
        df_display = df_oczekujace[['Liga', 'Mecz', 'Zalecany_Typ', 'Przewaga_EV']].copy()
        
        # Ekstrakcja kursów
        kursy = []
        szanse = []
        buki = []
        for idx, row in df_oczekujace.iterrows():
            typ = row['Zalecany_Typ']
            kursy.append(get_kurs(row))
            klucz_szansa = 'Szansa_' + typ.replace(' ','')
            
            # Zabezpieczenie na wypadek braku kolumny ze szansą
            if klucz_szansa in row.index and pd.notna(row[klucz_szansa]):
                szanse.append(f"{float(row[klucz_szansa]) * 100:.1f}%")
            else:
                szanse.append("Brak")
                
            klucz_buk = 'Buk_' + typ.replace(' ','')
            if klucz_buk in row.index:
                buki.append(row[klucz_buk])
            else:
                buki.append("-")
            
        df_display['Kurs'] = kursy
        df_display['Bukmacher'] = buki
        df_display['Szansa Modelu'] = szanse
        df_display['EV'] = df_display['Przewaga_EV'].apply(lambda ev: f"+{ev*100:.2f}%" if pd.notna(ev) else "")
        
        # Zmiana kolejności i nazw kolumn
        df_display = df_display[['Liga', 'Mecz', 'Zalecany_Typ', 'Kurs', 'Bukmacher', 'Szansa Modelu', 'EV']]
        df_display.columns = ['Liga', 'Spotkanie', 'Nasz Typ', 'Kurs', 'Bukmacher', 'Szansa', 'Value (EV)']
        
        st.dataframe(df_display, use_container_width=True, hide_index=True)
    else:
        st.info("Brak oczekujących typów na najbliższy weekend.")

else:
    st.warning("Oczekiwanie na podpięcie danych (Skonfiguruj linki GITHUB_URLS w kodzie).")
