# Firmware (ESP-IDF v5.x)

- `tx/`: emisor. ESP-NOW broadcast a ~100 paquetes/s, canal 11, MAC fija `1a:00:00:00:00:01`.
- `rx/`: receptor. Saca la CSI (LLTF, 64 subportadoras) por UART0 a 921600 baud.

## Requisitos
ESP-IDF v5.3 a v5.5 instalado y terminal de ESP-IDF abierta (`idf.py` disponible).

## Comandos
```
cd firmware/tx
idf.py set-target esp32s3
idf.py build flash monitor -p COMx

cd ../rx
idf.py set-target esp32s3
idf.py build flash -p COMx
```
Para ver el rx en el monitor: `idf.py monitor -p COMx -b 921600`.
Salir del monitor: `Ctrl+]`. Cierra el monitor antes de lanzar `capture.py` (el puerto no se comparte).

## Que debe verse
- **tx:** `tx listo: canal 11, ...` y cada segundo `paquetes enviados en el ultimo segundo: ~100`.
- **rx:** tras los logs de arranque, lineas CSV `timestamp_us,rssi,a0,...,a63` (66 campos), ~100 por segundo. Si aparece `paquetes descartados`, hay saturacion.

## Cambiar canal o MAC
Estan en `#define` / `TX_MAC` al principio de `tx/main/tx_main.c` y `rx/main/rx_main.c`.
Deben ser **iguales en tx y rx** y coincidir con `config.yaml`. Recompila y flashea las dos placas.

## Placas de repuesto (ESP32 normal)
Mismo codigo: `idf.py set-target esp32` (en una carpeta ya compilada: `idf.py fullclean` primero). Cualquier placa vale de tx, porque la MAC se fija por software.

## Errores tipicos
- **Canal:** tx y rx deben estar en el mismo canal (11).
- **MAC:** el rx descarta todo lo que no venga de `1a:00:00:00:00:01`.
- **Baud:** el rx va a 921600; con otro baud sale basura.
- **Saturacion:** si hay descartes o la tasa cae, baja la tasa del tx (`PERIODO_MS`).
- **ESP32-S3:** usa el USB marcado UART/COM (no el marcado USB), porque la consola esta en UART0.
- Sin lineas en el rx: comprueba que el tx esta encendido y cerca.
