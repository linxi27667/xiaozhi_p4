 *  正在执行任务: C:\Espressif\tools\ninja\1.12.1\ninja.EXE  

[0/1] Re-running CMake...-- Minimal build - ON
-- Building ESP-IDF components for target esp32s3
-- Checking Python dependencies...
Python requirements are satisfied.
Constraint file: C:\Espressif\tools\espidf.constraints.v5.5.txt
Requirement files:
 - <IDF_PATH>\tools\requirements\requirements.core.txt
Python being checked: C:\Espressif\tools\python\v5.5.3\venv\Scripts\python.exe
-- ESP-TEE is currently supported only on the esp32c6;esp32h2;esp32c5 SoCs
-- Project sdkconfig file <slave-project>/sdkconfig
Loading defaults file <slave-project>/sdkconfig.defaults...
-- Compiler supported targets: xtensa-esp-elf
-- USING O3
-- App "iot_slave_yaohe_Secondfloor" version: b277b5a-dirty
-- Adding linker script <slave-project>/build/esp-idf/esp_system/ld/memory.ld
-- Adding linker script <slave-project>/build/esp-idf/esp_system/ld/sections.ld.in
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.api.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.bt_funcs.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.libgcc.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.wdt.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.version.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_master.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_50.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_smp.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_dtm.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_test.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_scan.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.libc.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.newlib.ld
-- Adding linker script <IDF_PATH>/components/soc/esp32s3/ld/esp32s3.peripherals.ld
-- Components: app_update bootloader bootloader_support cxx driver efuse esp_app_format esp_bootloader_format esp_coex esp_common esp_driver_ana_cmpr esp_driver_bitscrambler esp_driver_dac esp_driver_gpio esp_driver_gptimer esp_driver_i2c esp_driver_i2s esp_driver_ledc esp_driver_mcpwm esp_driver_parlio esp_driver_pcnt esp_driver_rmt esp_driver_sdio esp_driver_sdm esp_driver_sdmmc esp_driver_sdspi esp_driver_spi esp_driver_tsens esp_driver_twai esp_driver_uart esp_driver_usb_serial_jtag esp_event esp_hw_support esp_mm esp_netif esp_netif_stack esp_partition esp_phy esp_pm esp_psram esp_ringbuf esp_rom esp_security esp_system esp_timer esp_vfs_console esp_wifi esptool_py freertos hal heap log lwip main mbedtls newlib nvs_flash partition_table pthread sdmmc soc spi_flash vfs wpa_supplicant xtensa
-- Component paths: <IDF_PATH>/components/app_update <IDF_PATH>/components/bootloader <IDF_PATH>/components/bootloader_support <IDF_PATH>/components/cxx <IDF_PATH>/components/driver <IDF_PATH>/components/efuse <IDF_PATH>/components/esp_app_format <IDF_PATH>/components/esp_bootloader_format <IDF_PATH>/components/esp_coex <IDF_PATH>/components/esp_common <IDF_PATH>/components/esp_driver_ana_cmpr <IDF_PATH>/components/esp_driver_bitscrambler <IDF_PATH>/components/esp_driver_dac <IDF_PATH>/components/esp_driver_gpio <IDF_PATH>/components/esp_driver_gptimer <IDF_PATH>/components/esp_driver_i2c <IDF_PATH>/components/esp_driver_i2s <IDF_PATH>/components/esp_driver_ledc <IDF_PATH>/components/esp_driver_mcpwm <IDF_PATH>/components/esp_driver_parlio <IDF_PATH>/components/esp_driver_pcnt <IDF_PATH>/components/esp_driver_rmt <IDF_PATH>/components/esp_driver_sdio <IDF_PATH>/components/esp_driver_sdm <IDF_PATH>/components/esp_driver_sdmmc <IDF_PATH>/components/esp_driver_sdspi <IDF_PATH>/components/esp_driver_spi <IDF_PATH>/components/esp_driver_tsens <IDF_PATH>/components/esp_driver_twai <IDF_PATH>/components/esp_driver_uart <IDF_PATH>/components/esp_driver_usb_serial_jtag <IDF_PATH>/components/esp_event <IDF_PATH>/components/esp_hw_support <IDF_PATH>/components/esp_mm <IDF_PATH>/components/esp_netif <IDF_PATH>/components/esp_netif_stack <IDF_PATH>/components/esp_partition <IDF_PATH>/components/esp_phy <IDF_PATH>/components/esp_pm <IDF_PATH>/components/esp_psram <IDF_PATH>/components/esp_ringbuf <IDF_PATH>/components/esp_rom <IDF_PATH>/components/esp_security <IDF_PATH>/components/esp_system <IDF_PATH>/components/esp_timer <IDF_PATH>/components/esp_vfs_console <IDF_PATH>/components/esp_wifi <IDF_PATH>/components/esptool_py <IDF_PATH>/components/freertos <IDF_PATH>/components/hal <IDF_PATH>/components/heap <IDF_PATH>/components/log <IDF_PATH>/components/lwip <slave-project>/main <IDF_PATH>/components/mbedtls <IDF_PATH>/components/newlib <IDF_PATH>/components/nvs_flash <IDF_PATH>/components/partition_table <IDF_PATH>/components/pthread <IDF_PATH>/components/sdmmc <IDF_PATH>/components/soc <IDF_PATH>/components/spi_flash <IDF_PATH>/components/vfs <IDF_PATH>/components/wpa_supplicant <IDF_PATH>/components/xtensa
-- Configuring done (19.3s)
-- Generating done (1.0s)
-- Build files have been written to: <slave-project>/build

