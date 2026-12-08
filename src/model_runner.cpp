#include "model_runner.h"
#include "model_data.h"

#include <cmath>
#include <cstdint>

#include <tensorflow/lite/micro/micro_interpreter.h>
#include <tensorflow/lite/micro/micro_mutable_op_resolver.h>
#include <tensorflow/lite/schema/schema_generated.h>

namespace {

constexpr int kTensorArenaSize = 32 * 1024;
alignas(16) uint8_t tensor_arena[kTensorArenaSize];

const tflite::Model *model = nullptr;
tflite::MicroInterpreter *interpreter = nullptr;
TfLiteTensor *input = nullptr;
TfLiteTensor *output = nullptr;

int8_t quantize(float value, const TfLiteTensor *t)
{
	float scale = t->params.scale;
	int zp = t->params.zero_point;
	int q = (int)lrintf(value / scale + (float)zp);
	if (q < -128) {
		q = -128;
	}
	if (q > 127) {
		q = 127;
	}
	return (int8_t)q;
}

float dequantize(int8_t q, const TfLiteTensor *t)
{
	return ((float)q - (float)t->params.zero_point) * t->params.scale;
}

} /* namespace */

int model_init(void)
{
	model = tflite::GetModel(g_speed_model);
	if (model->version() != TFLITE_SCHEMA_VERSION) {
		return -1;
	}

	/* The int8 graph is three FULLY_CONNECTED ops (ReLU is fused). */
	static tflite::MicroMutableOpResolver<4> resolver;
	if (resolver.AddFullyConnected() != kTfLiteOk) {
		return -2;
	}

	static tflite::MicroInterpreter static_interpreter(
		model, resolver, tensor_arena, kTensorArenaSize);
	interpreter = &static_interpreter;
	if (interpreter->AllocateTensors() != kTfLiteOk) {
		return -6;
	}
	input = interpreter->input(0);
	output = interpreter->output(0);
	if (!input || !output) {
		return -7;
	}
	return 0;
}

int model_infer(float front, float left, float right, float speed, float *out)
{
	if (!interpreter || !input || !output || !out) {
		return -1;
	}

	if (input->type == kTfLiteInt8) {
		input->data.int8[0] = quantize(front, input);
		input->data.int8[1] = quantize(left, input);
		input->data.int8[2] = quantize(right, input);
		input->data.int8[3] = quantize(speed, input);
	} else if (input->type == kTfLiteFloat32) {
		input->data.f[0] = front;
		input->data.f[1] = left;
		input->data.f[2] = right;
		input->data.f[3] = speed;
	} else {
		return -2;
	}

	if (interpreter->Invoke() != kTfLiteOk) {
		return -3;
	}

	if (output->type == kTfLiteInt8) {
		*out = dequantize(output->data.int8[0], output);
	} else if (output->type == kTfLiteFloat32) {
		*out = output->data.f[0];
	} else {
		return -4;
	}
	return 0;
}
