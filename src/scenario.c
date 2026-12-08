#include "scenario.h"
#include "gate_const.h"

#include <math.h>
#include <string.h>

static const char *const names[] = {
	"corridor_cruise",
	"obstacle_ahead",
	"tight_sides",
	"closing_gap",
};

static const char *const titles[] = {
	"Corridor cruise",
	"Obstacle ahead",
	"Tight sides",
	"Closing gap",
};

const char *scenario_name(enum scenario_id id)
{
	if (id < 0 || id >= SCENARIO_COUNT) {
		return "unknown";
	}
	return names[id];
}

const char *scenario_title(enum scenario_id id)
{
	if (id < 0 || id >= SCENARIO_COUNT) {
		return "Unknown";
	}
	return titles[id];
}

enum scenario_id scenario_from_name(const char *name)
{
	for (int i = 0; i < SCENARIO_COUNT; i++) {
		if (name && strcmp(name, names[i]) == 0) {
			return (enum scenario_id)i;
		}
	}
	return SCENARIO_OBSTACLE_AHEAD;
}

static float clampf(float v, float lo, float hi)
{
	if (v < lo) {
		return lo;
	}
	if (v > hi) {
		return hi;
	}
	return v;
}

void scenario_step(enum scenario_id id, float t,
		   float *front, float *left, float *right, float *speed)
{
	float f = 3.0f, l = 1.0f, r = 1.0f, s = 1.0f;

	switch (id) {
	case SCENARIO_CORRIDOR_CRUISE:
		f = 3.4f + 0.15f * sinf(0.4f * t);
		l = 1.2f + 0.08f * sinf(0.7f * t);
		r = 1.1f + 0.08f * cosf(0.6f * t);
		s = 1.25f + 0.05f * sinf(0.3f * t);
		break;
	case SCENARIO_OBSTACLE_AHEAD: {
		float bump = 2.6f / (1.0f + expf(1.2f * (t - 8.0f)));
		float recover = 2.2f / (1.0f + expf(-1.0f * (t - 16.0f)));

		f = 0.30f + bump + recover;
		l = 1.0f + 0.1f * sinf(0.5f * t);
		r = 1.1f + 0.1f * cosf(0.4f * t);
		if (t < 7.0f) {
			s = 1.3f;
		} else {
			s = 1.3f - 0.18f * (t - 7.0f);
			if (s < 0.0f) {
				s = 0.0f;
			}
		}
		if (t > 16.0f) {
			s = 0.2f + 0.12f * (t - 16.0f);
			if (s > 1.2f) {
				s = 1.2f;
			}
		}
		break;
	}
	case SCENARIO_TIGHT_SIDES: {
		float squeeze = 0.85f / (1.0f + expf(-0.8f * (t - 6.0f)));

		f = 2.8f + 0.2f * sinf(0.3f * t);
		l = 1.1f - squeeze;
		r = 1.0f - 0.85f * squeeze;
		s = 1.15f;
		break;
	}
	case SCENARIO_CLOSING_GAP:
		f = 2.4f - 0.12f * t;
		if (f < 0.12f) {
			f = 0.12f;
		}
		l = 0.9f + 0.05f * sinf(0.4f * t);
		r = 0.85f + 0.05f * cosf(0.5f * t);
		s = 1.2f - 0.05f * t;
		if (s < 0.0f) {
			s = 0.0f;
		}
		break;
	default:
		break;
	}

	*front = clampf(f, FRONT_MIN, FRONT_MAX);
	*left = clampf(l, LEFT_MIN, LEFT_MAX);
	*right = clampf(r, RIGHT_MIN, RIGHT_MAX);
	*speed = clampf(s, SPEED_MIN, SPEED_MAX);
}
