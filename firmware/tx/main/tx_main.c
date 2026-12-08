// EMISOR (tx): envia ~100 paquetes/s por ESP-NOW broadcast en un canal fijo.
// El receptor (rx) mide la CSI de estos paquetes. No se conecta a ningun AP.

#include <string.h>
#include <stdint.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_err.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "esp_now.h"
#include "nvs_flash.h"

// ---- Parametros (deben coincidir con config.yaml y con el rx) ----
#define WIFI_CHANNEL   11    // Canal WiFi fijo
#define PERIODO_MS     10    // 10 ms entre paquetes = 100 paquetes/s

// MAC fija del emisor (el rx filtra por esta MAC). El primer byte debe ser par.
static const uint8_t TX_MAC[6] = {0x1a, 0x00, 0x00, 0x00, 0x00, 0x01};

// Direccion de broadcast (todos los receptores cercanos)
static const uint8_t BROADCAST_MAC[6] = {0xff, 0xff, 0xff, 0xff, 0xff, 0xff};

static const char *TAG = "csi_tx";

// Payload: solo un contador de paquetes
typedef struct {
    uint32_t contador;
} payload_t;

// Arranca el WiFi en modo STA, sin conectar, con MAC y canal fijos
static void iniciar_wifi(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));

    // Fija la MAC (despues de esp_wifi_init y antes de esp_wifi_start)
    ESP_ERROR_CHECK(esp_wifi_set_mac(WIFI_IF_STA, TX_MAC));

    ESP_ERROR_CHECK(esp_wifi_start());

    // Sin ahorro de energia: necesario para una tasa de envio regular
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));

    // Canal fijo
    ESP_ERROR_CHECK(esp_wifi_set_channel(WIFI_CHANNEL, WIFI_SECOND_CHAN_NONE));
}

// Inicia ESP-NOW y anade el peer de broadcast
static void iniciar_espnow(void)
{
    ESP_ERROR_CHECK(esp_now_init());

    // Por defecto ESP-NOW usa 1 Mbps (802.11b), que NO da CSI util.
    // Lo pasamos a 6 Mbps (OFDM) para que el rx obtenga el campo LLTF.
    ESP_ERROR_CHECK(esp_wifi_config_espnow_rate(WIFI_IF_STA, WIFI_PHY_RATE_6M));

    esp_now_peer_info_t peer;
    memset(&peer, 0, sizeof(peer));
    memcpy(peer.peer_addr, BROADCAST_MAC, 6);
    peer.channel = WIFI_CHANNEL;
    peer.ifidx = WIFI_IF_STA;
    peer.encrypt = false;
    ESP_ERROR_CHECK(esp_now_add_peer(&peer));
}

void app_main(void)
{
    iniciar_wifi();
    iniciar_espnow();
    ESP_LOGI(TAG, "tx listo: canal %d, MAC 1a:00:00:00:00:01, %d paquetes/s",
             WIFI_CHANNEL, 1000 / PERIODO_MS);

    payload_t payload;
    payload.contador = 0;
    uint32_t enviados_este_segundo = 0;
    uint32_t ciclos = 0;
    TickType_t ultimo_despertar = xTaskGetTickCount();

    while (1) {
        // Envia un paquete broadcast
        esp_err_t resultado = esp_now_send(BROADCAST_MAC, (const uint8_t *)&payload, sizeof(payload));
        if (resultado == ESP_OK) {
            enviados_este_segundo++;
        }
        payload.contador++;
        ciclos++;

        // Cada segundo (100 ciclos de 10 ms) imprime cuantos se enviaron
        if (ciclos >= (1000 / PERIODO_MS)) {
            ESP_LOGI(TAG, "paquetes enviados en el ultimo segundo: %lu (total %lu)",
                     (unsigned long)enviados_este_segundo, (unsigned long)payload.contador);
            enviados_este_segundo = 0;
            ciclos = 0;
        }

        // Espera periodica exacta (no acumula retrasos)
        vTaskDelayUntil(&ultimo_despertar, pdMS_TO_TICKS(PERIODO_MS));
    }
}
