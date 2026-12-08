#include "gate.h"
#include "gate_const.h"

#include <math.h>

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

static float clearance_cap(float front)
{
	float slack = front - GATE_STOP_RANGE;

	if (slack <= 0.0f) {
		return 0.0f;
	}
	return clampf(sqrtf(2.0f * GATE_DECEL * slack), 0.0f, GATE_V_MAX);
}

static float side_cap(float left, float right)
{
	float side = left < right ? left : right;

	if (side <= 0.0f) {
		return 0.0f;
	}
	if (side >= GATE_SIDE_FULL) {
		return GATE_V_MAX;
	}
	return GATE_V_MAX * (side / GATE_SIDE_FULL);
}

struct gate_result gate_apply(float front, float left, float right,
			      float speed, float proposal)
{
	struct gate_result r;
	float cap_c = clearance_cap(front);
	float cap_s = side_cap(left, right);

	(void)speed;
	r.proposal = proposal;
	r.clearance_cap = cap_c;
	r.side_cap = cap_s;
	r.hard_stop = front < GATE_STOP_RANGE;

	if (r.hard_stop) {
		r.gated = GATE_STOP_OUTPUT;
		r.reason = "hard stop: front range below 0.50 m";
		return r;
	}

	r.gated = proposal;
	if (r.gated > cap_c) {
		r.gated = cap_c;
		r.reason = "clipped: clearance cap";
	} else if (r.gated > cap_s) {
		r.gated = cap_s;
		r.reason = "clipped: side cap";
	} else if (r.gated > GATE_V_MAX) {
		r.gated = GATE_V_MAX;
		r.reason = "clipped: v_max";
	} else if (r.gated < 0.0f) {
		r.gated = 0.0f;
		r.reason = "clipped: floor 0";
	} else {
		r.reason = "proposal accepted";
	}

	/* Apply any remaining caps if the first branch didn't catch a second one. */
	if (r.gated > cap_s) {
		r.gated = cap_s;
		r.reason = "clipped: side cap";
	}
	if (r.gated > GATE_V_MAX) {
		r.gated = GATE_V_MAX;
	}
	if (r.gated < 0.0f) {
		r.gated = 0.0f;
	}
	return r;
}
