"""Modelo clasico: caracteristicas (varianza, energia, FFT por bandas) + Random Forest.

Guarda results/rf[_sintetico].joblib
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import joblib
from sklearn.ensemble import RandomForestClassifier

import comun


def main():
    parser = argparse.ArgumentParser(description="Random Forest sobre caracteristicas de la CSI")
    comun.agregar_arg_config(parser)
    comun.agregar_args_particion(parser)
    parser.add_argument("--arboles", type=int, default=200, help="numero de arboles")
    args = parser.parse_args()

    cfg = comun.cargar_config(args.config)
    ds = comun.cargar_dataset(comun.ruta_dataset(args, cfg))
    comun.aviso_sintetico(ds)
    idx_train, idx_test = comun.particion(ds, args.entrenar_lugar, args.probar_lugar,
                                          args.frac_test, args.semilla)
    print("Particion (" + comun.descripcion_particion(args) + "): train",
          len(idx_train), "test", len(idx_test))

    f_train = comun.caracteristicas_lote(ds["X"][idx_train], ds["fs"])
    f_test = comun.caracteristicas_lote(ds["X"][idx_test], ds["fs"])
    print("Caracteristicas por ventana:", f_train.shape[1])

    rf = RandomForestClassifier(n_estimators=args.arboles, random_state=args.semilla, n_jobs=-1)
    rf.fit(f_train, ds["y"][idx_train])
    acc = rf.score(f_test, ds["y"][idx_test])
    print("Accuracy en test: {:.3f}".format(acc))

    modelo = {"tipo": "rf", "modelo": rf, "fs": ds["fs"], "sintetico": ds["sintetico"]}
    salida = comun.carpeta(cfg, "results") / ("rf" + comun.sufijo_sintetico(ds) + ".joblib")
    joblib.dump(modelo, salida)
    print("Guardado", salida)


if __name__ == "__main__":
    main()
