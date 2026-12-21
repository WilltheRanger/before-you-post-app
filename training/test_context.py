"""Numerical and data-contract checks for the phone's contextual segmenter."""

import numpy as np
import onnx
import onnxruntime as ort
import pytest
import torch
from torch import nn


def test_runtime_runner_accepts_only_reduced_pixels_and_complete_results(tmp_path, monkeypatch):
    import evaluate

    example = np.zeros((256, 256, 3), np.uint8)
    model = tmp_path / "test.onnx"
    received = []

    def respond(args, *, input, stdout, check):
        assert "--wasm" in args and "--context" in args and str(model) in args
        assert check and stdout == evaluate.subprocess.PIPE
        received.append(input)
        return evaluate.subprocess.CompletedProcess(args, 0, bytes(64 * 64 * 2))

    monkeypatch.setattr(evaluate.subprocess, "run", respond)
    raw, filtered = evaluate.wasm_phone(model, [example], context=True)
    assert received == [example.tobytes()]
    assert raw.shape == filtered.shape == (1, 64, 64)
    with pytest.raises(ValueError, match="pixels"):
        evaluate.wasm_phone(model, [example.astype(float)], context=True)
    with pytest.raises(ValueError, match="pixels"):
        evaluate.wasm_phone(model, [example[:100]], context=True)
    with pytest.raises(ValueError, match="output"):
        evaluate.wasm_phone(model, [example, example], context=True)


def test_native_comparison_reuses_the_same_normalised_rgb_for_lamp_checks(monkeypatch):
    from types import SimpleNamespace

    import evaluate

    name_order = ("masks", "patch", "local", "scene", "recognition")
    images = [np.zeros((256, 256, 3), dtype=np.uint8) for _ in range(2)]
    images[0][31, 4] = [10, 246, 218]
    images[1][125, 210] = [250, 22, 12]
    plane = np.zeros((1, 6, 64, 64), dtype=np.float32)
    scores = [plane, plane, plane, np.zeros((1, 5), dtype=np.float32), plane]
    original = []

    class Session:
        def get_outputs(self):
            return [SimpleNamespace(name=k, shape=v.shape) for k, v in zip(name_order, scores, strict=True)]

        def run(self, names, feed):
            assert tuple(names) == name_order
            original.append(feed["image"].tobytes())
            return scores

    def respond(args, *, input, stdout, check):
        prefix = b"".join(output.tobytes() for output in scores)
        assert "--rgb" in args
        assert input == b"".join(prefix + pixels for pixels in original)
        return evaluate.subprocess.CompletedProcess(args, 0, bytes(2 * 64 * 64))

    monkeypatch.setattr(evaluate.ort, "InferenceSession", lambda *a, **kw: Session())
    monkeypatch.setattr(evaluate.subprocess, "run", respond)
    _, predictions = evaluate.phone("unused", images)
    assert original == [(img.transpose(2, 0, 1).astype(np.float32) / 255).tobytes() for img in images]
    assert predictions.shape == (2, 64, 64)


