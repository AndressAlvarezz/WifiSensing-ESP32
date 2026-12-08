"""Genera sesiones FALSAS (sinteticas) para probar el pipeline sin placas.

*** AVISO: estos datos NO son CSI real. Los archivos empiezan por 'sintetico_' ***
*** y cualquier metrica o figura calculada con ellos lleva '_sintetico'.      ***
Sirve solo para comprobar que captura -> preprocesado -> modelos -> evaluacion funciona.
Para borrarlos: elimina data/raw/sintetico_*.csv (y data/processed, results/*sintetico*).

Uso: python python/make_synthetic.py --sesiones-por-clase 3 --segundos 60
"""
import argparse
from datetime import datetime, timedelta

import numpy as np

import comun

# Subportadoras nulas/guarda tipicas del LLTF (valen 0 en el CSI real)
NULAS = [0, 1, 2, 3, 4, 5, 32, 59, 60, 61, 62, 63]


def perfil_base(lugar, num_sub):
    """Amplitud media por subportadora; distinta para cada lugar (simula domain shift)."""
    idx = np.arange(num_sub)
    if lugar == "casa":
        return 30.0 + 8.0 * np.sin(2 * np.pi * idx / num_sub * 2.0 + 0.5)
    return 38.0 + 6.0 * np.sin(2 * np.pi * idx / num_sub * 3.0 + 1.7)


def generar_sesion(clase, lugar, segundos, num_sub, fs, rng):
    """Devuelve (timestamps_us, rssi, amplitudes) de una sesion falsa."""
    n_ideal = int(segundos * fs)
    t_ideal = np.arange(n_ideal) / fs
    # Paquetes perdidos: ~1 % al azar y un hueco de ~80 ms
    quitar = rng.rand(n_ideal) < 0.01
    inicio_hueco = rng.randint(100, max(101, n_ideal - 100))
    quitar[inicio_hueco:inicio_hueco + 8] = True
    t = t_ideal[~quitar]
    n = len(t)
    ts = (t * 1e6 + rng.randint(5, 1000) * 1e6 + rng.normal(0, 300, n)).astype(np.int64)
    ts = np.maximum.accumulate(ts)

    base = perfil_base(lugar, num_sub) * rng.normal(1.0, 0.05)
    peso = 0.5 + rng.rand(num_sub)
    fase = rng.rand(num_sub) * 2 * np.pi
    ruido = 0.3
    if lugar == "aula":
        ruido = 0.45
    senal = np.zeros((n, num_sub))
    if clase == "quieto":
        senal = 0.8 * peso * np.sin(2 * np.pi * 0.25 * t[:, None] + fase)
    elif clase == "caminando":
        for k in range(3):
            f = rng.uniform(0.8, 2.5)
            senal = senal + 1.6 * peso * np.sin(2 * np.pi * f * t[:, None] + fase * (k + 1))
        modulacion = 0.7 + 0.3 * np.sin(2 * np.pi * 0.1 * t[:, None])
        senal = senal * modulacion
    elif clase == "saludando":
        mascara = np.zeros(num_sub)
        mascara[10:40] = 1.0
        mascara = mascara + 0.2
        senal = 3.0 * peso * mascara * np.sin(2 * np.pi * 3.0 * t[:, None] + fase)
    amps = base[None, :] + senal + rng.normal(0, ruido, (n, num_sub))
    # Picos aislados (outliers)
    picos = rng.rand(n, num_sub) < 0.001
    amps = amps + picos * rng.choice([-1, 1], size=(n, num_sub)) * rng.uniform(20, 40, (n, num_sub))
    amps = np.clip(amps, 0, None)
    amps[:, NULAS] = 0.0
    amps = np.round(amps, 1)
    rssi = np.round(-50 + rng.normal(0, 2, n)).astype(int)
    return ts, rssi, amps


def guardar_sesion(ruta, ts, rssi, amps, num_sub):
    with open(ruta, "w", newline="") as f:
        f.write(comun.cabecera_csv(num_sub) + "\n")
        for i in range(len(ts)):
            valores = ",".join("{:.1f}".format(a) for a in amps[i])
            f.write(str(int(ts[i])) + "," + str(int(rssi[i])) + "," + valores + "\n")


def main():
    parser = argparse.ArgumentParser(
        description="Genera sesiones SINTETICAS (FALSAS) en data/raw/sintetico_*.csv para probar "
                    "el pipeline sin placas. NO son datos reales: no los uses para resultados.")
    comun.agregar_arg_config(parser)
    parser.add_argument("--sesiones-por-clase", type=int, default=3,
                        help="sesiones por clase y por lugar (por defecto 3)")
    parser.add_argument("--segundos", type=float, default=60.0, help="duracion de cada sesion")
    parser.add_argument("--semilla", type=int, default=0, help="semilla aleatoria")
    args = parser.parse_args()

    cfg = comun.cargar_config(args.config)
    num_sub = cfg["csi"]["num_subportadoras"]
    fs = cfg["wifi"]["paquetes_por_segundo"]
    raw = comun.carpeta(cfg, "raw")
    rng = np.random.RandomState(args.semilla)

    print("*** AVISO: se generan datos SINTETICOS (falsos), prefijo 'sintetico_' ***")
    base_fecha = datetime(2026, 1, 1, 12, 0)
    minuto = 0
    for lugar in cfg["lugares"]:
        for clase in cfg["clases"]:
            for _ in range(args.sesiones_por_clase):
                fecha = (base_fecha + timedelta(minutes=minuto)).strftime("%Y%m%d-%H%M")
                minuto += 1
                nombre = "sintetico_" + clase + "_" + lugar + "_" + fecha + ".csv"
                ts, rssi, amps = generar_sesion(clase, lugar, args.segundos, num_sub, fs, rng)
                guardar_sesion(raw / nombre, ts, rssi, amps, num_sub)
                print("  creado", nombre, "(" + str(len(ts)) + " paquetes)")


if __name__ == "__main__":
    main()
