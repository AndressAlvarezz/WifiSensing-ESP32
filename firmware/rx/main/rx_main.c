// RECEPTOR (rx): saca la CSI (LLTF, 64 subportadoras) por el puerto serie.
// Una linea CSV por paquete:  timestamp_us,rssi,a0,a1,...,a63
// El callback de CSI solo copia datos a una cola; otra tarea calcula e imprime.

#include <string.h>
#include <stdio.h>
#include <stdint.h>
#include <math.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "esp_log.h"
#include "esp_err.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "esp_now.h"
#include "nvs_flash.h"

// ---- Parametros (deben coincidir con config.yaml y con el tx) ----
#define WIFI_CHANNEL     11   // Canal WiFi fijo
#define N_SUBPORTADORAS  64   // LLTF: 64 subportadoras
#define CSI_BYTES        128  // 64 subportadoras x 2 bytes (imag, real)
#define LONG_COLA        64   // Paquetes que caben en la cola
#define TAM_LINEA        900  // Buffer de texto de una linea CSV

// Solo se aceptan paquetes de esta MAC (la del tx)
static const uint8_t TX_MAC[6] = {0x1a, 0x00, 0x00, 0x00, 0x00, 0x01};

static const char *TAG = "csi_rx";

// Un paquete CSI en bruto, tal como se mete en la cola
typedef struct {
    int64_t timestamp_us;          // Instante de recepcion
    int8_t rssi;                   // Potencia recibida en dBm
    int8_t datos[CSI_BYTES];       // Pares (imag, real) por subportadora
} paquete_csi_t;

// Cola entre el callback y la tarea de impresion (se crea en app_main)
static QueueHandle_t cola_csi = NULL;

// Paquetes descartados porque la cola estaba llena
static volatile uint32_t descartados = 0;

// Callback de CSI. Se ejecuta en la tarea del WiFi: debe ser MUY rapido.
// No imprime nada; solo filtra por MAC, copia y encola.
static void csi_callback(void *ctx, wifi_csi_info_t *info)
{
    if (info == NULL || info->buf == NULL) {
        return;
    }
    // Filtro por MAC del emisor
    if (memcmp(info->mac, TX_MAC, 6) != 0) {
        return;
    }
    // Solo aceptamos paquetes con exactamente 128 bytes (LLTF)
    if (info->len != CSI_BYTES) {
        return;
    }

    paquete_csi_t paquete;
    paquete.timestamp_us = esp_timer_get_time();
    paquete.rssi = info->rx_ctrl.rssi;
    memcpy(paquete.datos, info->buf, CSI_BYTES);

    // Timeout 0: si la cola esta llena no esperamos, descartamos y contamos
    if (xQueueSend(cola_csi, &paquete, 0) != pdTRUE) {
        descartados++;
    }
}

// Tarea que saca paquetes de la cola, calcula amplitudes e imprime el CSV
static void tarea_impresion(void *arg)
{
    paquete_csi_t paquete;
    char linea[TAM_LINEA];
    uint32_t descartados_avisados = 0;
    int64_t ultimo_aviso_us = 0;

    while (1) {
        if (xQueueReceive(cola_csi, &paquete, portMAX_DELAY) != pdTRUE) {
            continue;
        }

        // Cabecera de la linea: timestamp,rssi
        int pos = snprintf(linea, TAM_LINEA, "%lld,%d",
                           (long long)paquete.timestamp_us, (int)paquete.rssi);

        // Una amplitud por subportadora: sqrt(imag^2 + real^2)
        for (int k = 0; k < N_SUBPORTADORAS; k++) {
            int imag = paquete.datos[2 * k];
            int real = paquete.datos[2 * k + 1];
            float amplitud = sqrtf((float)(imag * imag + real * real));
            pos += snprintf(linea + pos, TAM_LINEA - pos, ",%.1f", amplitud);
        }
        linea[pos] = '\0';

        // Una sola escritura por linea (mas rapido que muchos printf)
        printf("%s\n", linea);

        // Aviso (como mucho cada 5 s) si ha habido descartes nuevos
        int64_t ahora_us = esp_timer_get_time();
        if (descartados != descartados_avisados && (ahora_us - ultimo_aviso_us) > 5000000) {
            ESP_LOGW(TAG, "paquetes descartados (cola llena): %lu", (unsigned long)descartados);
            descartados_avisados = descartados;
            ultimo_aviso_us = ahora_us;
        }
    }
}

// Callback de ESP-NOW (vacio): hace falta registrarlo para que el WiFi
// procese los paquetes ESP-NOW; la CSI se saca en csi_callback.
static void espnow_recv_callback(const esp_now_recv_info_t *info, const uint8_t *data, int len)
{
}

// WiFi en modo STA, canal fijo, sin conectar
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
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    ESP_ERROR_CHECK(esp_wifi_set_channel(WIFI_CHANNEL, WIFI_SECOND_CHAN_NONE));

    // Inicia ESP-NOW para recibir los paquetes del tx
    ESP_ERROR_CHECK(esp_now_init());
    ESP_ERROR_CHECK(esp_now_register_recv_cb(espnow_recv_callback));

    // Modo promiscuo: asegura que el WiFi entregue la CSI de todos los paquetes
    // del canal (el callback de CSI ya filtra y se queda solo con los del tx)
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous(true));
}

// Configura la CSI: solo LLTF (compatible con esp32 y esp32s3)
static void iniciar_csi(void)
{
    wifi_csi_config_t csi_cfg;
    memset(&csi_cfg, 0, sizeof(csi_cfg));
    csi_cfg.lltf_en = true;            // Solo LLTF -> 64 subportadoras
    csi_cfg.htltf_en = false;
    csi_cfg.stbc_htltf2_en = false;
    csi_cfg.ltf_merge_en = false;
    csi_cfg.channel_filter_en = false; // Sin suavizado entre subportadoras
    csi_cfg.manu_scale = false;
    csi_cfg.shift = 0;

    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi_cfg));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(csi_callback, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));
}

void app_main(void)
{
    // La cola se crea antes de activar la CSI
    cola_csi = xQueueCreate(LONG_COLA, sizeof(paquete_csi_t));
    if (cola_csi == NULL) {
        ESP_LOGE(TAG, "no se pudo crear la cola");
        return;
    }

    iniciar_wifi();
    iniciar_csi();
    xTaskCreate(tarea_impresion, "impresion", 4096, NULL, 5, NULL);

    ESP_LOGI(TAG, "rx listo: canal %d, filtrando MAC 1a:00:00:00:00:01", WIFI_CHANNEL);

    // Tras el arranque, solo avisos y errores (el CSV es lo importante)
    esp_log_level_set("*", ESP_LOG_WARN);
}
