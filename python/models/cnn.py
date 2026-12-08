"""CNN pequeña en Keras sobre la cascada (tiempo x subportadoras x 1).

Arquitectura: 3 bloques Conv2D + MaxPool, pooling global y 2 capas Dense.
La ultima conv se llama 'ultima_conv' (la usa Grad-CAM en evaluate.py).
Guarda results/cnn[_sintetico].keras
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")

import numpy as np

import comun


def construir_cnn(forma_entrada, num_clases):
    """Crea la CNN (API funcional para poder hacer Grad-CAM)."""
    from tensorflow import keras
    from tensorflow.keras import layers

    entrada = keras.Input(shape=forma_entrada)
    x = layers.Conv2D(8, (3, 3), padding="same", activation="relu")(entrada)
    x = layers.MaxPooling2D((2, 2))(x)
    x = layers.Conv2D(16, (3, 3), padding="same", activation="relu")(x)
    x = layers.MaxPooling2D((2, 2))(x)
    x = layers.Conv2D(32, (3, 3), padding="same", activation="relu", name="ultima_conv")(x)
    x = layers.MaxPooling2D((2, 2))(x)
    x = layers.GlobalAveragePooling2D()(x)
    x = layers.Dense(32, activation="relu")(x)
    x = layers.Dropout(0.3)(x)
    salida = layers.Dense(num_clases, activation="softmax")(x)
    modelo = keras.Model(entrada, salida)
    modelo.compile(optimizer="adam", loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    return modelo


def main():
    parser = argparse.ArgumentParser(description="Entrena la CNN pequeña sobre la cascada")
    comun.agregar_arg_config(parser)
    comun.agregar_args_particion(parser)
    parser.add_argument("--epocas", type=int, default=30, help="maximo de epocas")
    parser.add_argument("--batch", type=int, default=32, help="tamaño de lote")
    parser.add_argument("--paciencia", type=int, default=5, help="epocas sin mejorar para parar")
    args = parser.parse_args()

    from tensorflow import keras
    keras.utils.set_random_seed(args.semilla)

    cfg = comun.cargar_config(args.config)
    ds = comun.cargar_dataset(comun.ruta_dataset(args, cfg))
    comun.aviso_sintetico(ds)
    idx_train, idx_test = comun.particion(ds, args.entrenar_lugar, args.probar_lugar,
                                          args.frac_test, args.semilla)
    print("Particion (" + comun.descripcion_particion(args) + "): train",
          len(idx_train), "test", len(idx_test))

    # Validacion para el early stopping: sesiones apartadas del train (sin mezclar sesiones)
    idx_fit, idx_val = comun.dividir_por_sesion(ds["y"], ds["sesion"], idx_train, 0.2, args.semilla)
    if len(idx_val) == 0 or len(idx_fit) == 0:
        rng = np.random.RandomState(args.semilla)
        mezcla = rng.permutation(idx_train)
        corte = int(len(mezcla) * 0.8)
        idx_fit, idx_val = mezcla[:corte], mezcla[corte:]
        print("AVISO: pocas sesiones, validacion con ventanas al azar")

    X = ds["X"]
    y = ds["y"]
    modelo = construir_cnn((X.shape[1], X.shape[2], 1), len(cfg["clases"]))
    modelo.summary()

    parada = keras.callbacks.EarlyStopping(monitor="val_loss", patience=args.paciencia,
                                           restore_best_weights=True)
    modelo.fit(comun.entrada_cnn(X[idx_fit]), y[idx_fit],
               validation_data=(comun.entrada_cnn(X[idx_val]), y[idx_val]),
               epochs=args.epocas, batch_size=args.batch, callbacks=[parada], verbose=2)

    perdida, acc = modelo.evaluate(comun.entrada_cnn(X[idx_test]), y[idx_test], verbose=0)
    print("Accuracy en test: {:.3f}".format(acc))

    salida = comun.carpeta(cfg, "results") / ("cnn" + comun.sufijo_sintetico(ds) + ".keras")
    modelo.save(salida)
    print("Guardado", salida)


if __name__ == "__main__":
    main()
