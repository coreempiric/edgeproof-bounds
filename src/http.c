#include "app_state.h"
#include "gate_const.h"
#include "scenario.h"

#include <zephyr/kernel.h>
#include <zephyr/net/http/server.h>
#include <zephyr/net/http/service.h>
#include <zephyr/net/http/status.h>

#include <stdio.h>
#include <string.h>

/* native_sim uses offloaded sockets on the host. Port 18080 avoids
 * needing root for port 80 and stays clear of the PC simulator (8080).
 */
#if defined(CONFIG_BOARD_NATIVE_SIM)
static uint16_t http_port = 18080;
#else
static uint16_t http_port = 80;
#endif

static const uint8_t index_html_gz[] = {
#include "index.html.gz.inc"
};

static const uint8_t styles_css_gz[] = {
#include "styles.css.gz.inc"
};

static const uint8_t app_js_gz[] = {
#include "app.js.gz.inc"
};

static const uint8_t verification_json_gz[] = {
#include "verification.json.gz.inc"
};

static struct http_resource_detail_static index_html_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_STATIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_GET),
		.content_encoding = "gzip",
		.content_type = "text/html",
	},
	.static_data = index_html_gz,
	.static_data_len = sizeof(index_html_gz),
};

static struct http_resource_detail_static styles_css_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_STATIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_GET),
		.content_encoding = "gzip",
		.content_type = "text/css",
	},
	.static_data = styles_css_gz,
	.static_data_len = sizeof(styles_css_gz),
};

static struct http_resource_detail_static app_js_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_STATIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_GET),
		.content_encoding = "gzip",
		.content_type = "text/javascript",
	},
	.static_data = app_js_gz,
	.static_data_len = sizeof(app_js_gz),
};

static struct http_resource_detail_static verification_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_STATIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_GET),
		.content_encoding = "gzip",
		.content_type = "application/json",
	},
	.static_data = verification_json_gz,
	.static_data_len = sizeof(verification_json_gz),
};

static char status_buf[4096];
static char config_buf[1024];
static char api_scratch[256];

static int status_handler(struct http_client_ctx *client, enum http_transaction_status status,
			  const struct http_request_ctx *request_ctx,
			  struct http_response_ctx *response_ctx, void *user_data)
{
	struct app_state *st = &g_app;
	int n;
	int i, idx;
	char hist[2800];
	int hlen = 0;

	(void)client;
	(void)request_ctx;
	(void)user_data;

	if (status != HTTP_SERVER_REQUEST_DATA_FINAL &&
	    status != HTTP_SERVER_TRANSACTION_COMPLETE) {
		if (status == HTTP_SERVER_TRANSACTION_ABORTED) {
			return 0;
		}
		/* wait for the end of the request before writing */
		if (status != HTTP_SERVER_REQUEST_DATA_FINAL) {
			return 0;
		}
	}
	if (status == HTTP_SERVER_TRANSACTION_COMPLETE ||
	    status == HTTP_SERVER_TRANSACTION_ABORTED) {
		return 0;
	}

	hist[0] = '[';
	hlen = 1;
	for (i = 0; i < st->history_len; i++) {
		idx = (st->history_head - st->history_len + i + 80) % 80;
		struct app_sample *s = &st->history[idx];
		int w = snprintf(hist + hlen, sizeof(hist) - hlen,
			"%s{\"t\":%.2f,\"front\":%.3f,\"left\":%.3f,\"right\":%.3f,"
			"\"speed\":%.3f,\"proposal\":%.3f,\"gated\":%.3f}",
			(i ? "," : ""), (double)s->t, (double)s->front, (double)s->left,
			(double)s->right, (double)s->speed, (double)s->proposal,
			(double)s->gated);
		if (w < 0 || hlen + w >= (int)sizeof(hist) - 2) {
			break;
		}
		hlen += w;
	}
	if (hlen < (int)sizeof(hist) - 1) {
		hist[hlen++] = ']';
		hist[hlen] = 0;
	} else {
		strcpy(hist, "[]");
	}

	n = snprintf(status_buf, sizeof(status_buf),
		"{\"source\":\"board\",\"board_run\":\"implemented_pending_lab_run\","
		"\"artifact\":\"float_int8_tflite\",\"scenario\":\"%s\",\"mode\":\"%s\","
		"\"playing\":%s,\"t\":%.2f,"
		"\"current\":{\"t\":%.2f,\"front\":%.3f,\"left\":%.3f,\"right\":%.3f,"
		"\"speed\":%.3f,\"proposal\":%.3f,\"gated\":%.3f,\"reason\":\"%s\","
		"\"hard_stop\":%s,\"caught\":%s},"
		"\"history\":%s,"
		"\"hardware\":{\"board\":\"NUCLEO-H723ZG (STM32H723ZG)\","
		"\"rtos\":\"Zephyr RTOS 4.5\",\"runtime\":\"TensorFlow Lite Micro\","
		"\"note\":\"On-target counterexample replay is implemented; a lab board run is still pending.\"}}",
		scenario_name(st->scenario),
		st->mode == APP_MODE_REPLAY ? "replay" : "scenario",
		st->playing ? "true" : "false",
		(double)st->t,
		(double)st->current.t, (double)st->current.front, (double)st->current.left,
		(double)st->current.right, (double)st->current.speed,
		(double)st->current.proposal, (double)st->current.gated,
		st->current.reason ? st->current.reason : "",
		st->current.hard_stop ? "true" : "false",
		st->current.caught ? "true" : "false",
		hist);

