import streamlit as st
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import fsolve

# --- CONFIGURACIÓN DE LA PÁGINA ---
st.set_page_config(page_title="Simulador Hipoteca Pro", page_icon="🏦", layout="wide")

st.title("🏦 Simulador de Hipoteca Pro")
st.markdown("Ajusta los parámetros en el menú lateral para recalcular al instante.")

# --- PANEL LATERAL (ENTRADAS) ---
with st.sidebar:
    st.header("Datos del Préstamo")
    capital = st.number_input("Capital Solicitado (€)", value=178500.0, step=5000.0)
    interes_anual = st.number_input("TIN Anual (%)", value=2.00, step=0.1)
    anyos = st.number_input("Plazo (Años)", value=30, step=1)

    st.header("Vinculaciones (Coste Anual)")
    seguro_vida_anual = st.number_input("Seguro de Vida (€)", value=500.0, step=50.0)
    seguro_hogar_anual = st.number_input("Seguro de Hogar (€)", value=300.0, step=50.0)

    st.header("Amortización Extraordinaria")
    str_anyos = st.text_input("Años (ej: 5,10 o vacío)", value="5,10")
    str_importe = st.text_input("Importe (€)", value="15000")
    modo_amortizacion = st.radio("Al amortizar reducir:", options=["cuota", "plazo"], index=0)

# --- MOTOR DE CÁLCULO ---
try:
    # Procesar inputs de amortización
    str_anyos_clean = str_anyos.strip()
    anyos_amortizacion = [int(x) for x in str_anyos_clean.split(',')] if str_anyos_clean else []
    
    str_importe_clean = str_importe.strip()
    importe_amortizacion = [float(x) for x in str_importe_clean.split(',')] if str_importe_clean else []
    
    if len(importe_amortizacion) == 1 and len(anyos_amortizacion) > 0:
        importe_amortizacion = importe_amortizacion * len(anyos_amortizacion)

    # Cálculos Iniciales
    i_anual = interes_anual / 100
    i_mensual = i_anual / 12
    n_meses_total = anyos * 12

    if i_mensual > 0:
        cuota_mensual = capital * (i_mensual * (1 + i_mensual)**n_meses_total) / ((1 + i_mensual)**n_meses_total - 1)
    else:
        cuota_mensual = capital / n_meses_total

    coste_seguros_mensual = (seguro_vida_anual + seguro_hogar_anual) / 12
    pago_total_mensual = cuota_mensual + coste_seguros_mensual

    # TAE Numérico
    def f_tae(x):
        if x == 0: return pago_total_mensual * n_meses_total - capital
        return pago_total_mensual * (1 - (1 + x)**-n_meses_total) / x - capital
    try:
        tae_mensual_est = fsolve(f_tae, i_mensual)[0]
        TAE_pct = ((1 + tae_mensual_est)**12 - 1) * 100
    except:
        TAE_pct = interes_anual

    cuota_inicial_mostrar = cuota_mensual

    # Bucle de Simulación
    saldo = capital
    historial_mes = []
    mes_actual = 1

    while saldo > 1e-2 and mes_actual <= n_meses_total * 2:
        interes_mes = saldo * i_mensual
        amort_ord = cuota_mensual - interes_mes
        
        if saldo - amort_ord < 1e-2:
            amort_ord = saldo
            cuota_mensual = interes_mes + amort_ord
            
        anyo_actual = int(np.ceil(mes_actual / 12))
        es_mes_amortizacion = (anyo_actual in anyos_amortizacion) and (mes_actual % 12 == 0)
        
        amort_extra = 0
        if es_mes_amortizacion:
            try:
                idx = anyos_amortizacion.index(anyo_actual)
                amort_extra = importe_amortizacion[idx]
                if amort_extra > (saldo - amort_ord):
                    amort_extra = saldo - amort_ord
            except ValueError: pass
                
        total_amortizado_mes = amort_ord + amort_extra
        saldo = saldo - total_amortizado_mes
        
        historial_mes.append([mes_actual, interes_mes, amort_ord, amort_extra, saldo])
        
        if amort_extra > 0 and saldo > 1e-2:
            if modo_amortizacion == 'cuota':
                meses_restantes = n_meses_total - mes_actual
                if meses_restantes > 0:
                    cuota_mensual = saldo * (i_mensual * (1 + i_mensual)**meses_restantes) / ((1 + i_mensual)**meses_restantes - 1)
                    
        if saldo < 1e-2: break
        mes_actual += 1

    # Procesar Datos
    t_mensual = pd.DataFrame(historial_mes, columns=['Mes', 'Intereses', 'AmortOrd', 'AmortExtra', 'Saldo'])
    t_mensual['Anyo'] = np.ceil(t_mensual['Mes'] / 12).astype(int)
    
    resumen_anual = t_mensual.groupby('Anyo').agg(
        Intereses=('Intereses', 'sum'),
        AmortOrd=('AmortOrd', 'sum'),
        AmortExtra=('AmortExtra', 'sum')
    ).reset_index()

    total_intereses = t_mensual['Intereses'].sum()
    tiempo_real_anios = mes_actual / 12

    # --- MOSTRAR RESULTADOS (MAIN) ---
    
    # 1. Tarjetas de Resumen (Métricas)
    st.subheader("Resumen Financiero")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Cuota Hipoteca", f"{cuota_inicial_mostrar:,.2f} €".replace(',', 'X').replace('.', ',').replace('X', '.'))
    col2.metric("Cuota + Seguros", f"{pago_total_mensual:,.2f} €".replace(',', 'X').replace('.', ',').replace('X', '.'))
    col3.metric("TAE Calculada", f"{TAE_pct:.2f} %")
    col4.metric("Tiempo Real", f"{tiempo_real_anios:.1f} años")
    
    st.info(f"**Total de Intereses a pagar:** {total_intereses:,.2f} €".replace(',', 'X').replace('.', ',').replace('X', '.'))

    # 2. Gráficas
    st.subheader("Evolución del Préstamo")
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8))
    
    # Gráfica 1
    ax1.bar(resumen_anual['Anyo'], resumen_anual['Intereses'], label='Intereses', color='#ff9999')
    ax1.bar(resumen_anual['Anyo'], resumen_anual['AmortOrd'] + resumen_anual['AmortExtra'], 
            bottom=resumen_anual['Intereses'], label='Capital Amortizado', color='#66b3ff')
    ax1.set_title('Distribución de Pagos Anuales')
    ax1.set_ylabel('Euros (€)')
    ax1.legend()
    ax1.grid(True, linestyle='--', alpha=0.5)

    # Gráfica 2
    ax2.plot(t_mensual['Mes'] / 12, t_mensual['Saldo'], linewidth=2.5, color='#D95319')
    ax2.fill_between(t_mensual['Mes'] / 12, t_mensual['Saldo'], alpha=0.2, color='#D95319')
    ax2.set_title('Evolución del Saldo Pendiente')
    ax2.set_xlabel('Años')
    ax2.set_ylabel('Deuda (€)')
    ax2.set_ylim([0, capital * 1.05])
    ax2.grid(True, linestyle='--', alpha=0.5)

    fig.tight_layout()
    st.pyplot(fig)

    # 3. Tabla Anual Expansible
    with st.expander("Ver Tabla de Amortización Anual Detallada"):
        st.dataframe(resumen_anual.style.format({
            'Intereses': '{:,.2f} €',
            'AmortOrd': '{:,.2f} €',
            'AmortExtra': '{:,.2f} €'
        }), use_container_width=True)

except Exception as e:
    st.error(f"Por favor, revisa el formato de los datos de entrada. Error: {str(e)}")