#include "app_state.h"
#include "model_runner.h"

#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/net/net_config.h>
#include <zephyr/net/net_if.h>
#include <zephyr/sys/printk.h>

#if DT_NODE_EXISTS(DT_ALIAS(led0))
#include <zephyr/drivers/gpio.h>
#define STATUS_LED_AVAILABLE 1
static const struct gpio_dt_spec status_led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
#else
#define STATUS_LED_AVAILABLE 0
#endif

LOG_MODULE_REGISTER(mbv, LOG_LEVEL_INF);

void mbv_http_start(void);
uint16_t mbv_http_port(void);

static int edgeproof_early_boot(void)
{
	/* PRE_KERNEL_2: UART is already up. Visible even if we fault before main. */
	printk("Edgeproof Bounds: early boot\n");
	return 0;
}

SYS_INIT(edgeproof_early_boot, PRE_KERNEL_2, 99);

#if STATUS_LED_AVAILABLE
static void status_led_init(void)
{
	int i;

	if (!gpio_is_ready_dt(&status_led)) {
		LOG_WRN("led0 present in DT but not ready");
		return;
	}
	gpio_pin_configure_dt(&status_led, GPIO_OUTPUT_INACTIVE);
	/* Two short pulses: firmware reached main, visible without a console. */
	for (i = 0; i < 2; i++) {
		gpio_pin_set_dt(&status_led, 1);
		k_msleep(80);
		gpio_pin_set_dt(&status_led, 0);
		k_msleep(80);
	}
}

static void status_led_net(bool up)
{
	if (gpio_is_ready_dt(&status_led)) {
		gpio_pin_set_dt(&status_led, up ? 1 : 0);
	}
}

static bool net_is_up(void)
{
	struct net_if *iface = net_if_get_default();

	return iface != NULL && net_if_is_up(iface);
}
#endif

int main(void)
{
	int err;
#if STATUS_LED_AVAILABLE
	bool led_net = false;
#endif

	printk("Edgeproof Bounds: main\n");
	LOG_INF("Edgeproof Bounds");
	LOG_INF("CoreEmpiric · NUCLEO-H723ZG · Zephyr RTOS 4.5 · TFLite Micro");

#if STATUS_LED_AVAILABLE
	status_led_init();
#endif

	err = model_init();
	if (err) {
		LOG_ERR("model_init failed: %d", err);
		printk("Edgeproof Bounds: model_init failed: %d\n", err);
		return err;
	}
	LOG_INF("model init ok");

	app_state_init(&g_app);

	err = net_config_init_app(NULL, "Initializing network");
	if (err) {
		LOG_WRN("net_config_init_app returned %d (continuing)", err);
	}

	mbv_http_start();
	LOG_INF("HTTP dashboard on port %u (static IPv4 from prj.conf)", mbv_http_port());
	printk("Edgeproof Bounds: HTTP on port %u\n", mbv_http_port());

	while (1) {
		k_msleep(100);
		if (g_app.playing) {
			app_state_tick(&g_app);
		}
#if STATUS_LED_AVAILABLE
		{
			bool up = net_is_up();

			if (up != led_net) {
				led_net = up;
				status_led_net(up);
				if (up) {
					LOG_INF("network up: LD1 (green) on");
				}
			}
		}
#endif
	}
	return 0;
}
