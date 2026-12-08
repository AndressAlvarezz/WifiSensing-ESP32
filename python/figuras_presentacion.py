"""Figuras para la presentación: el proceso de ingeniería contado con gráficas.

Genera PNG en results/presentacion/ a partir de los DATOS REALES:
  - data/raw/            dataset final (vacio / quieto / movimiento, montaje de la mano a 1 m)
  - data/casa_intento1/  primer dataset (4 clases)  y data/descartadas/ (sesión descartada)
  - results/rf.joblib    Random Forest entrenado (importancia de características)
Las cifras de la evolución de intentos y de los baudios vienen de los registros del 08-12
(ver procedimiento.md); van escritas abajo en TABLAS_REGISTRO y no son inventadas.

Uso:  python python/figuras_presentacion.py [--salida results/presentacion]
"""
import argparse
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import joblib
from sklearn.ensemble import RandomForestClassifier

import comun

# ---------------------------------------------------------------- estilo
# Paleta categórica validada (azul, naranja, aqua) + gris para "azar" / referencias.
AZUL = "#257de0"
NARANJA = "#f47230"
AQUA = "#00b894"
GRIS = "#8a8a8a"
TEXTO = "#191919"
TEXTO_2 = "#666666"
COLOR_CLASE = {"vacio": AZUL, "quieto": NARANJA, "movimiento": AQUA,
               "caminando": AQUA, "saludando": "#f2a600"}

plt.rcParams.update({
    "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
    "font.size": 15, "axes.titlesize": 19, "axes.labelsize": 15,
    "axes.edgecolor": "#bbbbbb", "axes.labelcolor": TEXTO, "text.color": TEXTO,
    "xtick.color": TEXTO_2, "ytick.color": TEXTO_2,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#e6e6e6", "grid.linewidth": 0.8,
    "legend.frameon": False,
})

# ---------------------------------------------------------------- cifras de los registros (08-12)
# Precisión en test de cada intento (de los logs de entrenamiento, ver procedimiento.md)
TABLAS_REGISTRO = {
    "etapas": ["1. 4 clases\n(14 sesiones)", "2. 3 clases\n(mismos datos)", "3. 3 clases, mano\n(18 ses., LOSO)",
               "4. 2 clases\n(sin corregir)", "5. 2 clases\n(corregido, 2 s)", "6. 2 clases\n(ventana 1 s)"],
    "azar": [0.25, 0.333, 0.333, 0.5, 0.5, 0.5],
    "baseline": [0.379, 0.664, 0.561, 0.917, 0.917, 0.875],
    "rf": [0.207, 0.500, 0.575, 0.607, 0.903, 0.875],
    "cnn": [0.121, 0.250, None, 0.600, 0.924, 0.885],
    # paquetes/s medidos con el receptor a cada velocidad del puerto serie
    "baudios": ["115 200", "921 600"],
    "paquetes_s": [35.5, 99.7],
}


