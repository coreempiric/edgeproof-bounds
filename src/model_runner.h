#pragma once

#ifdef __cplusplus
extern "C" {
#endif

int model_init(void);

/* Run the on-target int8 TFLite Micro model. Returns 0 on success. */
int model_infer(float front, float left, float right, float speed, float *out);

#ifdef __cplusplus
}
#endif
