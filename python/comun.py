"""Funciones comunes del proyecto WiFi Sensing (no se ejecuta solo).

Aqui estan: config, parseo de lineas serie, lectura de sesiones, preprocesado
(el MISMO para entrenar y para el visor en vivo), ventanas, caracteristicas,
particion train/test por sesion y carga/prediccion de modelos.
"""
import os
import re
from pathlib import Path

import numpy as np
import yaml

# Carpeta raiz del proyecto (la que contiene config.yaml)
RAIZ = Path(__file__).resolve().parent.parent

# Frecuencia a la que se remuestrean todas las sesiones (Hz)
FS_REMUESTREO = 100.0

# Bandas de frecuencia (Hz) para las caracteristicas FFT:
# respiracion, movimiento lento, paseo, saludo/brazos, rapido
BANDAS_HZ = [(0.1, 0.6), (0.6, 1.5), (1.5, 3.0), (3.0, 6.0), (6.0, 15.0)]

# Nombre de sesion: [sintetico_]<clase>_<lugar>_<AAAAMMDD-HHMM>.csv
PATRON_SESION = re.compile(r"^(sintetico_)?([a-z]+)_([a-z]+)_(\d{8}-\d{4})\.csv$")


# ---------------------------------------------------------------- config

def agregar_arg_config(parser):
    """Añade --config a un argparse."""
    parser.add_argument("--config", default=None,
                        help="ruta de config.yaml (por defecto el de la raiz del proyecto)")


