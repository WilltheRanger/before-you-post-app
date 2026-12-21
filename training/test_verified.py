"""Keep independent human image-level checks out of segmentation training."""

import numpy as np
import pytest


def label(i, cls, flag=0, source="verification"):
    return f"{i:016x},{source},{cls},{flag}.0".encode()


def index(i, license="https://creativecommons.org/licenses/by/2.0/"):
    return f"{i:016x},train,a,b,{license},...".encode()


def test_only_verified_absences_across_all_names_count():
    from verified import selection

    labels = [
        b"ImageID,Source,LabelName,Confidence",
        label(1, "/m/03b6pr"),
        label(2, "/m/03b6pr"),
        label(2, "/m/04w67_", source="crowdsource-verification"),
        label(2, "/m/015qff"),
        label(3, "/m/015qbp", source="machine"),
        label(4, "/m/015qbp"),
        label(4, "/m/01g317", 1),
        label(5, "/m/015qbp", 1),
        label(5, "/m/015qbp", 0),
        label(6, "/m/015qff"),
        label(7, "/m/015qbp"),
        label(8, "/m/04jph85", 1),
        label(8, "/m/015qff"),
    ]
    metadata = [b"ImageID,Subset,OriginalURL,OriginalLandingURL,License,..."]
    metadata.extend(index(i) for i in range(1, 9) if i != 7)
    metadata.append(index(7, "other"))
    chosen = selection(iter(labels), iter(metadata), {f"{6:016x}"})
    assert set(chosen) == {f"{2:016x}", f"{8:016x}"}
    # Only one label of the mailbox pair is insufficient. A verified
    # positive street sign cannot enter the comparison group.
    assert chosen[f"{2:016x}"][1:] == ("absent", 2 | 16)
    assert chosen[f"{8:016x}"][1:] == ("present", 8)
    assert all(value[0] in ("dev", "audit") for value in chosen.values())
    with pytest.raises(ValueError):
        selection(iter([labels[0], labels[-1], labels[1]]), iter(metadata), set())


def test_only_the_class_explicitly_checked_is_counted():
    from verified import measure

    masks = np.zeros((4, 64, 64), np.uint8)
    masks[0, 10:20, 10:20] = 4
    masks[0, 32:40, 32:40] = 1
    masks[1, 50:60, 10:20] = 3
    masks[3, :18, :6] = 5
    result = measure([("absent", 1 | 2), ("absent", 16), ("present", 2), ("present", 16)], masks)
    assert result["absent"] == [(1, 1), (0, 1), (0, 0), (0, 0), (0, 1)]
    assert result["present"] == [(0, 0), (0, 1), (0, 0), (0, 0), (1, 1)]
    with pytest.raises(ValueError):
        measure([("absent", 1)], masks)
    with pytest.raises(ValueError):
        measure([("present", 0)], masks[:1])


def test_point_check_excludes_reserved_images_and_rejects_unclear_votes():
    from points import selection

    def mark(i, code, x="0.25", votes=3, source="ih", status="yes"):
        return f"{i:016x},{x},1.0,{code},{status},{source},{votes},0,0,discard".encode()

    rows = [
        b"ImageId,X,Y,Label,EstimatedYesNo,Source,YesVotes,NoVotes,UnsureVotes,TextLabel",
        mark(1, "/m/0bjyj5"),
        mark(1, "/m/03b6pr", x="1", votes=1, source="ff"),
        mark(2, "/m/03b6pr", votes=1),
        mark(3, "/m/015qbp", status="unsure"),
        mark(4, "/m/015qbp"),
        mark(4, "/m/01g317"),
        mark(5, "/m/015qbp", x="-0.2"),
        mark(6, "/m/015qff"),
        mark(7, "/m/015qbp"),
        mark(8, "/m/04jph85", x="0"),
    ]
    metadata = [b"ImageID,Subset,OriginalURL,OriginalLandingURL,License,..."]
    metadata.extend(index(i) for i in range(1, 9) if i != 7)
    metadata.append(index(7, "other"))
    chosen = selection(iter(rows), iter(metadata), {f"{6:016x}"})
    assert chosen == {
        f"{1:016x}": (2, [(1, 16, 63), (2, 63, 63)]),
        f"{8:016x}": (4, [(4, 0, 63)]),
    }
    with pytest.raises(ValueError):
        selection(iter([rows[0], rows[-1], rows[1]]), iter(metadata), set())


def test_class_somewhere_in_the_image_is_not_a_hit_on_an_annotated_point():
    from points import measure

    masks = np.zeros((2, 64, 64), dtype=np.uint8)
    masks[0, 4, 12] = 4
    masks[0, 8, 32] = 1
    masks[1, 3, 5] = 4
    labels = [[(4, 12, 4), (4, 32, 8), (5, 12, 4)], [(4, 5, 4)]]
    counts = measure(labels, masks)
    assert counts[3].tolist() == [2, 1, 2, 1, 3]
    assert counts[4].tolist() == [0, 0, 1, 0, 1]
    with pytest.raises(ValueError):
        measure(labels, masks[:1])
    with pytest.raises(ValueError):
        measure([[(4, -1, 5)]], masks[:1])