	if (n < 0) {
		return -1;
	}
	response_ctx->body = status_buf;
	response_ctx->body_len = (n < (int)sizeof(status_buf)) ? (size_t)n : sizeof(status_buf) - 1;
	response_ctx->final_chunk = true;
	return 0;
}

static int config_handler(struct http_client_ctx *client, enum http_transaction_status status,
			  const struct http_request_ctx *request_ctx,
			  struct http_response_ctx *response_ctx, void *user_data)
{
	int n;

	(void)client;
	(void)request_ctx;
	(void)user_data;
	if (status != HTTP_SERVER_REQUEST_DATA_FINAL) {
		return 0;
	}

	n = snprintf(config_buf, sizeof(config_buf),
		"{\"artifacts\":[{\"id\":\"float_int8_tflite\","
		"\"label\":\"int8 TFLite Micro (on target)\","
		"\"covers\":\"On-target runtime only; proofs in this repo cover ONNX graphs, not these kernels.\"}],"
		"\"scenarios\":["
		"{\"id\":\"corridor_cruise\",\"title\":\"Corridor cruise\",\"blurb\":\"Open front clearance, steady sides.\"},"
		"{\"id\":\"obstacle_ahead\",\"title\":\"Obstacle ahead\",\"blurb\":\"Front range falls toward the stop threshold, then clears.\"},"
		"{\"id\":\"tight_sides\",\"title\":\"Tight sides\",\"blurb\":\"Side clearance narrows while the front stays open.\"},"
		"{\"id\":\"closing_gap\",\"title\":\"Closing gap\",\"blurb\":\"Front range walks down through the stop threshold.\"}"
		"],"
		"\"gate\":{\"stop_range_m\":%.2f,\"stop_speed_m_s\":%.2f,\"v_max_m_s\":%.2f,\"decel_m_s2\":%.2f,\"side_full_m\":%.2f},"
		"\"hardware\":{\"board\":\"NUCLEO-H723ZG\",\"mcu\":\"STM32H723ZG\",\"rtos\":\"Zephyr RTOS 4.5\"}}",
		(double)GATE_STOP_RANGE, (double)P_STOP_SPEED, (double)GATE_V_MAX, (double)GATE_DECEL, (double)GATE_SIDE_FULL);

	response_ctx->body = config_buf;
	response_ctx->body_len = (n < (int)sizeof(config_buf)) ? (size_t)n : sizeof(config_buf) - 1;
	response_ctx->final_chunk = true;
	return 0;
}

static bool extract_string(const char *json, const char *key, char *out, size_t out_len)
{
	char pat[64];
	const char *p;
	size_t i;

	snprintf(pat, sizeof(pat), "\"%s\"", key);
	p = strstr(json, pat);
	if (!p) {
		return false;
	}
	p = strchr(p + strlen(pat), ':');
	if (!p) {
		return false;
	}
	p++;
	while (*p == ' ') {
		p++;
	}
	if (*p != '"') {
		return false;
	}
	p++;
	for (i = 0; i + 1 < out_len && p[i] && p[i] != '"'; i++) {
		out[i] = p[i];
	}
	out[i] = 0;
	return true;
}

static bool extract_float(const char *json, const char *key, float *out)
{
	char pat[64];
	const char *p;
	int n;
	float v;

	snprintf(pat, sizeof(pat), "\"%s\"", key);
	p = strstr(json, pat);
	if (!p) {
		return false;
	}
	p = strchr(p + strlen(pat), ':');
	if (!p) {
		return false;
	}
	n = sscanf(p + 1, "%f", &v);
	if (n != 1) {
		return false;
	}
	*out = v;
	return true;
}

static int post_collect(enum http_transaction_status status,
			const struct http_request_ctx *request_ctx,
			char *acc, size_t acc_sz, size_t *used)
{
	if (status == HTTP_SERVER_TRANSACTION_ABORTED ||
	    status == HTTP_SERVER_TRANSACTION_COMPLETE) {
		*used = 0;
		return 1; /* done, no response body expected here */
	}
	if (request_ctx && request_ctx->data && request_ctx->data_len) {
		size_t room = acc_sz - *used - 1;
		size_t n = request_ctx->data_len < room ? request_ctx->data_len : room;
		memcpy(acc + *used, request_ctx->data, n);
		*used += n;
		acc[*used] = 0;
	}
	if (status == HTTP_SERVER_REQUEST_DATA_FINAL) {
		return 0;
	}
	return 2; /* need more */
}

