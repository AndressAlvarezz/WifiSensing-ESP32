"""Experimento: ¿cómo cambian el acierto y el tiempo con el tamaño de la ventana?

Para cada ventana (por defecto 0,5 / 1 / 2 / 3 s), con el dataset de data/raw:
  - acierto dejando una sesión fuera (LOSO) del baseline (umbral) y del Random Forest
  - tiempo de inferencia del RF para UNA ventana (como en el visor)
  - tiempo de reacción aproximado de la demo (ventana + suavizado del visor)
Guarda results/experimento_ventanas.md y results/presentacion/15_experimento_ventanas.png.
La CNN se evalúa aparte con el pipeline completo (ver procedimiento.md), porque entrenarla 18 veces
por ventana tarda demasiado.

Uso:  python python/experimento_ventanas.py [--ventanas 0.5 1 2 3]
"""
import argparse
import time

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from sklearn.ensemble import RandomForestClassifier

import comun

AZUL = "#257de0"
NARANJA = "#f47230"
TEXTO = "#191919"
TEXTO_2 = "#666666"
SUAVIZADO_VISOR_S = 0.75  # voto entre 3 predicciones cada 0,25 s (viewer.py)


def construir_dataset(cfg, params, segundos):
    """Ventanas de todas las sesiones de data/raw con la duración pedida."""
    n = int(round(segundos * comun.FS_REMUESTREO))
    paso = max(1, int(round(n * (1.0 - cfg["ventana"]["solape"]))))
    lista_x = []
    lista_y = []
    lista_s = []
    rutas = comun.listar_sesiones(cfg)
    for i in range(len(rutas)):
        info = comun.parsear_nombre(rutas[i])
        clase = comun.clase_de_entrenamiento(cfg, info["clase"])
        ts, rssi, amps = comun.leer_sesion(rutas[i])
        ventanas = comun.ventanear(comun.aplicar_preprocesado(ts, amps, params), n, paso)
        lista_x.append(ventanas)
        lista_y.append(np.full(len(ventanas), cfg["clases"].index(clase)))
        lista_s.append(np.full(len(ventanas), i))
    return np.concatenate(lista_x), np.concatenate(lista_y), np.concatenate(lista_s)


def loso(X, y, ses):
    """Acierto dejando una sesión fuera: baseline (umbral de varianza) y Random Forest."""
    feats = comun.caracteristicas_lote(X, comun.FS_REMUESTREO)
    var = comun.puntuacion_varianza(X)
    pred_rf = np.zeros_like(y)
    pred_base = np.zeros_like(y)
    for s in np.unique(ses):
        test = ses == s
        rf = RandomForestClassifier(n_estimators=200, random_state=0, n_jobs=-1)
        rf.fit(feats[~test], y[~test])
        pred_rf[test] = rf.predict(feats[test])
        umbral = (np.median(var[(~test) & (y == 0)]) + np.median(var[(~test) & (y == 1)])) / 2
        pred_base[test] = (var[test] > umbral).astype(int)
    return np.mean(pred_base == y), np.mean(pred_rf == y)


def tiempo_una_ventana(X, y):
    """Mediana del tiempo de predecir UNA ventana con el RF (características + predicción)."""
    feats = comun.caracteristicas_lote(X, comun.FS_REMUESTREO)
    rf = RandomForestClassifier(n_estimators=200, random_state=0, n_jobs=1).fit(feats, y)
    tiempos = []
    for i in range(50):
        t0 = time.perf_counter()
        rf.predict(comun.caracteristicas_lote(X[i:i + 1], comun.FS_REMUESTREO))
        tiempos.append(time.perf_counter() - t0)
    return float(np.median(tiempos)) * 1000.0


