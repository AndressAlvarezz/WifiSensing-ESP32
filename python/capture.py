"""Captura: serie del ESP32 receptor -> data/raw/<clase>_<lugar>_<AAAAMMDD-HHMM>.csv

Ejemplo: python python/capture.py --port COM5 --clase caminando --lugar casa --segundos 120
Cada segundo imprime paquetes/s y lineas descartadas; al final un resumen.
"""
import argparse
import sys
import time
from datetime import datetime

import numpy as np

import comun


def abrir_serie(puerto, baud):
    """Abre el puerto serie (acepta tambien URLs de pyserial como loop://)."""
    import serial
    return serial.serial_for_url(puerto, baudrate=baud, timeout=0.2)


def capturar(ser, ruta, segundos, num_sub):
    """Lee lineas de 'ser' durante 'segundos' y las guarda en 'ruta'.

    Devuelve (lista de timestamps_us, lineas descartadas).
    """
    timestamps = []
    descartadas = 0
    paquetes_seg = 0
    descartadas_seg = 0
    t_inicio = time.time()
    t_ultimo_print = t_inicio
    with open(ruta, "w", newline="") as f:
        f.write(comun.cabecera_csv(num_sub) + "\n")
        try:
            while time.time() - t_inicio < segundos:
                linea = ser.readline()
                if len(linea) > 0:
                    resultado = comun.parsear_linea(linea, num_sub)
                    if resultado is None:
                        descartadas += 1
                        descartadas_seg += 1
                    else:
                        ts, rssi, amps = resultado
                        valores = ",".join("{:.1f}".format(a) for a in amps)
                        f.write(str(int(ts)) + "," + str(int(rssi)) + "," + valores + "\n")
                        timestamps.append(ts)
                        paquetes_seg += 1
                ahora = time.time()
                if ahora - t_ultimo_print >= 1.0:
                    transcurrido = int(ahora - t_inicio)
                    print("t=" + str(transcurrido).rjust(4) + " s | paquetes/s: " +
                          str(paquetes_seg).rjust(4) + " | descartadas (ultimo s): " +
                          str(descartadas_seg) + " | total: " + str(len(timestamps)))
                    paquetes_seg = 0
                    descartadas_seg = 0
                    t_ultimo_print = ahora
        except KeyboardInterrupt:
            print("\nCaptura interrumpida con Ctrl+C: se guarda lo capturado.")
    return timestamps, descartadas


def imprimir_resumen(timestamps, descartadas, ruta, umbral_hueco_ms):
    """Resumen final: total, tasa media y huecos grandes entre paquetes."""
    print("\n===== RESUMEN =====")
    print("Archivo:", ruta)
    print("Paquetes validos:", len(timestamps), "| lineas descartadas:", descartadas)
    if len(timestamps) < 2:
        print("AVISO: casi no hay paquetes. Revisa puerto, baud, canal y que el tx este encendido.")
        return
    ts = np.array(timestamps)
    duracion = (ts[-1] - ts[0]) / 1e6
    print("Duracion segun timestamps: {:.1f} s | tasa media: {:.1f} paquetes/s".format(
        duracion, (len(ts) - 1) / max(duracion, 1e-9)))
    saltos_ms = np.diff(ts) / 1000.0
    huecos = saltos_ms[saltos_ms > umbral_hueco_ms]
    print("Huecos > " + str(umbral_hueco_ms) + " ms: " + str(len(huecos)) +
          " (maximo {:.0f} ms)".format(saltos_ms.max()))


def main():
    parser = argparse.ArgumentParser(description="Captura sesiones etiquetadas de CSI por el puerto serie")
    comun.agregar_arg_config(parser)
    parser.add_argument("--port", default=None, help="puerto serie, ej. COM5 (por defecto serie.puerto de config)")
    parser.add_argument("--baud", type=int, default=None, help="baudios (por defecto el de config)")
    parser.add_argument("--clase", required=True, help="clase de la sesion (vacio, quieto, caminando, saludando)")
    parser.add_argument("--lugar", required=True, help="lugar de la sesion (casa, aula)")
    parser.add_argument("--segundos", type=float, default=60.0, help="duracion de la captura")
    parser.add_argument("--cuenta-atras", type=int, default=3, help="segundos de cuenta atras antes de empezar")
    parser.add_argument("--hueco-ms", type=float, default=50.0, help="umbral para contar huecos entre paquetes")
    args = parser.parse_args()

    cfg = comun.cargar_config(args.config)
    validas = comun.clases_capturables(cfg)
    if args.clase not in validas:
        parser.error("clase '" + args.clase + "' no valida. Opciones: " + ", ".join(validas))
    if args.lugar not in cfg["lugares"]:
        parser.error("lugar '" + args.lugar + "' no valido. Opciones: " + ", ".join(cfg["lugares"]))
    puerto = args.port if args.port is not None else cfg["serie"]["puerto"]
    baud = args.baud if args.baud is not None else cfg["serie"]["baud"]
    num_sub = cfg["csi"]["num_subportadoras"]

    fecha = datetime.now().strftime("%Y%m%d-%H%M")
    ruta = comun.carpeta(cfg, "raw") / (args.clase + "_" + args.lugar + "_" + fecha + ".csv")
    if ruta.exists():
        raise SystemExit("Ya existe " + str(ruta) + " (misma clase/lugar/minuto). Espera un minuto.")

    try:
        ser = abrir_serie(puerto, baud)
    except Exception as error:
        raise SystemExit("No puedo abrir " + str(puerto) + ": " + str(error))

    print("Captura '" + args.clase + "' en '" + args.lugar + "' durante " + str(args.segundos) + " s")
    for i in range(args.cuenta_atras, 0, -1):
        print("Empieza en " + str(i) + "...")
        time.sleep(1)
    ser.reset_input_buffer()
    ser.readline()  # descarta una linea posiblemente cortada
    print("GRABANDO")

    try:
        timestamps, descartadas = capturar(ser, ruta, args.segundos, num_sub)
    except Exception as error:
        print("Error durante la captura:", error)
        sys.exit(1)
    finally:
        ser.close()
    imprimir_resumen(timestamps, descartadas, ruta, args.hueco_ms)


if __name__ == "__main__":
    main()
