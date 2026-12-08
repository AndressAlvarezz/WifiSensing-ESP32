"""Evaluacion: accuracy, matrices de confusion, tiempos, PCA 2D, cascadas y Grad-CAM.

Usa la MISMA particion que los modelos: pasa los mismos --entrenar-lugar/--probar-lugar/--semilla.
Genera en results/: confusion_<modelo>.png, comparativa.md, pca_2d.png,
cascada_vacio_vs_caminando.png y gradcam_<clase>.png (con sufijo _sintetico si el dataset lo es).
"""
import argparse
import os
import time

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import matplotlib
import numpy as np

import comun

NOMBRES_MODELO = {"baseline": "Baseline (varianza)", "rf": "Random Forest", "cnn": "CNN"}
EXTENSION = {"baseline": ".joblib", "rf": ".joblib", "cnn": ".keras"}


def configurar_estilo(plt):
    """Fondo blanco y letras grandes para las diapositivas."""
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "savefig.facecolor": "white", "font.size": 16,
                         "axes.titlesize": 18, "axes.labelsize": 16})


def guardar(fig, plt, ruta):
    fig.savefig(ruta, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print("  figura:", ruta)


def matriz_confusion(y_real, y_pred, n_clases):
    m = np.zeros((n_clases, n_clases), dtype=int)
    for r, p in zip(y_real, y_pred):
        m[r, p] += 1
    return m


def dibujar_confusion(plt, matriz, nombres, titulo, ruta):
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.imshow(matriz, cmap="Blues")
    ax.set_xticks(range(len(nombres)))
    ax.set_yticks(range(len(nombres)))
    ax.set_xticklabels(nombres, rotation=30)
    ax.set_yticklabels(nombres)
    ax.set_xlabel("Predicha")
    ax.set_ylabel("Real")
    ax.set_title(titulo)
    maximo = max(matriz.max(), 1)
    for i in range(len(nombres)):
        for j in range(len(nombres)):
            color = "white" if matriz[i, j] > maximo / 2 else "black"
            ax.text(j, i, str(matriz[i, j]), ha="center", va="center", color=color)
    guardar(fig, plt, ruta)


def medir_tiempo(modelo, X, repeticiones=30):
    """Tiempo medio (ms) de inferencia de UNA ventana (incluye las caracteristicas)."""
    n = min(repeticiones, len(X))
    comun.predecir_lote(modelo, X[:1])  # calentamiento
    t0 = time.perf_counter()
    for i in range(n):
        comun.predecir_lote(modelo, X[i:i + 1])
    return (time.perf_counter() - t0) / n * 1000.0


def figura_pca(plt, ds, cfg, ruta):
    from sklearn.decomposition import PCA
    from sklearn.preprocessing import StandardScaler
    feats = comun.caracteristicas_lote(ds["X"], ds["fs"])
    feats = StandardScaler().fit_transform(feats)
    puntos = PCA(n_components=2, random_state=0).fit_transform(feats)
    fig, ax = plt.subplots(figsize=(9, 7))
    for c in range(len(cfg["clases"])):
        sel = ds["y"] == c
        if sel.any():
            ax.scatter(puntos[sel, 0], puntos[sel, 1], s=14, alpha=0.6, label=cfg["clases"][c])
    ax.set_xlabel("Componente 1")
    ax.set_ylabel("Componente 2")
    ax.set_title("PCA 2D de las caracteristicas")
    ax.legend(markerscale=2)
    guardar(fig, plt, ruta)


def ventana_de_clase(ds, clase_idx, indices=None):
    """Devuelve la ventana central de la clase (opcionalmente dentro de 'indices') o None."""
    candidatos = np.where(ds["y"] == clase_idx)[0]
    if indices is not None:
        candidatos = np.intersect1d(candidatos, indices)
    if len(candidatos) == 0:
        return None
    return candidatos[len(candidatos) // 2]


def figura_cascadas(plt, ds, cfg, ruta):
    """Cascada (subportadoras x tiempo) de vacio y caminando lado a lado."""
    # Primera clase (vacio) frente a la ultima (movimiento, o caminando con 4 clases)
    nombres = [cfg["clases"][0], cfg["clases"][-1]]
    fig, ejes = plt.subplots(1, 2, figsize=(14, 6), sharey=True)
    hay = False
    for ax, nombre in zip(ejes, nombres):
        if nombre not in cfg["clases"]:
            continue
        i = ventana_de_clase(ds, cfg["clases"].index(nombre))
        if i is None:
            ax.set_title(nombre + " (sin datos)")
            continue
        hay = True
        ventana = ds["X"][i]
        ax.imshow(ventana.T, aspect="auto", cmap="viridis", vmin=-3, vmax=3,
                  extent=[0, ventana.shape[0] / ds["fs"], ventana.shape[1], 0])
        ax.set_title(nombre)
        ax.set_xlabel("Tiempo (s)")
    ejes[0].set_ylabel("Subportadora")
    if hay:
        guardar(fig, plt, ruta)
    else:
        plt.close(fig)


def gradcam(modelo_keras, ventana):
    """Mapa Grad-CAM (tiempo, sub) de la clase predicha sobre la ultima conv."""
    import tensorflow as tf
    capa = modelo_keras.get_layer("ultima_conv")
    grad_modelo = tf.keras.Model(modelo_keras.inputs, [capa.output, modelo_keras.output])
    entrada = tf.convert_to_tensor(comun.entrada_cnn(ventana[None]))
    with tf.GradientTape() as cinta:
        mapas, salida = grad_modelo(entrada)
        clase = int(tf.argmax(salida[0]))
        valor = salida[:, clase]
    grads = cinta.gradient(valor, mapas)
    pesos = tf.reduce_mean(grads, axis=(1, 2))
    cam = tf.reduce_sum(mapas * pesos[:, None, None, :], axis=-1)[0]
    cam = tf.nn.relu(cam).numpy()
    if cam.max() > 0:
        cam = cam / cam.max()
    # Escala el mapa al tamaño de la ventana
    t_dest, s_dest = ventana.shape
    filas = np.linspace(0, cam.shape[0] - 1, t_dest)
    cols = np.linspace(0, cam.shape[1] - 1, s_dest)
    cam_grande = np.empty((t_dest, s_dest))
    # Interpolacion bilineal simple en dos pasos (primero tiempo, luego subportadoras)
    paso1 = np.empty((t_dest, cam.shape[1]))
    for j in range(cam.shape[1]):
        paso1[:, j] = np.interp(filas, np.arange(cam.shape[0]), cam[:, j])
    for i in range(t_dest):
        cam_grande[i] = np.interp(cols, np.arange(cam.shape[1]), paso1[i])
    return cam_grande, clase


def figuras_gradcam(plt, modelo_cnn, ds, cfg, indices_test, carpeta_res, sufijo):
    for c in range(len(cfg["clases"])):
        i = ventana_de_clase(ds, c, indices_test)
        if i is None:
            i = ventana_de_clase(ds, c)
        if i is None:
            continue
        ventana = ds["X"][i]
        cam, pred = gradcam(modelo_cnn, ventana)
        fig, ejes = plt.subplots(1, 2, figsize=(14, 6), sharey=True)
        extent = [0, ventana.shape[0] / ds["fs"], ventana.shape[1], 0]
        ejes[0].imshow(ventana.T, aspect="auto", cmap="viridis", vmin=-3, vmax=3, extent=extent)
        ejes[0].set_title("Cascada real: " + cfg["clases"][c])
        ejes[1].imshow(ventana.T, aspect="auto", cmap="gray", vmin=-3, vmax=3, extent=extent)
        ejes[1].imshow(cam.T, aspect="auto", cmap="jet", alpha=0.5, extent=extent)
        ejes[1].set_title("Grad-CAM (predice: " + cfg["clases"][pred] + ")")
        for ax in ejes:
            ax.set_xlabel("Tiempo (s)")
        ejes[0].set_ylabel("Subportadora")
        guardar(fig, plt, carpeta_res / ("gradcam_" + cfg["clases"][c] + sufijo + ".png"))


def main():
    parser = argparse.ArgumentParser(description="Evalua y compara los modelos entrenados")
    comun.agregar_arg_config(parser)
    comun.agregar_args_particion(parser)
    parser.add_argument("--sin-pantalla", action="store_true", help="fuerza el backend Agg (sin ventanas)")
    args = parser.parse_args()

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    configurar_estilo(plt)

    cfg = comun.cargar_config(args.config)
    ds = comun.cargar_dataset(comun.ruta_dataset(args, cfg))
    comun.aviso_sintetico(ds)
    sufijo = comun.sufijo_sintetico(ds)
    res = comun.carpeta(cfg, "results")
    idx_train, idx_test = comun.particion(ds, args.entrenar_lugar, args.probar_lugar,
                                          args.frac_test, args.semilla)
    X_test = ds["X"][idx_test]
    y_test = ds["y"][idx_test]
    print("Test:", len(idx_test), "ventanas (" + comun.descripcion_particion(args) + ")")

    nombres_clases = cfg["clases"]
    filas = []
    modelo_cnn = None
    for clave in ["baseline", "rf", "cnn"]:
        ruta = res / (clave + sufijo + EXTENSION[clave])
        if not ruta.exists():
            print("(no existe " + ruta.name + ", me lo salto)")
            continue
        modelo = comun.cargar_modelo(ruta, cfg)
        if clave == "cnn":
            modelo_cnn = modelo["modelo"]
        pred, conf = comun.predecir_lote(modelo, X_test)
        acc = float((pred == y_test).mean())
        ms = medir_tiempo(modelo, X_test)
        print("  " + NOMBRES_MODELO[clave] + ": accuracy {:.3f}, {:.2f} ms/ventana".format(acc, ms))
        filas.append((NOMBRES_MODELO[clave], acc, ms))
        matriz = matriz_confusion(y_test, pred, len(nombres_clases))
        dibujar_confusion(plt, matriz, nombres_clases,
                          NOMBRES_MODELO[clave] + " (acc {:.2f})".format(acc),
                          res / ("confusion_" + clave + sufijo + ".png"))

    # Tabla comparativa en Markdown
    lineas = ["# Comparativa de modelos", ""]
    if ds["sintetico"]:
        lineas.append("**ATENCION: resultados con datos SINTETICOS (falsos). No son metricas reales.**")
        lineas.append("")
    lineas.append("Particion: " + comun.descripcion_particion(args) + ". Ventanas de test: " + str(len(idx_test)))
    lineas.append("")
    lineas.append("| Modelo | Accuracy | ms por ventana |")
    lineas.append("|---|---|---|")
    for (nombre, acc, ms) in filas:
        lineas.append("| " + nombre + " | {:.3f} | {:.2f} |".format(acc, ms))
    ruta_md = res / ("comparativa" + sufijo + ".md")
    with open(ruta_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas) + "\n")
    print("  tabla:", ruta_md)

    figura_pca(plt, ds, cfg, res / ("pca_2d" + sufijo + ".png"))
    nombre_cascada = "cascada_" + cfg["clases"][0] + "_vs_" + cfg["clases"][-1]
    figura_cascadas(plt, ds, cfg, res / (nombre_cascada + sufijo + ".png"))
    if modelo_cnn is not None:
        figuras_gradcam(plt, modelo_cnn, ds, cfg, idx_test, res, sufijo)
    else:
        print("(sin CNN: no hay Grad-CAM)")


if __name__ == "__main__":
    main()
