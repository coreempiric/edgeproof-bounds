#pragma once

enum scenario_id {
	SCENARIO_CORRIDOR_CRUISE = 0,
	SCENARIO_OBSTACLE_AHEAD,
	SCENARIO_TIGHT_SIDES,
	SCENARIO_CLOSING_GAP,
	SCENARIO_COUNT
};

const char *scenario_name(enum scenario_id id);
const char *scenario_title(enum scenario_id id);
enum scenario_id scenario_from_name(const char *name);

/* Deterministic (no noise) sample at time t seconds. */
void scenario_step(enum scenario_id id, float t,
		   float *front, float *left, float *right, float *speed);