def main():
    parser = argparse.ArgumentParser(description="Acierto y tiempos según el tamaño de la ventana (datos reales).")
    comun.agregar_arg_config(parser)
    parser.add_argument("--ventanas", type=float, nargs="+", default=[0.5, 1.0, 2.0, 3.0],
                        help="duraciones de ventana en segundos")
    args = parser.parse_args()
    cfg = comun.cargar_config(args.config)
    params = comun.cargar_params(comun.carpeta(cfg, "processed") / "preproc_params.npz")

    filas = []
    for seg in args.ventanas:
        X, y, ses = construir_dataset(cfg, params, seg)
        acc_base, acc_rf = loso(X, y, ses)
        ms = tiempo_una_ventana(X, y)
        reaccion = seg + SUAVIZADO_VISOR_S
        filas.append((seg, len(y), acc_base, acc_rf, ms, reaccion))
        print("ventana %.1f s: %d ventanas | LOSO baseline %.1f %% | RF %.1f %% | RF %.1f ms/ventana | reacción ~%.2f s"
              % (seg, len(y), acc_base * 100, acc_rf * 100, ms, reaccion))

    # Tabla
    res = comun.carpeta(cfg, "results")
    with open(res / "experimento_ventanas.md", "w", encoding="utf-8") as f:
        f.write("# Experimento: tamaño de ventana (datos reales, 18 sesiones, 2 clases)\n\n")
        f.write("Acierto dejando una sesión fuera (LOSO, 18 pliegues). Reacción ≈ ventana + suavizado del visor (0,75 s).\n\n")
        f.write("| Ventana | Nº ventanas | Baseline (LOSO) | Random Forest (LOSO) | RF ms/ventana | Reacción aprox. |\n")
        f.write("|---|---|---|---|---|---|\n")
        for seg, nv, ab, ar, ms, rc in filas:
            f.write("| %.1f s | %d | %.1f %% | %.1f %% | %.1f ms | %.2f s |\n" % (seg, nv, ab * 100, ar * 100, ms, rc))

    # Figura: dos paneles (acierto | reacción), nunca dos ejes Y en el mismo panel
    segs = [fila[0] for fila in filas]
    fig, ejes = plt.subplots(1, 2, figsize=(15, 6.2), gridspec_kw={"width_ratios": [1.6, 1]})
    ax = ejes[0]
    ax.plot(segs, [fila[2] * 100 for fila in filas], color=AZUL, linewidth=2.5, marker="o", markersize=10, label="Baseline (umbral)")
    ax.plot(segs, [fila[3] * 100 for fila in filas], color=NARANJA, linewidth=2.5, marker="o", markersize=10, label="Random Forest")
    for seg, nv, ab, ar, ms, rc in filas:
        ax.text(seg, ar * 100 + 0.8, "%.1f" % (ar * 100), ha="center", fontsize=12, color=TEXTO)
        ax.text(seg, ab * 100 - 1.6, "%.1f" % (ab * 100), ha="center", fontsize=12, color=TEXTO)
    ax.set_xticks(segs)
    ax.set_xlabel("Ventana (s)")
    ax.set_ylabel("Acierto en sesión nueva (%) [eje desde 70]")
    ax.set_ylim(70, 95)
    ax.legend(loc="lower right", frameon=False)
    ax.set_title("Acierto (dejando una sesión fuera)", loc="left", fontweight="bold")
    ax2 = ejes[1]
    ax2.bar([str(s) for s in segs], [fila[5] for fila in filas], color=AZUL, width=0.55)
    for i in range(len(filas)):
        ax2.text(i, filas[i][5] + 0.05, "~%.1f s" % filas[i][5], ha="center", fontsize=12)
    ax2.set_xlabel("Ventana (s)")
    ax2.set_ylabel("Tiempo de reacción de la demo (s)")
    ax2.set_title("Rapidez de la demo", loc="left", fontweight="bold")
    for a in ejes:
        a.spines["top"].set_visible(False)
        a.spines["right"].set_visible(False)
        a.grid(True, color="#e6e6e6")
    fig.suptitle("Tamaño de ventana: el acierto apenas cambia, la rapidez sí", x=0.06, ha="left",
                 fontsize=18, fontweight="bold")
    fig.tight_layout()
    salida = res / "presentacion"
    salida.mkdir(parents=True, exist_ok=True)
    fig.savefig(salida / "15_experimento_ventanas.png", dpi=150, bbox_inches="tight", facecolor="white")
    print("Guardado:", res / "experimento_ventanas.md", "y", salida / "15_experimento_ventanas.png")


if __name__ == "__main__":
    main()
