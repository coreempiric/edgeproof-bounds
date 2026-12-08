#pragma once

#include <stdbool.h>

struct gate_result {
	float gated;
	float proposal;
	const char *reason;
	bool hard_stop;
	float clearance_cap;
	float side_cap;
};

struct gate_result gate_apply(float front, float left, float right,
			      float speed, float proposal);