[0/2] Re-running CMake...-- Minimal build - ON
-- Building ESP-IDF components for target esp32s3
-- Checking Python dependencies...
Python requirements are satisfied.
Constraint file: C:\Espressif\tools\espidf.constraints.v5.5.txt
Requirement files:
 - <IDF_PATH>\tools\requirements\requirements.core.txt
Python being checked: C:\Espressif\tools\python\v5.5.3\venv\Scripts\python.exe
-- ESP-TEE is currently supported only on the esp32c6;esp32h2;esp32c5 SoCs
-- Project sdkconfig file <slave-project>/sdkconfig
Loading defaults file <slave-project>/sdkconfig.defaults...
-- Compiler supported targets: xtensa-esp-elf
-- USING O3
-- App "iot_slave_yaohe_Secondfloor" version: b277b5a-dirty
-- Adding linker script <slave-project>/build/esp-idf/esp_system/ld/memory.ld
-- Adding linker script <slave-project>/build/esp-idf/esp_system/ld/sections.ld.in
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.api.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.bt_funcs.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.libgcc.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.wdt.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.version.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_master.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_50.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_smp.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_dtm.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_test.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_scan.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.libc.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.newlib.ld
-- Adding linker script <IDF_PATH>/components/soc/esp32s3/ld/esp32s3.peripherals.ld
-- Components: app_update bootloader bootloader_support cxx driver efuse esp_app_format esp_bootloader_format esp_coex esp_common esp_driver_ana_cmpr esp_driver_bitscrambler esp_driver_dac esp_driver_gpio esp_driver_gptimer esp_driver_i2c esp_driver_i2s esp_driver_ledc esp_driver_mcpwm esp_driver_parlio esp_driver_pcnt esp_driver_rmt esp_driver_sdio esp_driver_sdm esp_driver_sdmmc esp_driver_sdspi esp_driver_spi esp_driver_tsens esp_driver_twai esp_driver_uart esp_driver_usb_serial_jtag esp_event esp_hw_support esp_mm esp_netif esp_netif_stack esp_partition esp_phy esp_pm esp_psram esp_ringbuf esp_rom esp_security esp_system esp_timer esp_vfs_console esp_wifi esptool_py freertos hal heap log lwip main mbedtls newlib nvs_flash partition_table pthread sdmmc soc spi_flash vfs wpa_supplicant xtensa
-- Component paths: <IDF_PATH>/components/app_update <IDF_PATH>/components/bootloader <IDF_PATH>/components/bootloader_support <IDF_PATH>/components/cxx <IDF_PATH>/components/driver <IDF_PATH>/components/efuse <IDF_PATH>/components/esp_app_format <IDF_PATH>/components/esp_bootloader_format <IDF_PATH>/components/esp_coex <IDF_PATH>/components/esp_common <IDF_PATH>/components/esp_driver_ana_cmpr <IDF_PATH>/components/esp_driver_bitscrambler <IDF_PATH>/components/esp_driver_dac <IDF_PATH>/components/esp_driver_gpio <IDF_PATH>/components/esp_driver_gptimer <IDF_PATH>/components/esp_driver_i2c <IDF_PATH>/components/esp_driver_i2s <IDF_PATH>/components/esp_driver_ledc <IDF_PATH>/components/esp_driver_mcpwm <IDF_PATH>/components/esp_driver_parlio <IDF_PATH>/components/esp_driver_pcnt <IDF_PATH>/components/esp_driver_rmt <IDF_PATH>/components/esp_driver_sdio <IDF_PATH>/components/esp_driver_sdm <IDF_PATH>/components/esp_driver_sdmmc <IDF_PATH>/components/esp_driver_sdspi <IDF_PATH>/components/esp_driver_spi <IDF_PATH>/components/esp_driver_tsens <IDF_PATH>/components/esp_driver_twai <IDF_PATH>/components/esp_driver_uart <IDF_PATH>/components/esp_driver_usb_serial_jtag <IDF_PATH>/components/esp_event <IDF_PATH>/components/esp_hw_support <IDF_PATH>/components/esp_mm <IDF_PATH>/components/esp_netif <IDF_PATH>/components/esp_netif_stack <IDF_PATH>/components/esp_partition <IDF_PATH>/components/esp_phy <IDF_PATH>/components/esp_pm <IDF_PATH>/components/esp_psram <IDF_PATH>/components/esp_ringbuf <IDF_PATH>/components/esp_rom <IDF_PATH>/components/esp_security <IDF_PATH>/components/esp_system <IDF_PATH>/components/esp_timer <IDF_PATH>/components/esp_vfs_console <IDF_PATH>/components/esp_wifi <IDF_PATH>/components/esptool_py <IDF_PATH>/components/freertos <IDF_PATH>/components/hal <IDF_PATH>/components/heap <IDF_PATH>/components/log <IDF_PATH>/components/lwip <slave-project>/main <IDF_PATH>/components/mbedtls <IDF_PATH>/components/newlib <IDF_PATH>/components/nvs_flash <IDF_PATH>/components/partition_table <IDF_PATH>/components/pthread <IDF_PATH>/components/sdmmc <IDF_PATH>/components/soc <IDF_PATH>/components/spi_flash <IDF_PATH>/components/vfs <IDF_PATH>/components/wpa_supplicant <IDF_PATH>/components/xtensa
-- Configuring done (19.2s)
-- Generating done (1.0s)
-- Build files have been written to: <slave-project>/build

