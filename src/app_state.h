#pragma once

#include "gate.h"
#include "scenario.h"

#include <stdbool.h>

enum app_mode {
	APP_MODE_SCENARIO = 0,
	APP_MODE_REPLAY,
};

struct app_sample {
	float t;
	float front, left, right, speed;
	float proposal;
	float gated;
	bool hard_stop;
	bool caught;
	const char *reason;
};

struct app_state {
	enum scenario_id scenario;
	enum app_mode mode;
	bool playing;
	float t;
	struct app_sample current;
	struct {
		bool active;
		float front, left, right, speed;
		float recorded_y;
	} replay;
	struct app_sample history[80];
	int history_len;
	int history_head;
};

void app_state_init(struct app_state *st);
void app_state_tick(struct app_state *st);
int app_state_set_scenario(struct app_state *st, const char *name);
void app_state_start_replay(struct app_state *st, float front, float left,
			    float right, float speed, float recorded_y);

extern struct app_state g_app;
