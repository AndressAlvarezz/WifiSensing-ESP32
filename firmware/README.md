> Versión en español: [README_es.md](README_es.md)

# Firmware (ESP-IDF v5.x)

- `tx/`: transmitter. ESP-NOW broadcast at ~100 packets/s, channel 11, fixed MAC `1a:00:00:00:00:01`.
- `rx/`: receiver. Outputs the CSI (LLTF, 64 subcarriers) over UART0 at 921600 baud.

## Requirements
ESP-IDF v5.3 to v5.5 installed and an ESP-IDF terminal open (`idf.py` available).

## Commands
```
cd firmware/tx
idf.py set-target esp32s3
idf.py build flash monitor -p COMx

cd ../rx
idf.py set-target esp32s3
idf.py build flash -p COMx
```
To watch the rx in the monitor: `idf.py monitor -p COMx -b 921600`.
Exit the monitor: `Ctrl+]`. Close the monitor before running `capture.py` (the port cannot be shared).

## What you should see
- **tx:** `tx listo: canal 11, ...` (tx ready: channel 11) and every second `paquetes enviados en el ultimo segundo: ~100` (packets sent in the last second).
- **rx:** after the boot logs, CSV lines `timestamp_us,rssi,a0,...,a63` (66 fields), ~100 per second. If `paquetes descartados` (dropped packets) appears, the serial output is saturated.

## Changing the channel or MAC
They are defined in `#define` / `TX_MAC` at the top of `tx/main/tx_main.c` and `rx/main/rx_main.c`.
They must be **identical in tx and rx** and match `config.yaml`. Rebuild and flash both boards.

## Spare boards (classic ESP32)
Same code: `idf.py set-target esp32` (in a folder that was already built: run `idf.py fullclean` first). Any board works as tx, because the MAC is set in software.

## Common errors
- **Channel:** tx and rx must be on the same channel (11).
- **MAC:** the rx discards everything that does not come from `1a:00:00:00:00:01`.
- **Baud rate:** the rx runs at 921600; any other baud rate produces garbage.
- **Saturation:** if there are drops or the rate falls, lower the tx rate (`PERIODO_MS`, the period in ms).
- **ESP32-S3:** use the USB port marked UART/COM (not the one marked USB), because the console is on UART0.
- No lines on the rx: check that the tx is powered on and nearby.
