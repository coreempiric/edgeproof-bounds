# Limitations

Edgeproof Bounds · CoreEmpiric. Small models. Proven limits.

Read this alongside the results. The wording below is deliberate.

- Proofs are for a named artifact, a named property, and a named input region. They are not a whole-system guarantee, and they are not a statement that the vehicle or the firmware is “safe”.
- The runtime safety layer is the deterministic gate. The model is a proposal.
- α-CROWN bounds are incomplete. A “unknown” row means the bound was too loose and no counterexample was found, not that the property holds.
- Marabou can return unsound UNSAT on some box queries for this ONNX graph. A concrete evaluation of the artifact is required before a row is recorded as proven. Where a concrete violation was found after an UNSAT, the row is disproven and the exit code is annotated.
- The `int8_dequant` proofs cover a float graph with dequantized int8 weights. They do not cover TFLite Micro integer kernels, compiler lowering, or on-target rounding.
- No on-target latency or energy numbers are reported. Those require a board measurement, which is pending.
- Training data is synthetic, with a fixed seed. It is designed to match a simple range-and-speed teacher, not a particular field site.
- P-STOP uses a 0.02 m/s “stop” threshold, not a braking-distance model of a real vehicle.
- P-MONO is local to the listed boxes and δ ranges. It is not a global monotonicity claim.
- The PC simulator and the board firmware share the UI and the gate rules. They do not use the same model artifact (simulator default: float ONNX / numpy; board: int8 TFLite Micro).
- This material is not a certification argument, a conformity assessment, or a claim of regulatory compliance.
