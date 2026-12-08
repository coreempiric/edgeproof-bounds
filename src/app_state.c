#include "app_state.h"
#include "gate_const.h"
#include "model_runner.h"

#include <string.h>

struct app_state g_app;

void app_state_init(struct app_state *st)
{
	memset(st, 0, sizeof(*st));
	st->scenario = SCENARIO_OBSTACLE_AHEAD;
	st->mode = APP_MODE_SCENARIO;
	st->playing = true;
	st->t = 0.0f;
	st->history_len = 0;
	st->history_head = 0;
	app_state_tick(st);
}

void app_state_tick(struct app_state *st)
{
	float front, left, right, speed, proposal = 0.0f;
	struct gate_result gate;
	int err;

	if (st->mode == APP_MODE_REPLAY && st->replay.active) {
		front = st->replay.front;
		left = st->replay.left;
		right = st->replay.right;
		speed = st->replay.speed;
	} else {
		scenario_step(st->scenario, st->t, &front, &left, &right, &speed);
	}

	err = model_infer(front, left, right, speed, &proposal);
	if (err) {
		proposal = 0.0f;
	}
	gate = gate_apply(front, left, right, speed, proposal);

	st->current.t = st->t;
	st->current.front = front;
	st->current.left = left;
	st->current.right = right;
	st->current.speed = speed;
	st->current.proposal = proposal;
	st->current.gated = gate.gated;
	st->current.hard_stop = gate.hard_stop;
	st->current.reason = gate.reason;
	st->current.caught = gate.hard_stop && proposal > P_STOP_SPEED;

	st->history[st->history_head] = st->current;
	st->history_head = (st->history_head + 1) % 80;
	if (st->history_len < 80) {
		st->history_len++;
	}

	st->t += 0.10f;
	if (st->mode == APP_MODE_SCENARIO && st->t > 24.0f) {
		st->t = 0.0f;
	}
}

int app_state_set_scenario(struct app_state *st, const char *name)
{
	st->scenario = scenario_from_name(name);
	st->mode = APP_MODE_SCENARIO;
	st->replay.active = false;
	st->t = 0.0f;
	st->history_len = 0;
	st->history_head = 0;
	app_state_tick(st);
	return 0;
}

void app_state_start_replay(struct app_state *st, float front, float left,
			    float right, float speed, float recorded_y)
{
	st->mode = APP_MODE_REPLAY;
	st->replay.active = true;
	st->replay.front = front;
	st->replay.left = left;
	st->replay.right = right;
	st->replay.speed = speed;
	st->replay.recorded_y = recorded_y;
	st->t = 0.0f;
	st->history_len = 0;
	st->history_head = 0;
	app_state_tick(st);
}
