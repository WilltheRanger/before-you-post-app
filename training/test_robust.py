import numpy as np
import torch


def test_training_jpeg_is_repeatable_and_retains_size_and_rgb_order():
    from train_context import recompress

    image = np.random.default_rng(20).integers(0, 50, size=(256, 256, 3), dtype="uint8")
    image[:, :, 0] += 175
    original = image.copy()
    result = recompress(image, np.random.default_rng(53))
    np.testing.assert_array_equal(image, original)
    np.testing.assert_array_equal(result, recompress(image, np.random.default_rng(53)))
    assert not np.array_equal(original, result)
    assert result.shape == image.shape and result.dtype == image.dtype
    assert result.flags.c_contiguous and result[:, :, 0].mean() > result[:, :, 2].mean() + 150


def test_robust_margin_excludes_box_guesses_and_requires_peaks_inside_the_label():
    from context import rank_margin
    from weak import UNKNOWN

    ids = torch.arange(1, 6)
    truth = torch.zeros((1, 16, 16), dtype=torch.long)
    logits = torch.zeros((1, 6, 16, 16))
    cls = torch.zeros((1, 5))

    def loss():
        return rank_margin((logits, cls, logits, logits), truth, ids).item()

    assert loss() == 0
    logits[0, 4, 2:5, 2:5] = 10
    assert loss() > 0
    truth[:, 2:5, 2:5] = UNKNOWN
    assert loss() == 0
    truth[:, 2:5, 2:5] = UNKNOWN + 4
    assert loss() == 0
    truth[:, 2:5, 2:5] = 4
    aligned = loss()
    truth[:] = 0
    truth[:, 9:12, 9:12] = 4
    assert aligned < loss()
    truth[:] = 0
    truth[:, 2:5, 2:5] = 1
    assert aligned < loss()