def test_paint_audit_counts_only_actual_changes_and_never_sends_labels(tmp_path, monkeypatch):
    import evaluate
    from street import paint_summary

    rgb = np.full((256, 256, 3), 127, np.uint8)
    known = np.zeros((256, 256), np.uint8)
    known[0, 0] = 4
    blank = np.zeros_like(known)
    delta = blank.copy()
    delta[0, :4] = [22, 12, 9, 1]
    detected = np.zeros((64, 64), np.uint8)
    detected[:5, :5] = 4
    applied = detected.copy()
    detected[35:42, 10:15] = 5
    summary = []

    def respond(args, *, input, stdout, check):
        assert "--paint" in args and input == rgb.tobytes() * 2
        # A recoloured sign and a review-only signal. The next frame is blank.
        header = bytes([1, 0]) + (4200).to_bytes(2, "little") + (300).to_bytes(4, "little")
        painted = bytes(64**2) + detected.tobytes() + header + delta.tobytes() + applied.tobytes()
        return evaluate.subprocess.CompletedProcess(args, 0, painted + bytes(len(painted)))

    monkeypatch.setattr(evaluate.subprocess, "run", respond)
    raw, filtered = evaluate.wasm_phone(tmp_path / "model", [rgb, rgb], context=True, paint=summary)
    assert not raw.any() and not filtered[1].any()
    np.testing.assert_array_equal(filtered[0], detected)
    np.testing.assert_array_equal(summary[0].applied, applied)
    assert not summary[1].applied.any()
    assert paint_summary([(rgb, known), (rgb, blank)], summary) == {
        "recolours": 1,
        "max_fill_candidates": 0,
        "photos": 1,
        "comparison_photos": 0,
        "shift_10": 2,
        "outside_labels_10": 1,
        "peak": 22,
        "peak_luma": 0.42,
        "sharp_transitions": 300,
    }
    with pytest.raises(ValueError, match="count"):
        paint_summary([(rgb, known)], summary)


def test_packed_weights_use_independent_scales_and_keep_the_float_interface(tmp_path):
    from pack_weights import pack

    # Cover convolution, a transposed linear weight and an untransposed one.
    class Tiny(nn.Module):
        def __init__(self):
            super().__init__()
            self.conv = nn.Conv2d(3, 96, 5)
            self.linear = nn.Linear(96, 128)
            self.project = nn.Parameter(torch.randn(128, 80) * 0.1)

        def forward(self, x):
            return self.linear(self.conv(x).mean((2, 3))) @ self.project

    torch.manual_seed(27)
    model = Tiny().eval()
    with torch.no_grad():
        model.conv.weight[1].zero_()
        model.conv.weight[2] *= 15
    image = torch.rand(1, 3, 20, 20)
    expected = model(image).detach().numpy()
    raw, compressed = tmp_path / "original.onnx", tmp_path / "packed.onnx"
    torch.onnx.export(model, image, raw, input_names=["image"], opset_version=17, dynamo=False)
    pack(raw, compressed)
    assert compressed.stat().st_size < raw.stat().st_size * 0.45
    graph = onnx.load(compressed)
    assert sum(node.op_type == "DequantizeLinear" for node in graph.graph.node) == 3
    # The default CPU optimizer can fuse byte weights with MatMul, using
    # different rounding. Check the graph exactly and the fused path separately.
    options = ort.SessionOptions()
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    exact = ort.InferenceSession(str(compressed), options, providers=["CPUExecutionProvider"])
    (actual,) = exact.run(None, {"image": image.numpy()})
    # Compare the runtime result with a separate implementation of the
    # per-output rounding rule. The large channel amplifies rounding error.
    with torch.no_grad():
        for value in (model.conv.weight, model.linear.weight, model.project.T):
            for channel in value:
                scale = channel.abs().max().clamp_min(1e-8) / 127
                channel.copy_(torch.round(channel / scale) * scale)
    np.testing.assert_allclose(actual, model(image).detach().numpy(), atol=1e-5)
    optimized = ort.InferenceSession(str(compressed), providers=["CPUExecutionProvider"])
    (fused,) = optimized.run(None, {"image": image.numpy()})
    for output in (actual, fused):
        assert np.linalg.norm(output - expected) < 0.02 * np.linalg.norm(expected)
        assert np.isfinite(output).all()


def test_corrupted_encoder_is_rejected_before_parsing_weights(tmp_path, monkeypatch):
    from encoder import checkpoint

    def unexpected(*args, **kwargs):
        pytest.fail("A corrupt local file should fail the integrity check")

    monkeypatch.setattr("httpx.stream", unexpected)
    (tmp_path / "dinov2-small.safetensors").write_bytes(b"wrong weights")
    with pytest.raises(ValueError, match="digest"):
        checkpoint(tmp_path)