[0/3] Re-running CMake...-- Minimal build - ON
-- Building ESP-IDF components for target esp32s3
-- Checking Python dependencies...
Python requirements are satisfied.
Constraint file: C:\Espressif\tools\espidf.constraints.v5.5.txt
Requirement files:
 - <IDF_PATH>\tools\requirements\requirements.core.txt
Python being checked: C:\Espressif\tools\python\v5.5.3\venv\Scripts\python.exe
-- ESP-TEE is currently supported only on the esp32c6;esp32h2;esp32c5 SoCs
-- Project sdkconfig file <slave-project>/sdkconfig
Loading defaults file <slave-project>/sdkconfig.defaults...
-- Compiler supported targets: xtensa-esp-elf
-- USING O3
-- App "iot_slave_yaohe_Secondfloor" version: b277b5a-dirty
-- Adding linker script <slave-project>/build/esp-idf/esp_system/ld/memory.ld
-- Adding linker script <slave-project>/build/esp-idf/esp_system/ld/sections.ld.in
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.api.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.bt_funcs.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.libgcc.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.wdt.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.version.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_master.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_50.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_smp.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_dtm.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_test.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_scan.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.libc.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.newlib.ld
-- Adding linker script <IDF_PATH>/components/soc/esp32s3/ld/esp32s3.peripherals.ld
-- Components: app_update bootloader bootloader_support cxx driver efuse esp_app_format esp_bootloader_format esp_coex esp_common esp_driver_ana_cmpr esp_driver_bitscrambler esp_driver_dac esp_driver_gpio esp_driver_gptimer esp_driver_i2c esp_driver_i2s esp_driver_ledc esp_driver_mcpwm esp_driver_parlio esp_driver_pcnt esp_driver_rmt esp_driver_sdio esp_driver_sdm esp_driver_sdmmc esp_driver_sdspi esp_driver_spi esp_driver_tsens esp_driver_twai esp_driver_uart esp_driver_usb_serial_jtag esp_event esp_hw_support esp_mm esp_netif esp_netif_stack esp_partition esp_phy esp_pm esp_psram esp_ringbuf esp_rom esp_security esp_system esp_timer esp_vfs_console esp_wifi esptool_py freertos hal heap log lwip main mbedtls newlib nvs_flash partition_table pthread sdmmc soc spi_flash vfs wpa_supplicant xtensa
-- Component paths: <IDF_PATH>/components/app_update <IDF_PATH>/components/bootloader <IDF_PATH>/components/bootloader_support <IDF_PATH>/components/cxx <IDF_PATH>/components/driver <IDF_PATH>/components/efuse <IDF_PATH>/components/esp_app_format <IDF_PATH>/components/esp_bootloader_format <IDF_PATH>/components/esp_coex <IDF_PATH>/components/esp_common <IDF_PATH>/components/esp_driver_ana_cmpr <IDF_PATH>/components/esp_driver_bitscrambler <IDF_PATH>/components/esp_driver_dac <IDF_PATH>/components/esp_driver_gpio <IDF_PATH>/components/esp_driver_gptimer <IDF_PATH>/components/esp_driver_i2c <IDF_PATH>/components/esp_driver_i2s <IDF_PATH>/components/esp_driver_ledc <IDF_PATH>/components/esp_driver_mcpwm <IDF_PATH>/components/esp_driver_parlio <IDF_PATH>/components/esp_driver_pcnt <IDF_PATH>/components/esp_driver_rmt <IDF_PATH>/components/esp_driver_sdio <IDF_PATH>/components/esp_driver_sdm <IDF_PATH>/components/esp_driver_sdmmc <IDF_PATH>/components/esp_driver_sdspi <IDF_PATH>/components/esp_driver_spi <IDF_PATH>/components/esp_driver_tsens <IDF_PATH>/components/esp_driver_twai <IDF_PATH>/components/esp_driver_uart <IDF_PATH>/components/esp_driver_usb_serial_jtag <IDF_PATH>/components/esp_event <IDF_PATH>/components/esp_hw_support <IDF_PATH>/components/esp_mm <IDF_PATH>/components/esp_netif <IDF_PATH>/components/esp_netif_stack <IDF_PATH>/components/esp_partition <IDF_PATH>/components/esp_phy <IDF_PATH>/components/esp_pm <IDF_PATH>/components/esp_psram <IDF_PATH>/components/esp_ringbuf <IDF_PATH>/components/esp_rom <IDF_PATH>/components/esp_security <IDF_PATH>/components/esp_system <IDF_PATH>/components/esp_timer <IDF_PATH>/components/esp_vfs_console <IDF_PATH>/components/esp_wifi <IDF_PATH>/components/esptool_py <IDF_PATH>/components/freertos <IDF_PATH>/components/hal <IDF_PATH>/components/heap <IDF_PATH>/components/log <IDF_PATH>/components/lwip <slave-project>/main <IDF_PATH>/components/mbedtls <IDF_PATH>/components/newlib <IDF_PATH>/components/nvs_flash <IDF_PATH>/components/partition_table <IDF_PATH>/components/pthread <IDF_PATH>/components/sdmmc <IDF_PATH>/components/soc <IDF_PATH>/components/spi_flash <IDF_PATH>/components/vfs <IDF_PATH>/components/wpa_supplicant <IDF_PATH>/components/xtensa
-- Configuring done (18.9s)
-- Generating done (1.0s)
-- Build files have been written to: <slave-project>/build

