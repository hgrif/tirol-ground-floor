"""Share-view staleness: the committed publish stamp vs the Blender GLBs on disk (tirol.share_view.status)."""

import json

from tirol.share_view import status as sv


def _glb(root, plan, data):
    p = sv.source_glb(root, plan)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def test_stale_current_unpublished_and_missing(tmp_path):
    a = _glb(tmp_path, "current", b"a")
    _glb(tmp_path, "optie_1", b"b")
    _glb(tmp_path, "optie_2", b"c")  # never published
    src = tmp_path / "source.json"
    src.write_text(json.dumps({"current": sv.sha256(a), "optie_1": sv.sha256(a)}))
    stamp = tmp_path / "stamp.json"
    sv.mark_published("v1", src, stamp)
    got = dict(sv.status(tmp_path, stamp))
    assert got == {
        "current": "current",
        "optie_1": "stale",
        "optie_2": "unpublished",
        "optie_3": "no model",
        "optie_4": "no model",
        "optie_5": "no model",
    }
    assert sv.stale_plans(tmp_path, stamp) == ["optie_1", "optie_2"]
    assert "optie_1, optie_2" in sv.hint(tmp_path, stamp)


def test_no_hint_when_up_to_date(tmp_path):
    srcs = {plan: sv.sha256(_glb(tmp_path, plan, plan.encode())) for plan, _ in sv.PLANS}
    src = tmp_path / "source.json"
    src.write_text(json.dumps(srcs))
    stamp = tmp_path / "stamp.json"
    sv.mark_published("v2", src, stamp)
    assert sv.hint(tmp_path, stamp) is None
    assert json.loads(stamp.read_text())["version"] == "v2"


def test_committed_stamp_covers_every_shared_plan():
    stamp = sv.load_stamp()
    assert set(stamp["sources"]) == {p for p, _ in sv.PLANS}
    assert stamp["slug"] == sv.SLUG


def test_cli_rejects_malformed_flags(tmp_path):
    assert sv.main(["--mark-published"]) == 2
    assert sv.main(["--mark-published", "--source", str(tmp_path / "src.json")]) == 2
    assert sv.main(["--mark-published", "v3", "--source"]) == 2
    assert sv.main(["--source", str(tmp_path / "src.json")]) == 2
    assert sv.main(["--help"]) == 0