def test_recognition_uses_only_pinned_rows_and_combines_local_and_scene_evidence(tmp_path, monkeypatch):
    import encoder

    path = tmp_path / "dinov2-small-head.pth"
    path.write_bytes(b"corrupt weights")
    with pytest.raises(ValueError, match="digest"):
        encoder.Recognition(tmp_path)
    w = torch.zeros(1000, 768)
    b = torch.zeros(1000)
    for k, row in enumerate([412, 637, 704, 919, 920]):
        w[row, k] = 1
        w[row, 384 + k] = 2
        b[row] = k
    torch.save({"weight": w, "bias": b}, path)
    monkeypatch.setattr(encoder, "CLASSIFIER_DIGEST", encoder.sha256(path.read_bytes()).hexdigest())
    head = encoder.Recognition(tmp_path)
    assert sum(t.numel() for t in head.state_dict().values()) == 16 * 769
    features = torch.zeros(2, 768, 64, 64)
    features[0, :5, :32] = 4
    features[0, 384:] = 500
    features[1, 2] = 400
    features[1, 3] = -400
    cls = torch.ones(2, 384)
    scores = head(features, cls)
    assert scores.shape == (2, 6, 64, 64)
    # Patch response 4 + bias in the top half. The scene response is
    # class token 1 + twice the spatial mean 2 + bias in both halves.
    torch.testing.assert_close(scores[0, :5, 1, 1], (torch.arange(5) + 4.3) / 20)
    torch.testing.assert_close(scores[0, :5, -1, 1], (torch.arange(5) + 1.5) / 20)
    assert torch.all(scores[1, 2] == 1) and torch.all(scores[1, 3] == 0)
    assert not scores[:, 5].any()


def test_a_container_must_win_in_the_scene_and_at_the_candidate(tmp_path, monkeypatch):
    import encoder

    path = tmp_path / "dinov2-small-head.pth"
    w = torch.zeros(1000, 768)
    w[412, 0] = w[756, 1] = w[478, 2] = 1
    torch.save({"weight": w, "bias": torch.zeros(1000)}, path)
    monkeypatch.setattr(encoder, "CLASSIFIER_DIGEST", encoder.sha256(path.read_bytes()).hexdigest())
    head = encoder.Recognition(tmp_path)
    features = torch.zeros(3, 768, 28, 28)
    features[:, 0] = 8
    features[:, 1, :, :14] = 10
    # The other container only has a local match. It can't borrow the
    # first container's scene score to suppress a bin on the right.
    features[:, 2, :, 14:] = 15
    cls = torch.zeros(3, 384)
    cls[:, :2] = torch.tensor([[6, 13], [8, 11], [10, 13]])
    rival = head(features, cls)[:, 5]
    assert rival[0, 32, 8] == 1 and rival[0, 32, 55] == 0
    assert not rival[1:].any()


def test_native_evaluation_uses_classifier_for_uncertain_mailbox_without_its_labels(tmp_path, monkeypatch):
    import evaluate

    zero = np.zeros((1, 6, 64, 64), np.float32)
    mask = zero.copy()
    mask[0, 1, 20:32, 20:28] = 0.6
    recognition = np.zeros((1, 5, 64, 64), np.float32)
    recognition[0, 1, 18:34, 18:30] = 0.8
    scores = {
        "masks": mask,
        "scene": np.zeros((1, 5), np.float32),
        "local": zero,
        "patch": mask,
        "recognition": recognition,
    }

    class Session:
        def get_outputs(self):
            from types import SimpleNamespace

            return [SimpleNamespace(name=name, shape=tensor.shape) for name, tensor in scores.items()]

        def run(self, names, batch):
            assert list(batch) == ["image"]
            return [scores[name] for name in names]

    monkeypatch.setattr(evaluate.ort, "InferenceSession", lambda *args, **kwargs: Session())
    examples = [np.zeros((256, 256, 3), np.uint8)]
    _, q = evaluate.phone(tmp_path / "model.onnx", examples)
    assert np.count_nonzero(q == 2) == 96
    scores["recognition"] = np.concatenate([recognition, zero[:, :1]], axis=1)
    _, extended = evaluate.phone(tmp_path / "model.onnx", examples)
    np.testing.assert_array_equal(q, extended)
    del scores["recognition"]
    _, legacy = evaluate.phone(tmp_path / "model.onnx", examples)
    assert not np.any(legacy)