static int scenario_handler(struct http_client_ctx *client, enum http_transaction_status status,
			    const struct http_request_ctx *request_ctx,
			    struct http_response_ctx *response_ctx, void *user_data)
{
	static size_t used;
	char id[64];
	int rc;

	(void)client;
	(void)user_data;
	rc = post_collect(status, request_ctx, api_scratch, sizeof(api_scratch), &used);
	if (rc != 0) {
		return 0;
	}
	if (!extract_string(api_scratch, "id", id, sizeof(id))) {
		return -1;
	}
	app_state_set_scenario(&g_app, id);
	used = 0;
	return status_handler(client, HTTP_SERVER_REQUEST_DATA_FINAL, request_ctx,
			      response_ctx, user_data);
}

static int play_handler(struct http_client_ctx *client, enum http_transaction_status status,
			const struct http_request_ctx *request_ctx,
			struct http_response_ctx *response_ctx, void *user_data)
{
	static size_t used;
	int rc;

	(void)client;
	(void)user_data;
	rc = post_collect(status, request_ctx, api_scratch, sizeof(api_scratch), &used);
	if (rc != 0) {
		return 0;
	}
	g_app.playing = (strstr(api_scratch, "false") == NULL);
	used = 0;
	return status_handler(client, HTTP_SERVER_REQUEST_DATA_FINAL, request_ctx,
			      response_ctx, user_data);
}

static int replay_handler(struct http_client_ctx *client, enum http_transaction_status status,
			  const struct http_request_ctx *request_ctx,
			  struct http_response_ctx *response_ctx, void *user_data)
{
	static size_t used;
	static char body[512];
	float front, left, right, speed, y;
	const char *src;
	int rc;

	(void)client;
	(void)user_data;
	rc = post_collect(status, request_ctx, body, sizeof(body), &used);
	if (rc != 0) {
		return 0;
	}
	src = strstr(body, "\"input\"");
	if (!src) {
		src = body;
	}
	if (!extract_float(src, "front", &front) ||
	    !extract_float(src, "left", &left) ||
	    !extract_float(src, "right", &right) ||
	    !extract_float(src, "speed", &speed)) {
		used = 0;
		return -1;
	}
	if (!extract_float(body, "model_output", &y)) {
		y = 0.0f;
	}
	/* Endpoint is implemented. A measured board run is still pending. */
	app_state_start_replay(&g_app, front, left, right, speed, y);
	used = 0;
	return status_handler(client, HTTP_SERVER_REQUEST_DATA_FINAL, request_ctx,
			      response_ctx, user_data);
}

static struct http_resource_detail_dynamic status_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_DYNAMIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_GET),
		.content_type = "application/json",
	},
	.cb = status_handler,
};

static struct http_resource_detail_dynamic config_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_DYNAMIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_GET),
		.content_type = "application/json",
	},
	.cb = config_handler,
};

static struct http_resource_detail_dynamic scenario_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_DYNAMIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_POST),
		.content_type = "application/json",
	},
	.cb = scenario_handler,
};

static struct http_resource_detail_dynamic play_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_DYNAMIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_POST),
		.content_type = "application/json",
	},
	.cb = play_handler,
};

static struct http_resource_detail_dynamic replay_detail = {
	.common = {
		.type = HTTP_RESOURCE_TYPE_DYNAMIC,
		.bitmask_of_supported_http_methods = BIT(HTTP_POST),
		.content_type = "application/json",
	},
	.cb = replay_handler,
};

HTTP_SERVICE_DEFINE(mbv_http, NULL, &http_port, 3, 4, NULL, NULL, NULL);

HTTP_RESOURCE_DEFINE(res_index, mbv_http, "/", &index_html_detail);
HTTP_RESOURCE_DEFINE(res_index_html, mbv_http, "/index.html", &index_html_detail);
HTTP_RESOURCE_DEFINE(res_css, mbv_http, "/styles.css", &styles_css_detail);
HTTP_RESOURCE_DEFINE(res_js, mbv_http, "/app.js", &app_js_detail);
HTTP_RESOURCE_DEFINE(res_status, mbv_http, "/api/status", &status_detail);
HTTP_RESOURCE_DEFINE(res_config, mbv_http, "/api/config", &config_detail);
HTTP_RESOURCE_DEFINE(res_verification, mbv_http, "/api/verification", &verification_detail);
HTTP_RESOURCE_DEFINE(res_scenario, mbv_http, "/api/scenario", &scenario_detail);
HTTP_RESOURCE_DEFINE(res_play, mbv_http, "/api/play", &play_detail);
HTTP_RESOURCE_DEFINE(res_replay, mbv_http, "/api/replay", &replay_detail);

uint16_t mbv_http_port(void)
{
	return http_port;
}

void mbv_http_start(void)
{
	http_server_start();
}