def guardar(fig, carpeta, nombre):
    ruta = carpeta / nombre
    fig.savefig(ruta, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print("  figura:", ruta.name)


def titulo(ax, texto, subtitulo):
    """Título en negrita + subtítulo gris (la frase que hay que entender)."""
    ax.set_title(texto + "\n", loc="left", fontweight="bold")
    ax.text(0, 1.02, subtitulo, transform=ax.transAxes, color=TEXTO_2, fontsize=13, va="bottom")


# ---------------------------------------------------------------- carga de datos

def cargar_ventanas(carpeta_datos, cfg, params):
    """Lee todos los CSV de una carpeta y devuelve una lista de sesiones con sus ventanas."""
    n, paso = comun.tamano_ventana(cfg)
    sesiones = []
    for ruta in sorted(Path(carpeta_datos).glob("*.csv")):
        info = comun.parsear_nombre(ruta)
        if info is None:
            continue
        ts, rssi, amps = comun.leer_sesion(ruta)
        x = comun.aplicar_preprocesado(ts, amps, params)
        ventanas = comun.ventanear(x, n, paso)
        sesiones.append({"nombre": ruta.name, "clase": info["clase"], "hora": info["fecha"][-4:],
                         "ts": ts, "rssi": rssi, "amps": amps, "ventanas": ventanas})
    sesiones.sort(key=lambda s: s["hora"])
    return sesiones


def variacion(ventanas):
    """Puntuación de movimiento de cada ventana (la misma que usa el baseline)."""
    return comun.puntuacion_varianza(ventanas)


# ---------------------------------------------------------------- figuras

def fig_evolucion(carpeta):
    """Precisión de los 3 modelos en cada intento, con la línea del azar."""
    t = TABLAS_REGISTRO
    x = np.arange(len(t["etapas"]))
    ancho = 0.26
    fig, ax = plt.subplots(figsize=(15, 7))
    series = [("Baseline (umbral)", t["baseline"], AZUL), ("Random Forest", t["rf"], NARANJA), ("CNN", t["cnn"], AQUA)]
    for i in range(len(series)):
        nombre, valores, color = series[i]
        for j in range(len(valores)):
            if valores[j] is None:
                continue
            ax.bar(x[j] + (i - 1) * ancho, valores[j] * 100, ancho * 0.92, color=color,
                   label=nombre if j == 0 else None)
            ax.text(x[j] + (i - 1) * ancho, valores[j] * 100 + 1.2, "%d" % round(valores[j] * 100),
                    ha="center", fontsize=11, color=TEXTO)
    for j in range(len(x)):
        ax.plot([x[j] - 1.5 * ancho, x[j] + 1.5 * ancho], [t["azar"][j] * 100] * 2, color=GRIS,
                linestyle="--", linewidth=2, label="Azar" if j == 0 else None)
    ax.set_xticks(x)
    ax.set_xticklabels(t["etapas"], fontsize=12)
    ax.set_ylim(0, 105)
    ax.set_ylabel("Acierto en test (%)")
    ax.legend(loc="upper left", ncol=4)
    titulo(ax, "Evolución del proyecto: 6 intentos",
           "De peor que el azar a ~90 %: el salto (4 → 5) vino de entender los datos, no de un modelo mayor")
    guardar(fig, carpeta, "01_evolucion_intentos.png")


def fig_baudios(carpeta):
    t = TABLAS_REGISTRO
    fig, ax = plt.subplots(figsize=(9, 6))
    barras = ax.bar(t["baudios"], t["paquetes_s"], color=[GRIS, AZUL], width=0.5)
    for b, v in zip(barras, t["paquetes_s"]):
        ax.text(b.get_x() + b.get_width() / 2, v + 2, "%.1f paq/s" % v, ha="center", fontsize=15)
    ax.axhline(100, color=TEXTO_2, linestyle=":", linewidth=1.5)
    ax.text(1.32, 101, "objetivo: 100", color=TEXTO_2, fontsize=12, va="bottom", ha="right")
    ax.set_ylim(0, 120)
    ax.set_xlabel("Velocidad del puerto serie (baudios)")
    ax.set_ylabel("Paquetes CSI recibidos por segundo")
    titulo(ax, "Cuello de botella: el puerto serie", "Cada paquete son ~330 bytes de texto: a 115 200 baudios solo caben ~35/s")
    guardar(fig, carpeta, "02_baudios_paquetes.png")


def fig_jitter(carpeta, sesiones):
    """Histograma del tiempo entre paquetes consecutivos (estabilidad del enlace)."""
    difs = []
    for s in sesiones:
        difs.append(np.diff(s["ts"]) / 1000.0)
    difs = np.concatenate(difs)
    fig, ax = plt.subplots(figsize=(11, 6))
    ax.hist(difs, bins=np.arange(0, 45, 1), color=AZUL, rwidth=0.9)
    ax.set_yscale("log")
    ax.set_xlabel("Tiempo entre paquetes consecutivos (ms)")
    ax.set_ylabel("Nº de paquetes (escala log)")
    mediana = np.median(difs)
    pct = 100.0 * np.mean(difs > 30)
    titulo(ax, "El enlace es estable", "Mediana %.1f ms (100 paq/s) · solo %.2f %% de huecos > 30 ms · %d paquetes" % (mediana, pct, len(difs)))
    guardar(fig, carpeta, "03_estabilidad_enlace.png")


def fig_subportadoras(carpeta, sesiones):
    """Amplitud media por subportadora (las 64): se ven las nulas / de guarda."""
    amps = np.concatenate([s["amps"] for s in sesiones])
    media = amps.mean(axis=0)
    desv = amps.std(axis=0)
    utiles = desv > 0.3
    fig, ax = plt.subplots(figsize=(13, 6))
    idx = np.arange(len(media))
    ax.bar(idx[utiles], media[utiles], color=AZUL, width=0.85, label="Útiles (%d)" % utiles.sum())
    ax.bar(idx[~utiles], np.maximum(media[~utiles], 0.4), color=GRIS, width=0.85, label="Descartadas (%d)" % (~utiles).sum())
    ax.set_xlabel("Índice de subportadora (LLTF)")
    ax.set_ylabel("Amplitud media")
    ax.legend(loc="upper right")
    titulo(ax, "Qué mide la CSI: 64 subportadoras", "Las del centro (DC) y las de guarda no llevan señal y se eliminan solas")
    guardar(fig, carpeta, "04_subportadoras.png")


def fig_senal_cruda(carpeta, sesiones):
    """Una subportadora durante 10 s en cada situación."""
    elegidas = {}
    for s in sesiones:
        if s["clase"] in ("vacio", "quieto", "movimiento") and s["clase"] not in elegidas:
            elegidas[s["clase"]] = s
    amps0 = elegidas["vacio"]["amps"]
    sub = int(np.argmax(amps0.std(axis=0) * (amps0.mean(axis=0) > 5)))  # una subportadora útil
    fig, ejes = plt.subplots(3, 1, figsize=(13, 8), sharex=True, sharey=True)
    nombres = {"vacio": "Nada entre las placas", "quieto": "Mano quieta", "movimiento": "Pasando la mano"}
    for ax, clase in zip(ejes, ["vacio", "quieto", "movimiento"]):
        s = elegidas[clase]
        t = (s["ts"] - s["ts"][0]) / 1e6
        sel = (t >= 5) & (t < 15)
        y = s["amps"][sel, sub]
        ax.plot(t[sel] - 5, y - np.median(y), color=COLOR_CLASE[clase], linewidth=1.5)
        ax.text(0.01, 0.85, nombres[clase], transform=ax.transAxes, fontsize=15, fontweight="bold")
    ejes[-1].set_xlabel("Tiempo (s)")
    ejes[1].set_ylabel("Amplitud (centrada)")
    ejes[0].set_title("La señal en bruto (subportadora %d)\n" % sub, loc="left", fontweight="bold")
    ejes[0].text(0, 1.04, "El movimiento se ve a simple vista; la mano quieta casi no se distingue de nada",
                 transform=ejes[0].transAxes, color=TEXTO_2, fontsize=13)
    guardar(fig, carpeta, "05_senal_cruda_por_clase.png")


def fig_calidad_intento1(carpeta, sesiones_i1, sesiones_desc):
    """Variación media de cada sesión del primer dataset, con la descartada marcada."""
    todas = []
    for s in sesiones_i1:
        todas.append((s, False))
    for s in sesiones_desc:
        todas.append((s, True))
    todas.sort(key=lambda par: par[0]["hora"])
    fig, ax = plt.subplots(figsize=(14, 6.5))
    vistas = set()
    for i in range(len(todas)):
        s, descartada = todas[i]
        v = np.median(variacion(s["ventanas"]))
        etiqueta = s["clase"] if s["clase"] not in vistas and not descartada else None
        vistas.add(s["clase"])
        ax.bar(i, v, color=COLOR_CLASE[s["clase"]], width=0.8, label=etiqueta,
               hatch="//" if descartada else None, edgecolor="white" if not descartada else TEXTO)
        if descartada:
            ax.annotate("vacío DESCARTADO:\nhabía alguien moviéndose", (i, v), xytext=(i + 1.2, v * 1.05),
                        fontsize=12, arrowprops={"arrowstyle": "->", "color": TEXTO})
    ax.set_xticks(range(len(todas)))
    ax.set_xticklabels([s["hora"][:2] + ":" + s["hora"][2:] for s, d in todas], rotation=45, fontsize=11)
    ax.set_xlabel("Hora de la sesión")
    ax.set_ylabel("Variación media de la señal")
    ax.legend(loc="upper right", ncol=4)
    titulo(ax, "Control de calidad de los datos (intento 1)", "Revisar antes de entrenar: una sesión 'vacío' se movía tanto como 'caminando'")
    guardar(fig, carpeta, "06_control_calidad_intento1.png")


def fig_deriva(carpeta, sesiones):
    """RSSI y nivel medio de cada sesión en orden temporal: cambian sin relación con la clase."""
    fig, ejes = plt.subplots(2, 1, figsize=(14, 8), sharex=True)
    vistas = set()
    for i in range(len(sesiones)):
        s = sesiones[i]
        etiqueta = s["clase"] if s["clase"] not in vistas else None
        vistas.add(s["clase"])
        ejes[0].scatter(i, s["rssi"].mean(), s=110, color=COLOR_CLASE[s["clase"]], label=etiqueta, edgecolor="white", linewidth=2, zorder=3)
        ejes[1].scatter(i, s["ventanas"].mean(), s=110, color=COLOR_CLASE[s["clase"]], edgecolor="white", linewidth=2, zorder=3)
    ejes[0].plot(range(len(sesiones)), [s["rssi"].mean() for s in sesiones], color="#cccccc", zorder=1)
    ejes[1].plot(range(len(sesiones)), [s["ventanas"].mean() for s in sesiones], color="#cccccc", zorder=1)
    ejes[0].set_ylabel("RSSI medio (dBm)")
    ejes[1].set_ylabel("Nivel medio\n(normalizado)")
    ejes[1].set_xticks(range(len(sesiones)))
    ejes[1].set_xticklabels([s["hora"][:2] + ":" + s["hora"][2:] for s in sesiones], rotation=45, fontsize=11)
    ejes[1].set_xlabel("Sesión (orden temporal)")
    ejes[0].legend(loc="lower right", ncol=3)
    titulo(ejes[0], "Deriva: la señal 'base' cambia entre sesiones", "El RSSI y el nivel saltan de una sesión a otra SIN relación con la clase")
    guardar(fig, carpeta, "07_deriva_entre_sesiones.png")


def fig_huella(carpeta, sesiones):
    """Nivel absoluto (no separa clases) frente a variación (sí separa)."""
    fig, ax = plt.subplots(figsize=(12, 7.5))
    for clase in ["vacio", "quieto", "movimiento"]:
        nivel = []
        var = []
        for s in sesiones:
            if s["clase"] == clase:
                nivel.append(s["ventanas"].mean(axis=(1, 2)))
                var.append(variacion(s["ventanas"]))
        ax.scatter(np.concatenate(nivel), np.concatenate(var), s=22, alpha=0.55, color=COLOR_CLASE[clase], label=clase, edgecolor="none")
    ax.set_yscale("log")
    ax.set_xlabel("Nivel absoluto de la ventana  →  cambia por sesión (deriva)")
    ax.set_ylabel("Variación dentro de la ventana (log)  →  movimiento")
    ax.legend(loc="upper left", markerscale=2.5)
    titulo(ax, "La 'huella de sesión': por qué el modelo hacía trampa",
           "En horizontal las clases se mezclan (cada nube es una sesión); en vertical el movimiento se separa")
    guardar(fig, carpeta, "08_huella_de_sesion.png")


def fig_umbral(carpeta, sesiones, umbral):
    """Distribución de la variación por clase final, con el umbral del baseline."""
    fig, ax = plt.subplots(figsize=(12, 6.5))
    sin_mov = np.concatenate([variacion(s["ventanas"]) for s in sesiones if s["clase"] in ("vacio", "quieto")])
    mov = np.concatenate([variacion(s["ventanas"]) for s in sesiones if s["clase"] == "movimiento"])
    bins = np.logspace(np.log10(min(sin_mov.min(), mov.min())), np.log10(max(sin_mov.max(), mov.max())), 45)
    ax.hist(sin_mov, bins=bins, color=AZUL, alpha=0.75, label="sin movimiento (%d ventanas)" % len(sin_mov))
    ax.hist(mov, bins=bins, color=AQUA, alpha=0.75, label="movimiento (%d ventanas)" % len(mov))
    if umbral is not None:
        ax.axvline(umbral, color=TEXTO, linestyle="--", linewidth=2)
        ax.text(umbral * 1.08, ax.get_ylim()[1] * 0.9, "umbral del\nbaseline", fontsize=13)
    ax.set_xscale("log")
    ax.set_xlabel("Variación de la ventana (escala log)")
    ax.set_ylabel("Nº de ventanas")
    ax.legend(loc="upper right")
    titulo(ax, "El baseline en una imagen: un solo umbral", "Funciona bien porque el movimiento sube la variación; falla donde las campanas se solapan")
    guardar(fig, carpeta, "09_umbral_baseline.png")


def fig_mano_quieta(carpeta, sesiones):
    fig, ax = plt.subplots(figsize=(12, 6.5))
    vac = np.concatenate([variacion(s["ventanas"]) for s in sesiones if s["clase"] == "vacio"])
    qui = np.concatenate([variacion(s["ventanas"]) for s in sesiones if s["clase"] == "quieto"])
    bins = np.logspace(np.log10(min(vac.min(), qui.min())), np.log10(max(vac.max(), qui.max())), 40)
    ax.hist(vac, bins=bins, color=AZUL, alpha=0.7, label="nada entre las placas")
    ax.hist(qui, bins=bins, color=NARANJA, alpha=0.7, label="mano quieta")
    ax.set_xscale("log")
    ax.set_xlabel("Variación de la ventana (escala log)")
    ax.set_ylabel("Nº de ventanas")
    ax.legend(loc="upper right")
    titulo(ax, "Límite físico: una mano quieta no se ve", "Las dos distribuciones se solapan casi por completo → ningún modelo puede separarlas")
    guardar(fig, carpeta, "10_limite_mano_quieta.png")


def caracteristicas_por_sesion(sesiones):
    feats = []
    etiquetas = []
    for s in sesiones:
        feats.append(comun.caracteristicas_lote(s["ventanas"], comun.FS_REMUESTREO))
        etiqueta = 1 if s["clase"] == "movimiento" else 0
        etiquetas.append(np.full(len(s["ventanas"]), etiqueta))
    return feats, etiquetas


def fig_curva_aprendizaje(carpeta, sesiones, repeticiones):
    """Acierto (dejando una sesión fuera) según cuántas sesiones por tipo se usan para entrenar."""
    feats, etiquetas = caracteristicas_por_sesion(sesiones)
    clases = [s["clase"] for s in sesiones]
    rng = np.random.RandomState(0)
    ks = [1, 2, 3, 4, 5]
    medias_rf = []
    medias_base = []
    for k in ks:
        aciertos_rf = []
        aciertos_base = []
        for prueba in range(len(sesiones)):
            for r in range(repeticiones):
                entrenar = []
                for clase in ("vacio", "quieto", "movimiento"):
                    candidatas = [i for i in range(len(sesiones)) if clases[i] == clase and i != prueba]
                    elegidas = rng.choice(candidatas, size=min(k, len(candidatas)), replace=False)
                    entrenar.extend(elegidas)
                Xtr = np.concatenate([feats[i] for i in entrenar])
                ytr = np.concatenate([etiquetas[i] for i in entrenar])
                rf = RandomForestClassifier(n_estimators=100, random_state=r, n_jobs=-1).fit(Xtr, ytr)
                aciertos_rf.append(rf.score(feats[prueba], etiquetas[prueba]))
                # baseline: umbral en el punto medio de las medianas de variación
                vtr = np.concatenate([variacion(sesiones[i]["ventanas"]) for i in entrenar])
                um = (np.median(vtr[ytr == 0]) + np.median(vtr[ytr == 1])) / 2
                pred = (variacion(sesiones[prueba]["ventanas"]) > um).astype(int)
                aciertos_base.append(np.mean(pred == etiquetas[prueba]))
        medias_rf.append(np.mean(aciertos_rf))
        medias_base.append(np.mean(aciertos_base))
        print("    k=%d sesiones/tipo: RF %.3f  baseline %.3f" % (k, medias_rf[-1], medias_base[-1]))
    fig, ax = plt.subplots(figsize=(12, 6.5))
    ax.plot(ks, np.array(medias_base) * 100, color=AZUL, linewidth=2.5, marker="o", markersize=10, label="Baseline (umbral)")
    ax.plot(ks, np.array(medias_rf) * 100, color=NARANJA, linewidth=2.5, marker="o", markersize=10, label="Random Forest")
    ax.text(ks[-1] + 0.08, medias_base[-1] * 100, "%.0f %%" % (medias_base[-1] * 100), color=TEXTO, va="center")
    ax.text(ks[-1] + 0.08, medias_rf[-1] * 100, "%.0f %%" % (medias_rf[-1] * 100), color=TEXTO, va="center")
    ax.set_xticks(ks)
    ax.set_xlim(0.7, 5.6)
    ax.set_xlabel("Sesiones de entrenamiento por tipo (vacío / quieto / movimiento)")
    ax.set_ylabel("Acierto en sesión nueva (%)")
    ax.legend(loc="lower right")
    titulo(ax, "¿Cuántos datos hacen falta?", "Curva de aprendizaje real: con más sesiones, el modelo de IA mejora más que el umbral")
    guardar(fig, carpeta, "11_curva_aprendizaje.png")


def fig_importancia(carpeta, ruta_rf):
    """Importancia de cada tipo de característica en el Random Forest entrenado."""
    modelo = joblib.load(ruta_rf)
    imp = modelo["modelo"].feature_importances_
    nombres = ["Varianza", "Velocidad\nde cambio"]
    for (f1, f2) in comun.BANDAS_HZ:
        nombres.append("FFT\n%.1f–%.1f Hz" % (f1, f2))
    num_sub = len(imp) // len(nombres)
    suma = [imp[i * num_sub:(i + 1) * num_sub].sum() * 100 for i in range(len(nombres))]
    fig, ax = plt.subplots(figsize=(12, 6.5))
    barras = ax.bar(nombres, suma, color=AZUL, width=0.6)
    for b, v in zip(barras, suma):
        ax.text(b.get_x() + b.get_width() / 2, v + 0.6, "%.0f %%" % v, ha="center")
    ax.set_ylabel("Importancia en el Random Forest (%)")
    titulo(ax, "¿En qué se fija el Random Forest?", "Suma de la importancia de las %d subportadoras para cada tipo de característica" % num_sub)
    guardar(fig, carpeta, "12_importancia_caracteristicas.png")


def fig_latencia(carpeta):
    modelos = ["Baseline", "Random Forest", "CNN"]
    dos = [91.7, 90.3, 92.4]
    uno = [87.5, 87.5, 88.5]
    x = np.arange(3)
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.bar(x - 0.18, dos, 0.34, color=AZUL, label="Ventana 2 s  (reacciona en ~2 s)")
    ax.bar(x + 0.18, uno, 0.34, color=NARANJA, label="Ventana 1 s  (reacciona en ~1 s)")
    for i in range(3):
        ax.text(x[i] - 0.18, dos[i] + 0.4, "%.1f" % dos[i], ha="center", fontsize=13)
        ax.text(x[i] + 0.18, uno[i] + 0.4, "%.1f" % uno[i], ha="center", fontsize=13)
    ax.set_xticks(x)
    ax.set_xticklabels(modelos)
    ax.set_ylim(80, 96)
    ax.set_ylabel("Acierto en test (%)  [eje desde 80]")
    ax.legend(loc="upper left")
    titulo(ax, "Latencia frente a precisión", "Con la mitad de ventana se pierden ~3–4 puntos pero la demo responde el doble de rápido")
    guardar(fig, carpeta, "13_latencia_vs_precision.png")


def main():
    parser = argparse.ArgumentParser(description="Genera las figuras del proceso para la presentación (datos reales).")
    comun.agregar_arg_config(parser)
    parser.add_argument("--salida", default="results/presentacion", help="carpeta de salida de los PNG")
    parser.add_argument("--repeticiones", type=int, default=3, help="repeticiones por punto de la curva de aprendizaje")
    args = parser.parse_args()

    cfg = comun.cargar_config(args.config)
    raiz = comun.RAIZ
    salida = raiz / args.salida
    salida.mkdir(parents=True, exist_ok=True)
    params = comun.cargar_params(comun.carpeta(cfg, "processed") / "preproc_params.npz")

    print("Cargando datos reales...")
    finales = cargar_ventanas(comun.carpeta(cfg, "raw"), cfg, params)
    intento1 = cargar_ventanas(raiz / "data" / "casa_intento1", cfg, params)
    descartadas = cargar_ventanas(raiz / "data" / "descartadas", cfg, params)
    print("  sesiones: final %d, intento 1 %d, descartadas %d" % (len(finales), len(intento1), len(descartadas)))

    umbral = None
    ruta_base = comun.carpeta(cfg, "results") / "baseline.joblib"
    if ruta_base.exists():
        base = joblib.load(ruta_base)
        if "umbrales" in base and len(base["umbrales"]) == 1:
            umbral = float(base["umbrales"][0])

    fig_evolucion(salida)
    fig_baudios(salida)
    fig_jitter(salida, finales)
    fig_subportadoras(salida, finales)
    fig_senal_cruda(salida, finales)
    if len(intento1) > 0:
        fig_calidad_intento1(salida, intento1, descartadas)
    fig_deriva(salida, finales)
    fig_huella(salida, finales)
    fig_umbral(salida, finales, umbral)
    fig_mano_quieta(salida, finales)
    print("  curva de aprendizaje (tarda un poco)...")
    fig_curva_aprendizaje(salida, finales, args.repeticiones)
    ruta_rf = comun.carpeta(cfg, "results") / "rf.joblib"
    if ruta_rf.exists():
        fig_importancia(salida, ruta_rf)
    fig_latencia(salida)
    print("Listo:", salida)


if __name__ == "__main__":
    main()
