"""Baseline SIN IA: umbrales sobre la varianza temporal media de cada ventana.

Aprende un umbral entre cada par de clases (punto medio entre las medianas de varianza
ordenadas de menor a mayor). Guarda results/baseline[_sintetico].joblib.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import joblib
import numpy as np

import comun


def main():
    parser = argparse.ArgumentParser(description="Baseline de umbrales sobre la varianza")
    comun.agregar_arg_config(parser)
    comun.agregar_args_particion(parser)
    args = parser.parse_args()

    cfg = comun.cargar_config(args.config)
    ds = comun.cargar_dataset(comun.ruta_dataset(args, cfg))
    comun.aviso_sintetico(ds)
    idx_train, idx_test = comun.particion(ds, args.entrenar_lugar, args.probar_lugar,
                                          args.frac_test, args.semilla)
    print("Particion (" + comun.descripcion_particion(args) + "): train",
          len(idx_train), "test", len(idx_test))

    scores = comun.puntuacion_varianza(ds["X"][idx_train])
    y_train = ds["y"][idx_train]
    presentes = np.unique(y_train)
    modelo = comun.ajustar_baseline(scores, y_train, presentes)
    modelo["fs"] = ds["fs"]
    modelo["sintetico"] = ds["sintetico"]

    nombres = []
    for c in modelo["clases_ordenadas"]:
        nombres.append(cfg["clases"][c])
    print("Clases ordenadas por varianza:", nombres)
    print("Umbrales:", [round(u, 4) for u in modelo["umbrales"]])

    pred, conf = comun.predecir_lote(modelo, ds["X"][idx_test])
    print("Accuracy en test: {:.3f}".format(float((pred == ds["y"][idx_test]).mean())))

    salida = comun.carpeta(cfg, "results") / ("baseline" + comun.sufijo_sintetico(ds) + ".joblib")
    joblib.dump(modelo, salida)
    print("Guardado", salida)


if __name__ == "__main__":
    main()
