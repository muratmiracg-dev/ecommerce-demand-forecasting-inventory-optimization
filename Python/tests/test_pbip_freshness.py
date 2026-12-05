"""The Power BI model embeds its tables; they must match the current Data/ files.

``Tools/build_pbip.py`` needs an external report template for a full rebuild, so after the
recursive back test (#21) the committed semantic model kept the earlier figures. This test
rebuilds each table definition with the tool's own functions and compares it with model.bim.
"""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("build_pbip", ROOT / "Tools" / "build_pbip.py")
build_pbip = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_pbip)


def test_embedded_tables_match_data() -> None:
    model_path = (
        build_pbip.OUTPUT_ROOT / f"{build_pbip.PROJECT_NAME}.SemanticModel" / "model.bim"
    )
    committed = {
        table["name"]: table
        for table in json.loads(model_path.read_text(encoding="utf-8"))["model"]["tables"]
    }
    measures = build_pbip.build_measures()
    frames = build_pbip.prepare_model_frames()
    assert list(committed) == list(frames)
    for name, (frame, type_map) in frames.items():
        expected = build_pbip.table_metadata(name, frame, type_map, measures.get(name))
        assert committed[name] == expected, f"PBIP table {name!r} is stale; run Tools/build_pbip.py"