def test_context_head_aligns_semantic_patches_with_the_local_silhouettes():
    from context import Fusion

    torch.set_num_threads(2)
    head = Fusion().eval()
    image = torch.rand(2, 3, 256, 256)
    features = torch.rand(2, 768, 28, 28)
    cls = torch.rand(2, 384)
    with torch.no_grad():
        masks, presence, patches, local = head(image, features, cls)
        assert masks.shape == patches.shape == local.shape == (2, 6, 64, 64)
        assert presence.shape == (2, 5)
        torch.testing.assert_close(local, head.local(image))
        alternative = head(image, features.flip(2), cls)
        assert not torch.allclose(alternative[0], masks)
        torch.testing.assert_close(alternative[-1], local)


def test_training_handles_frames_without_any_objects_and_tiny_foregrounds():
    from context import objective

    ids, weights = torch.arange(1, 6), torch.ones(6)
    for size in (0, 1, 8, 4096):
        y = torch.zeros(2, 64, 64, dtype=torch.long)
        y[0].view(-1)[:size] = 5
        out = [torch.zeros(2, 6, 64, 64, requires_grad=True) for _ in range(3)]
        out.insert(1, torch.zeros(2, 5, requires_grad=True))
        loss = objective(out, y, ids, weights)
        loss.backward()
        assert torch.isfinite(loss)
        for tensor in out:
            assert torch.isfinite(tensor.grad).all()
        if size:
            assert out[0].grad[0, 5, 0, 0] < 0
        assert out[0].grad[1, 0, 0, 0] < 0


def test_checkpoint_ranking_uses_the_correct_class_and_comparison_peaks():
    from train_context import development

    y = np.zeros((4, 64, 64), dtype=np.uint8)
    y[0, 8:14, 8:14] = 5
    y[1, 8:14, 8:14] = 1
    scores = np.eye(6)[y].transpose(0, 3, 1, 2).copy()
    iou, recall = development(scores, y)
    assert iou[4] == iou[0] == recall == 1
    scores[0, 4] = scores[0, 5]
    scores[0, 5] = 0
    assert development(scores, y)[1] == 0.5
    scores[2:, 4] = 1
    assert development(scores, y)[1] == 0


def test_random_close_views_keep_colours_and_labels_in_register():
    from train_context import view

    y = np.zeros((256, 256), dtype=np.uint8)
    y[15:60, 165:205] = 1
    y[120:175, 115:150] = 5
    x = np.repeat(((y > 0) * 255).astype(np.uint8)[..., None], 3, axis=2)
    rng = np.random.default_rng(287)
    for _ in range(25):
        image, mask = view(x, y, rng)
        assert set(np.unique(mask)) <= {0, 1, 5}
        assert np.mean((image[2::4, 2::4, 0] > 127) == (mask > 0)) > 0.98


def test_defocused_light_distractors_retain_the_source_and_are_repeatable():
    from train_context import lights

    original = np.full((256, 256, 3), 112, dtype=np.uint8)
    a = lights(original, np.random.default_rng(81))
    b = lights(original, np.random.default_rng(81))
    assert np.all(original == 112)
    np.testing.assert_array_equal(a, b)
    assert a.shape == original.shape and a.dtype == original.dtype
    assert np.median(a) < 100 and a.max() >= 160
    assert not np.array_equal(a, lights(original, np.random.default_rng(82)))
