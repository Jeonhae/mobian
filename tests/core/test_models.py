from mobian.core.models import RareCharEntry, Reading


def test_multi_reading_tsv_serialization():
    entry = RareCharEntry(
        char="行",
        readings=[
            Reading("xíng", ["形", "刑"], ["行走", "实行"]),
            Reading("háng", ["航", "杭"], ["行列", "行业"]),
        ],
        examples=["三人行，必有我师焉。"],
        variants=["通“形”"],
        proper_name_reading="",
        updated_at="2026-11-20T10:00:00+08:00",
    )
    assert entry.tsv_fields() == (
        "行",
        "xíng / háng",
        "xíng：形、刑；háng：航、杭",
        "xíng：行走；实行；háng：行列；行业",
        "三人行，必有我师焉。",
        "通“形”",
        "",
        "2026-11-20T10:00:00+08:00",
    )


def test_optional_fields_are_empty_strings():
    entry = RareCharEntry("龘", [Reading("dá", [], ["龙飞之貌"])])
    row = entry.tsv_row()
    assert row["同音字"] == ""
    assert row["文言语境例句"] == ""
    assert row["异体通假"] == ""
    assert row["专名读音"] == ""


def test_non_bmp_char_is_preserved():
    entry = RareCharEntry("𠀀", [Reading("hē", ["诃"], ["古同“诃”"])])
    assert entry.tsv_row()["字"] == "𠀀"


def test_with_char_changes_only_char():
    entry = RareCharEntry("甲", [Reading("jiǎ", [], ["天干第一位"])])
    fixed = entry.with_char("乙")
    assert fixed.char == "乙"
    assert fixed.readings == entry.readings