[0/4] Re-running CMake...-- Minimal build - ON
-- Building ESP-IDF components for target esp32s3
-- Checking Python dependencies...
Python requirements are satisfied.
Constraint file: C:\Espressif\tools\espidf.constraints.v5.5.txt
Requirement files:
 - <IDF_PATH>\tools\requirements\requirements.core.txt
Python being checked: C:\Espressif\tools\python\v5.5.3\venv\Scripts\python.exe
-- ESP-TEE is currently supported only on the esp32c6;esp32h2;esp32c5 SoCs
-- Project sdkconfig file <slave-project>/sdkconfig
Loading defaults file <slave-project>/sdkconfig.defaults...
-- Compiler supported targets: xtensa-esp-elf
-- USING O3
-- App "iot_slave_yaohe_Secondfloor" version: b277b5a-dirty
-- Adding linker script <slave-project>/build/esp-idf/esp_system/ld/memory.ld
-- Adding linker script <slave-project>/build/esp-idf/esp_system/ld/sections.ld.in
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.api.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.bt_funcs.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.libgcc.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.wdt.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.version.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_master.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_50.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_smp.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_dtm.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_test.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.ble_scan.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.libc.ld
-- Adding linker script <IDF_PATH>/components/esp_rom/esp32s3/ld/esp32s3.rom.newlib.ld
-- Adding linker script <IDF_PATH>/components/soc/esp32s3/ld/esp32s3.peripherals.ld
-- Components: app_update bootloader bootloader_support cxx driver efuse esp_app_format esp_bootloader_format esp_coex esp_common esp_driver_ana_cmpr esp_driver_bitscrambler esp_driver_dac esp_driver_gpio esp_driver_gptimer esp_driver_i2c esp_driver_i2s esp_driver_ledc esp_driver_mcpwm esp_driver_parlio esp_driver_pcnt esp_driver_rmt esp_driver_sdio esp_driver_sdm esp_driver_sdmmc esp_driver_sdspi esp_driver_spi esp_driver_tsens esp_driver_twai esp_driver_uart esp_driver_usb_serial_jtag esp_event esp_hw_support esp_mm esp_netif esp_netif_stack esp_partition esp_phy esp_pm esp_psram esp_ringbuf esp_rom esp_security esp_system esp_timer esp_vfs_console esp_wifi esptool_py freertos hal heap log lwip main mbedtls newlib nvs_flash partition_table pthread sdmmc soc spi_flash vfs wpa_supplicant xtensa
-- Component paths: <IDF_PATH>/components/app_update <IDF_PATH>/components/bootloader <IDF_PATH>/components/bootloader_support <IDF_PATH>/components/cxx <IDF_PATH>/components/driver <IDF_PATH>/components/efuse <IDF_PATH>/components/esp_app_format <IDF_PATH>/components/esp_bootloader_format <IDF_PATH>/components/esp_coex <IDF_PATH>/components/esp_common <IDF_PATH>/components/esp_driver_ana_cmpr <IDF_PATH>/components/esp_driver_bitscrambler <IDF_PATH>/components/esp_driver_dac <IDF_PATH>/components/esp_driver_gpio <IDF_PATH>/components/esp_driver_gptimer <IDF_PATH>/components/esp_driver_i2c <IDF_PATH>/components/esp_driver_i2s <IDF_PATH>/components/esp_driver_ledc <IDF_PATH>/components/esp_driver_mcpwm <IDF_PATH>/components/esp_driver_parlio <IDF_PATH>/components/esp_driver_pcnt <IDF_PATH>/components/esp_driver_rmt <IDF_PATH>/components/esp_driver_sdio <IDF_PATH>/components/esp_driver_sdm <IDF_PATH>/components/esp_driver_sdmmc <IDF_PATH>/components/esp_driver_sdspi <IDF_PATH>/components/esp_driver_spi <IDF_PATH>/components/esp_driver_tsens <IDF_PATH>/components/esp_driver_twai <IDF_PATH>/components/esp_driver_uart <IDF_PATH>/components/esp_driver_usb_serial_jtag <IDF_PATH>/components/esp_event <IDF_PATH>/components/esp_hw_support <IDF_PATH>/components/esp_mm <IDF_PATH>/components/esp_netif <IDF_PATH>/components/esp_netif_stack <IDF_PATH>/components/esp_partition <IDF_PATH>/components/esp_phy <IDF_PATH>/components/esp_pm <IDF_PATH>/components/esp_psram <IDF_PATH>/components/esp_ringbuf <IDF_PATH>/components/esp_rom <IDF_PATH>/components/esp_security <IDF_PATH>/components/esp_system <IDF_PATH>/components/esp_timer <IDF_PATH>/components/esp_vfs_console <IDF_PATH>/components/esp_wifi <IDF_PATH>/components/esptool_py <IDF_PATH>/components/freertos <IDF_PATH>/components/hal <IDF_PATH>/components/heap <IDF_PATH>/components/log <IDF_PATH>/components/lwip <slave-project>/main <IDF_PATH>/components/mbedtls <IDF_PATH>/components/newlib <IDF_PATH>/components/nvs_flash <IDF_PATH>/components/partition_table <IDF_PATH>/components/pthread <IDF_PATH>/components/sdmmc <IDF_PATH>/components/soc <IDF_PATH>/components/spi_flash <IDF_PATH>/components/vfs <IDF_PATH>/components/wpa_supplicant <IDF_PATH>/components/xtensa
-- Configuring done (18.9s)
-- Generating done (1.0s)
-- Build files have been written to: <slave-project>/build

[0/5] Re-running CMake...