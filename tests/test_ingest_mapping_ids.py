import pytest

from lead_pipeline.config import REPO_ROOT, ConfigError
from lead_pipeline.ids import IdCollisionError, assign_lead_ids, make_lead_id
from lead_pipeline.ingest import IngestError, read_csv
from lead_pipeline.mapping import apply_mapping, build_alias_lookup, map_columns
from lead_pipeline.pipeline import process_batch

DATA = REPO_ROOT / "data" / "input"


def test_ingest_every_row_is_accounted_for():
    result = read_csv(DATA / "leads_malformed_rows.csv")
    assert result.quarantined
    assert result.blank_rows >= 1
    assert all(i.reason and i.row_number > 0 for i in result.quarantined)
    raw_rows = (DATA / "leads_malformed_rows.csv").read_text(encoding="utf-8").splitlines()
    assert result.total_rows == len(raw_rows) - 1


def test_ingest_missing_file_is_file_level_error(tmp_path):
    with pytest.raises(IngestError):
        read_csv(tmp_path / "nope.csv")


def test_ingest_empty_file_is_file_level_error(tmp_path):
    path = tmp_path / "e.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(IngestError):
        read_csv(path)


def test_ingest_strips_bom_from_first_header():
    assert read_csv(DATA / "leads_alias_headers.csv").header[0] == "fname"


def test_malformed_batch_keeps_good_rows(cfg):
    batch = process_batch(DATA / "leads_malformed_rows.csv", cfg)
    assert [r.row_number for r in batch.records] == [1, 6]
    assert [q.row_number for q in batch.quarantined] == [2, 3]
    assert batch.blank_rows == 2


def test_alias_headers_map_and_unknown_columns_are_kept(cfg):
    batch = process_batch(DATA / "leads_alias_headers.csv", cfg)
    assert set(batch.unknown_columns) == {"utm_campaign", "Favorite Color"}
    first = batch.records[0]
    assert first.first_name == "Kendall" and first.email_normalized.endswith(".example")
    assert first.extra_fields["Favorite Color"] == "green"


def test_missing_required_column_rejects_file(cfg):
    with pytest.raises(IngestError, match="email"):
        process_batch(DATA / "leads_missing_email_column.csv", cfg)


def test_every_configured_alias_maps_to_its_field(cfg):
    for canonical, names in cfg["field_aliases"].items():
        for name in names:
            result = map_columns([f"  {name.upper()} "], cfg["field_aliases"], [])
            assert result.column_to_field == {0: canonical}


def test_duplicate_target_columns_first_wins_and_is_reported(cfg):
    result = map_columns(["Email", "email_address"], cfg["field_aliases"], [])
    assert result.column_to_field == {0: "email"} and result.duplicate_columns == ["email_address"]


def test_alias_claimed_by_two_fields_is_config_error():
    with pytest.raises(ConfigError):
        build_alias_lookup({"a": ["x"], "b": ["X"]})


def test_apply_mapping_fills_absent_fields_with_blank(cfg):
    header = ["Email", "Mystery"]
    mapping = map_columns(header, cfg["field_aliases"], [])
    canonical, extras = apply_mapping(
        ["a@b.example", "?"], header, mapping, list(cfg["field_aliases"])
    )
    assert canonical["email"] == "a@b.example" and canonical["company_name"] == ""
    assert extras == {"Mystery": "?"}


def test_id_is_deterministic_and_position_based():
    assert make_lead_id("f.csv", 3) == make_lead_id("f.csv", 3)
    assert make_lead_id("f.csv", 3) != make_lead_id("f.csv", 4)
    assert make_lead_id("f.csv", 3) != make_lead_id("g.csv", 3)


def test_id_unchanged_when_email_changes(cfg, tmp_path):
    header = "Email,Company\n"
    a, b = tmp_path / "x.csv", tmp_path / "y" / "x.csv"
    b.parent.mkdir()
    a.write_text(header + "bad,Acme\n", encoding="utf-8")
    b.write_text(header + "good@acme.example,Acme\n", encoding="utf-8")
    assert process_batch(a, cfg).records[0].lead_id == process_batch(b, cfg).records[0].lead_id


def test_id_collision_is_a_hard_error():
    with pytest.raises(IdCollisionError):
        assign_lead_ids("f.csv", list(range(1, 200)), length=1)


def test_ids_unique_in_real_batch(cfg):
    ids = [r.lead_id for r in process_batch(DATA / "leads.csv", cfg).records]
    assert len(set(ids)) == len(ids) == 122
