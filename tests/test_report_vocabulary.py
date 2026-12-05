from core.report_vocabulary import field_label, plain_text, readable_mapping, readable_value


def test_plain_text_rewrites_internal_codes_as_words():
    assert plain_text("Reported top match score was 0.9312. match_status=matched.") == (
        "Reported top match score was 0.9312. Library match: matched."
    )
    assert plain_text("Provider candidate breadth: cod=4, materials_project=2.") == (
        "Provider candidate breadth: COD: 4, Materials Project: 2."
    )
    assert plain_text("Caution: xrd_no_match.") == "Caution: no accepted phase match."
    assert plain_text("Sample: Calcite; Library result source: cloud_search.") == "Sample: Calcite."


def test_plain_text_leaves_file_names_and_links_alone():
    text = "Read from calcite_ftir_sample.csv, see https://example.test/a_b?q=c_d and 10.1000/x_y."
    assert plain_text(text) == text


def test_field_and_value_labels():
    assert field_label("top_match_score") == "best match score"
    assert field_label("some_new_field") == "some new field"
    assert readable_value("spectral_no_match") == "no confident library match"
    assert readable_value(False) == "no"
    assert readable_mapping({"method": "savgol", "window_length": 11, "library_request_id": "libreq_1"}) == (
        "method: Savitzky–Golay; window length (points): 11"
    )
