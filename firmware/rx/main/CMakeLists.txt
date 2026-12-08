idf_component_register(SRCS "rx_main.c"
                       INCLUDE_DIRS "."
                       REQUIRES esp_wifi nvs_flash esp_event esp_netif esp_timer)
