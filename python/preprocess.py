"""Preprocesado: sesiones CSV -> data/processed/dataset.npz (+ preproc_params.npz).

Pasos por sesion: remuestreo a 100 Hz por timestamp -> quitar subportadoras nulas
(desviacion ~0) -> recorte de outliers por percentiles -> media movil (paso bajo)
-> z-score por subportadora -> ventanas de 2 s con solape del 50 %.
Los parametros (subportadoras, limites, media, std) se guardan en preproc_params.npz
para que viewer.py aplique exactamente lo mismo en vivo.

Uso: python python/preprocess.py [--sinteticos auto|incluir|excluir|solo]
"""
import argparse

import numpy as np

import comun


def main():
    parser = argparse.ArgumentParser(description="Preprocesa data/raw -> data/processed/dataset.npz")
    comun.agregar_arg_config(parser)
    parser.add_argument("--sinteticos", default="auto",
                        choices=["auto", "incluir", "excluir", "solo"],
                        help="auto = usa las reales y solo si no hay ninguna usa las sinteticas")
    parser.add_argument("--fs", type=float, default=comun.FS_REMUESTREO,
                        help="frecuencia de remuestreo en Hz (por defecto 100)")
    parser.add_argument("--suavizado", type=int, default=5,
                        help="muestras de la media movil (5 a 100 Hz = 50 ms)")
    parser.add_argument("--umbral-std", type=float, default=0.05,
                        help="subportadoras con desviacion tipica menor se descartan (nulas)")
    parser.add_argument("--excluir", type=int, nargs="*", default=[],
                        help="indices de subportadora a descartar a mano")
    parser.add_argument("--percentil-bajo", type=float, default=0.5, help="recorte inferior (%%)")
    parser.add_argument("--percentil-alto", type=float, default=99.5, help="recorte superior (%%)")
    parser.add_argument("--salida", default=None, help="carpeta de salida (por defecto rutas.processed)")
    args = parser.parse_args()

    cfg = comun.cargar_config(args.config)
    rutas = comun.listar_sesiones(cfg, args.sinteticos)
    if len(rutas) == 0:
        raise SystemExit("No hay sesiones en data/raw. Captura con capture.py o genera con make_synthetic.py")

    # Pasada 1: leer y remuestrear todas las sesiones
    infos = []
    remuestreadas = []
    for ruta in rutas:
        info = comun.parsear_nombre(ruta)
        ts, rssi, amps = comun.leer_sesion(ruta)
        if amps.shape[1] != cfg["csi"]["num_subportadoras"]:
            print("AVISO: ignoro", ruta.name, "(num. de subportadoras distinto al de config)")
            continue
        x = comun.remuestrear(ts, amps, args.fs)
        if len(x) == 0:
            print("AVISO: sesion vacia", ruta.name)
            continue
        infos.append((ruta, info))
        remuestreadas.append(x)

    # Parametros globales de limpieza/normalizacion
    params = comun.calcular_params(remuestreadas, args.fs, args.suavizado, args.excluir,
                                   args.umbral_std, args.percentil_bajo, args.percentil_alto)
    print("Subportadoras validas:", len(params["validas"]), "de",
          cfg["csi"]["num_subportadoras"])

    # Pasada 2: preprocesado (la MISMA funcion que usa el visor) y ventanas
    n, paso = comun.tamano_ventana(cfg, args.fs)
    lista_x = []
    lista_y = []
    lista_ses = []
    lista_lugar = []
    nombres = []
    hay_sintetico = False
    for i in range(len(infos)):
        ruta, info = infos[i]
        ts, rssi, amps = comun.leer_sesion(ruta)
        x = comun.aplicar_preprocesado(ts, amps, params)
        ventanas = comun.ventanear(x, n, paso)
        print("  " + ruta.name + ": " + str(len(ventanas)) + " ventanas")
        if len(ventanas) == 0:
            continue
        lista_x.append(ventanas)
        # La clase del archivo puede agruparse (caminando -> movimiento), ver config.yaml
        clase = comun.clase_de_entrenamiento(cfg, info["clase"])
        etiqueta = cfg["clases"].index(clase)
        lista_y.append(np.full(len(ventanas), etiqueta, dtype=np.int64))
        lista_ses.append(np.full(len(ventanas), len(nombres), dtype=np.int64))
        lista_lugar.extend([info["lugar"]] * len(ventanas))
        nombres.append(ruta.name)
        if info["sintetico"]:
            hay_sintetico = True

    X = np.concatenate(lista_x, axis=0)
    y = np.concatenate(lista_y)
    sesion = np.concatenate(lista_ses)
    lugar = np.array(lista_lugar)

    salida = comun.carpeta(cfg, "processed") if args.salida is None else comun.Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(salida / "dataset.npz", X=X, y=y, sesion=sesion, lugar=lugar,
                        sesion_nombres=np.array(nombres), sintetico=np.array(hay_sintetico),
                        fs=np.array(args.fs))
    comun.guardar_params(params, salida / "preproc_params.npz")
    print("Guardado", salida / "dataset.npz", "X", X.shape)
    for c in range(len(cfg["clases"])):
        print("  " + cfg["clases"][c] + ": " + str(int((y == c).sum())) + " ventanas")
    if hay_sintetico:
        print("*** AVISO: el dataset incluye sesiones SINTETICAS: los resultados llevaran '_sintetico' ***")


if __name__ == "__main__":
    main()
