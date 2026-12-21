"""Store large constant weights as signed bytes. Keep activations in float32."""

from pathlib import Path

import numpy as np
import onnx
from onnx import helper, numpy_helper


def pack(source: Path, destination: Path):
    """Use one scale per output channel, matching the frozen training encoder."""
    model = onnx.load(source)
    graph = model.graph
    axes = {}
    for node in graph.node:
        if node.op_type in {"Conv", "MatMul", "Gemm"}:
            transposed = any(a.name == "transB" and a.i for a in node.attribute)
            axes[node.input[1]] = 0 if node.op_type == "Conv" or transposed else 1

    dequantize, params = [], []
    for value in graph.initializer:
        key = value.name
        if key not in axes or np.prod(value.dims) < 6000:
            params.append(value)
            continue
        x = numpy_helper.to_array(value)
        axis = axes[key]
        reduction = tuple(i for i in range(x.ndim) if i != axis)
        divisor = np.max(np.abs(x), axis=reduction, keepdims=True).clip(min=1e-8) / np.float32(127)
        quantized = np.rint(x / divisor).clip(-127, 127).astype(np.int8)
        scales = divisor.reshape(-1)
        inputs = [key + suffix for suffix in (".i8", ".step", ".zero")]
        arrays = [quantized, scales, np.zeros(scales.shape, np.int8)]
        params.extend(numpy_helper.from_array(a, name) for a, name in zip(arrays, inputs))
        dequantize.append(helper.make_node("DequantizeLinear", inputs, [key], axis=axis))

    nodes = list(graph.node)
    del graph.node[:]
    graph.node.extend(dequantize + nodes)
    del graph.initializer[:]
    graph.initializer.extend(params)
    onnx.checker.check_model(model)
    onnx.save(model, destination)