def cargar_config(ruta=None):
    """Lee config.yaml y devuelve un diccionario."""
    if ruta is None:
        ruta_final = RAIZ / "config.yaml"
    else:
        ruta_final = Path(ruta)
        if not ruta_final.exists():
            ruta_final = RAIZ / ruta
    with open(ruta_final, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    return cfg


def carpeta(cfg, clave):
    """Devuelve la carpeta absoluta de cfg['rutas'][clave] (raw, processed, results)."""
    ruta = Path(cfg["rutas"][clave])
    if not ruta.is_absolute():
        ruta = RAIZ / ruta
    ruta.mkdir(parents=True, exist_ok=True)
    return ruta


def tamano_ventana(cfg, fs=FS_REMUESTREO):
    """Devuelve (muestras por ventana, paso entre ventanas) segun config."""
    n = int(round(cfg["ventana"]["segundos"] * fs))
    paso = int(round(n * (1.0 - cfg["ventana"]["solape"])))
    if paso < 1:
        paso = 1
    return n, paso


# ---------------------------------------------------------------- serie / sesiones

def parsear_linea(linea, num_sub):
    """Convierte una linea serie en (timestamp_us, rssi, amplitudes) o None.

    Solo vale si tiene EXACTAMENTE 2 + num_sub campos numericos.
    Los logs de arranque del ESP32 y las lineas cortadas devuelven None.
    """
    if isinstance(linea, bytes):
        linea = linea.decode("utf-8", errors="ignore")
    campos = linea.strip().split(",")
    if len(campos) != 2 + num_sub:
        return None
    try:
        valores = np.array([float(c) for c in campos], dtype=np.float64)
    except ValueError:
        return None
    if not np.all(np.isfinite(valores)):
        return None
    return valores[0], valores[1], valores[2:]


def cabecera_csv(num_sub):
    """Cabecera de los CSV de sesion."""
    nombres = ["a" + str(i) for i in range(num_sub)]
    return "timestamp_us,rssi," + ",".join(nombres)


def parsear_nombre(ruta):
    """De 'sintetico_caminando_casa_20260101-1200.csv' saca clase, lugar, sintetico.

    Devuelve un diccionario o None si el nombre no sigue el formato.
    """
    nombre = Path(ruta).name
    m = PATRON_SESION.match(nombre)
    if m is None:
        return None
    return {"sintetico": m.group(1) is not None, "clase": m.group(2),
            "lugar": m.group(3), "fecha": m.group(4)}


def clase_de_entrenamiento(cfg, clase_archivo):
    """Traduce la clase del nombre del archivo a la clase con la que se entrena.

    Usa 'agrupar_clases' de config.yaml (por ejemplo caminando -> movimiento).
    Si la clase no esta en esa tabla, se queda igual.
    """
    agrupar = cfg.get("agrupar_clases")
    if agrupar is None:
        return clase_archivo
    if clase_archivo in agrupar:
        return agrupar[clase_archivo]
    return clase_archivo


def clases_capturables(cfg):
    """Clases validas al capturar: las de entrenamiento y las que se agrupan."""
    lista = list(cfg["clases"])
    agrupar = cfg.get("agrupar_clases")
    if agrupar is not None:
        for clase in agrupar:
            if clase not in lista:
                lista.append(clase)
    return lista


def leer_sesion(ruta):
    """Lee un CSV de sesion. Devuelve (ts_us, rssi, amplitudes[N, num_sub])."""
    import pandas as pd
    tabla = pd.read_csv(ruta)
    tabla = tabla.dropna()
    datos = tabla.to_numpy(dtype=np.float64)
    return datos[:, 0], datos[:, 1], datos[:, 2:]


def listar_sesiones(cfg, modo="auto"):
    """Lista los CSV de data/raw. modo: auto | incluir | excluir | solo.

    auto: usa las reales; si no hay ninguna real, usa las sinteticas.
    """
    raw = carpeta(cfg, "raw")
    reales = []
    sinteticas = []
    for ruta in sorted(raw.glob("*.csv")):
        info = parsear_nombre(ruta)
        if info is None:
            print("AVISO: ignoro '" + ruta.name + "' (nombre fuera de formato)")
            continue
        clase = clase_de_entrenamiento(cfg, info["clase"])
        if clase not in cfg["clases"] or info["lugar"] not in cfg["lugares"]:
            print("AVISO: ignoro '" + ruta.name + "' (clase o lugar no esta en config.yaml)")
            continue
        if info["sintetico"]:
            sinteticas.append(ruta)
        else:
            reales.append(ruta)
    if modo == "excluir":
        return reales
    if modo == "solo":
        return sinteticas
    if modo == "incluir":
        return reales + sinteticas
    if len(reales) > 0:
        return reales
    return sinteticas


# ---------------------------------------------------------------- preprocesado

def remuestrear(ts_us, amps, fs=FS_REMUESTREO):
    """Interpola las amplitudes a una malla regular de fs Hz usando el timestamp."""
    ts = np.asarray(ts_us, dtype=np.float64)
    amps = np.asarray(amps, dtype=np.float64)
    if len(ts) < 2:
        return np.zeros((0, amps.shape[1]), dtype=np.float32)
    # Nos quedamos solo con timestamps estrictamente crecientes
    crece = np.concatenate([[True], np.diff(ts) > 0])
    ts = ts[crece]
    amps = amps[crece]
    if len(ts) < 2:
        return np.zeros((0, amps.shape[1]), dtype=np.float32)
    t = (ts - ts[0]) / 1e6
    n = int(np.floor(t[-1] * fs)) + 1
    malla = np.arange(n) / fs
    salida = np.empty((n, amps.shape[1]), dtype=np.float32)
    for j in range(amps.shape[1]):
        salida[:, j] = np.interp(malla, t, amps[:, j])
    return salida


def media_movil(x, k):
    """Filtro paso bajo: media movil de k muestras sobre el eje 0 (sin scipy)."""
    if k <= 1 or len(x) == 0:
        return x
    izq = k // 2
    der = k - 1 - izq
    relleno = np.pad(x, ((izq, der), (0, 0)), mode="edge")
    acumulado = np.cumsum(relleno, axis=0, dtype=np.float64)
    acumulado = np.vstack([np.zeros((1, x.shape[1])), acumulado])
    resultado = (acumulado[k:] - acumulado[:-k]) / k
    return resultado.astype(np.float32)


def calcular_params(lista_remuestreada, fs, suavizado, excluir, umbral_std, p_bajo, p_alto):
    """Calcula los parametros de preprocesado a partir de TODAS las sesiones.

    - validas: subportadoras con desviacion tipica > umbral_std (las nulas/guarda
      valen siempre 0 en el CSI del ESP32 y se descartan solas) menos 'excluir'.
    - lo/hi: percentiles p_bajo/p_alto por subportadora (recorte de outliers).
    - media/std: normalizacion z-score por subportadora (tras recorte y filtro).
    Devuelve un diccionario que se guarda en preproc_params.npz.
    """
    todo = np.concatenate(lista_remuestreada, axis=0)
    desviacion = todo.std(axis=0)
    validas = [j for j in range(todo.shape[1])
               if desviacion[j] > umbral_std and j not in excluir]
    validas = np.array(validas, dtype=np.int64)
    sub = todo[:, validas]
    lo = np.percentile(sub, p_bajo, axis=0)
    hi = np.percentile(sub, p_alto, axis=0)
    params = {"validas": validas, "lo": lo, "hi": hi,
              "media": np.zeros(len(validas)), "std": np.ones(len(validas)),
              "fs": float(fs), "suavizado": int(suavizado)}
    # Segunda pasada: media y std despues de recortar y suavizar
    partes = []
    for x in lista_remuestreada:
        partes.append(_limpiar(x, params))
    limpio = np.concatenate(partes, axis=0)
    params["media"] = limpio.mean(axis=0)
    params["std"] = np.maximum(limpio.std(axis=0), 1e-3)
    return params


def _limpiar(x_remuestreado, params):
    """Selecciona subportadoras validas, recorta outliers y suaviza."""
    x = x_remuestreado[:, params["validas"]]
    x = np.clip(x, params["lo"], params["hi"])
    x = media_movil(x, params["suavizado"])
    return x


def aplicar_preprocesado(ts_us, amps, params):
    """Preprocesado completo de una tira de paquetes. Lo usan preprocess.py y viewer.py.

    remuestreo a fs Hz -> subportadoras validas -> recorte -> media movil -> z-score.
    Devuelve un array (tiempo, subportadoras_validas) float32.
    """
    x = remuestrear(ts_us, amps, params["fs"])
    x = _limpiar(x, params)
    x = (x - params["media"]) / params["std"]
    return x.astype(np.float32)


def guardar_params(params, ruta):
    np.savez(ruta, **params)


def cargar_params(ruta):
    datos = np.load(ruta)
    params = {"validas": datos["validas"], "lo": datos["lo"], "hi": datos["hi"],
              "media": datos["media"], "std": datos["std"],
              "fs": float(datos["fs"]), "suavizado": int(datos["suavizado"])}
    return params


def ventanear(x, n, paso):
    """Corta x (tiempo, sub) en ventanas (W, n, sub) de n muestras con salto 'paso'."""
    if len(x) < n:
        return np.zeros((0, n, x.shape[1]), dtype=np.float32)
    inicios = range(0, len(x) - n + 1, paso)
    lista = []
    for i in inicios:
        lista.append(x[i:i + n])
    return np.stack(lista).astype(np.float32)


# ---------------------------------------------------------------- dataset y particion

def cargar_dataset(ruta):
    """Carga dataset.npz como diccionario normal."""
    d = np.load(ruta, allow_pickle=False)
    ds = {"X": d["X"], "y": d["y"], "sesion": d["sesion"], "lugar": d["lugar"],
          "sesion_nombres": d["sesion_nombres"], "sintetico": bool(d["sintetico"]),
          "fs": float(d["fs"])}
    return ds


def sufijo_sintetico(ds):
    """'_sintetico' si el dataset viene de sesiones falsas (va en los nombres de archivo)."""
    if ds["sintetico"]:
        return "_sintetico"
    return ""


def aviso_sintetico(ds):
    if ds["sintetico"]:
        print("*** AVISO: dataset SINTETICO (datos falsos). Estas metricas NO son reales. ***")


def agregar_args_particion(parser):
    """Argumentos de la particion train/test, iguales en baseline, classic, cnn y evaluate."""
    parser.add_argument("--dataset", default=None, help="ruta de dataset.npz")
    parser.add_argument("--semilla", type=int, default=42, help="semilla de la particion")
    parser.add_argument("--frac-test", type=float, default=0.25,
                        help="fraccion de sesiones (por clase) para test")
    parser.add_argument("--entrenar-lugar", default=None,
                        help="domain shift: entrenar solo con este lugar (ej. casa)")
    parser.add_argument("--probar-lugar", default=None,
                        help="domain shift: probar solo en este lugar (ej. aula)")


def ruta_dataset(args, cfg):
    if args.dataset is not None:
        return Path(args.dataset)
    return carpeta(cfg, "processed") / "dataset.npz"


def dividir_por_sesion(y, sesion, indices, frac_test, semilla):
    """Divide 'indices' en (train, test) SIN mezclar ventanas de una misma sesion.

    Para cada clase se barajan sus sesiones (semilla fija) y una fraccion va a test.
    Si una clase solo tiene 1 sesion, va entera a train.
    """
    rng = np.random.RandomState(semilla)
    y_sub = y[indices]
    ses_sub = sesion[indices]
    sesiones_test = []
    for clase in np.unique(y_sub):
        ses_clase = np.unique(ses_sub[y_sub == clase])
        ses_clase = rng.permutation(ses_clase)
        if len(ses_clase) < 2:
            continue
        n_test = int(round(len(ses_clase) * frac_test))
        if n_test < 1:
            n_test = 1
        if n_test > len(ses_clase) - 1:
            n_test = len(ses_clase) - 1
        sesiones_test.extend(ses_clase[:n_test].tolist())
    es_test = np.isin(ses_sub, sesiones_test)
    return indices[~es_test], indices[es_test]


def particion(ds, entrenar_lugar, probar_lugar, frac_test, semilla):
    """Particion train/test por sesion, UNICA para los tres modelos.

    Con --entrenar-lugar y --probar-lugar: train = ese lugar, test = el otro lugar.
    """
    todos = np.arange(len(ds["y"]))
    if entrenar_lugar is not None or probar_lugar is not None:
        if entrenar_lugar is None or probar_lugar is None:
            raise ValueError("hay que dar --entrenar-lugar y --probar-lugar a la vez")
        idx_train = todos[ds["lugar"] == entrenar_lugar]
        idx_test = todos[ds["lugar"] == probar_lugar]
        if len(idx_train) == 0 or len(idx_test) == 0:
            raise ValueError("no hay ventanas para esos lugares en el dataset")
        return idx_train, idx_test
    return dividir_por_sesion(ds["y"], ds["sesion"], todos, frac_test, semilla)


def descripcion_particion(args):
    if args.entrenar_lugar is not None:
        return "entrenar en " + args.entrenar_lugar + ", probar en " + args.probar_lugar
    return "por sesion, " + str(int(args.frac_test * 100)) + " % de sesiones a test, semilla " + str(args.semilla)


# ---------------------------------------------------------------- caracteristicas

def puntuacion_varianza(X):
    """Baseline: varianza temporal media (sobre subportadoras) de cada ventana."""
    var_tiempo = X.var(axis=1)
    return var_tiempo.mean(axis=1)


def entrada_cnn(X):
    """Prepara ventanas (W, n, sub) para la CNN: (W, n, sub, 1).

    Resta a cada subportadora su media dentro de la ventana, para que la red solo vea
    los CAMBIOS (movimiento) y no el nivel absoluto, que varia entre sesiones.
    La usan cnn.py (entrenar), evaluate.py (Grad-CAM) y predecir() (visor), siempre igual.
    """
    centrado = X - X.mean(axis=1, keepdims=True)
    return centrado[..., None].astype(np.float32)


def caracteristicas_lote(X, fs):
    """Caracteristicas por ventana: por subportadora varianza, velocidad de cambio y potencia FFT por bandas.

    Todas miden MOVIMIENTO (cambios dentro de la ventana), ninguna el nivel absoluto de la senal:
    el nivel cambia de una sesion a otra (deriva) y el modelo aprenderia "que sesion es" en vez
    de "que pasa". Antes habia una "energia" = media de X^2 que hacia justo eso (ver procedimiento.md).

    X: (W, n, sub). Devuelve (W, sub * (2 + len(BANDAS_HZ))).
    """
    n = X.shape[1]
    varianza = X.var(axis=1)
    # Velocidad de cambio: media del valor absoluto de la diferencia entre muestras seguidas
    velocidad = np.abs(np.diff(X, axis=1)).mean(axis=1)
    centrado = X - X.mean(axis=1, keepdims=True)
    hann = np.hanning(n)[None, :, None]
    espectro = np.abs(np.fft.rfft(centrado * hann, axis=1)) ** 2 / n
    freqs = np.fft.rfftfreq(n, 1.0 / fs)
    partes = [varianza, velocidad]
    for (f1, f2) in BANDAS_HZ:
        sel = (freqs >= f1) & (freqs < f2)
        potencia = espectro[:, sel, :].sum(axis=1)
        partes.append(np.log1p(potencia))
    return np.concatenate(partes, axis=1).astype(np.float32)


# ---------------------------------------------------------------- modelos

def ajustar_baseline(scores, y, clases_presentes):
    """Aprende umbrales: ordena las clases por varianza mediana y usa los puntos medios."""
    medianas = []
    for c in clases_presentes:
        medianas.append(float(np.median(scores[y == c])))
    orden = np.argsort(medianas)
    clases_ordenadas = [int(clases_presentes[i]) for i in orden]
    meds = [medianas[i] for i in orden]
    umbrales = []
    huecos = []
    for i in range(len(meds) - 1):
        umbrales.append((meds[i] + meds[i + 1]) / 2.0)
        huecos.append(meds[i + 1] - meds[i])
    if len(huecos) > 0:
        escala = max(min(huecos) / 2.0, 1e-9)
    else:
        escala = 1.0
    return {"tipo": "baseline", "clases_ordenadas": clases_ordenadas,
            "umbrales": umbrales, "medianas": meds, "escala": escala}


def cargar_modelo(ruta, cfg):
    """Carga .joblib (baseline / RF) o .keras (CNN). Devuelve un diccionario con 'tipo'."""
    ruta = str(ruta)
    if ruta.endswith(".joblib"):
        import joblib
        return joblib.load(ruta)
    if ruta.endswith(".keras"):
        os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
        from tensorflow import keras
        red = keras.models.load_model(ruta)
        return {"tipo": "cnn", "modelo": red, "fs": FS_REMUESTREO}
    raise ValueError("formato de modelo no soportado (usa .joblib o .keras): " + ruta)


def predecir_lote(modelo, X):
    """Predice un lote de ventanas (W, n, sub). Devuelve (indices_de_clase, confianza)."""
    tipo = modelo["tipo"]
    if tipo == "baseline":
        scores = puntuacion_varianza(X)
        umbrales = np.array(modelo["umbrales"])
        orden = modelo["clases_ordenadas"]
        preds = []
        confs = []
        for s in scores:
            pos = int(np.searchsorted(umbrales, s))
            preds.append(orden[pos])
            if len(umbrales) == 0:
                confs.append(1.0)
            else:
                dist = float(np.min(np.abs(umbrales - s)))
                confs.append(0.5 + 0.5 * min(1.0, dist / modelo["escala"]))
        return np.array(preds), np.array(confs)
    if tipo == "rf":
        feats = caracteristicas_lote(X, modelo["fs"])
        prob = modelo["modelo"].predict_proba(feats)
        clases = modelo["modelo"].classes_
        mejor = prob.argmax(axis=1)
        return clases[mejor].astype(int), prob.max(axis=1)
    if tipo == "cnn":
        prob = modelo["modelo"](entrada_cnn(X), training=False).numpy()
        return prob.argmax(axis=1), prob.max(axis=1)
    raise ValueError("tipo de modelo desconocido: " + str(tipo))
