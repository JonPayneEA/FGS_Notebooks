from utils.ons_services import rank_services

LISTING = {"services": [
    {"name": "LRF_DEC_2024_EW_BUC", "type": "FeatureServer"},
    {"name": "Local_Resilience_Forums_December_2024_Boundaries_EW_BFE", "type": "MapServer"},
    {"name": "Local_Resilience_Forums_December_2023_Boundaries_EW_BGC", "type": "FeatureServer"},
    {"name": "Local_Resilience_Forums_December_2024_Boundaries_EW_BGC", "type": "FeatureServer"},
    {"name": "Local_Resilience_Forums_December_2024_Boundaries_EW_BFC", "type": "FeatureServer"},
]}


def test_the_current_year_comes_first_and_generalised_before_full_extent():
    got = rank_services(LISTING, [["resilience", "forum"], ["lrf"]])
    assert got[:3] == ["Local_Resilience_Forums_December_2024_Boundaries_EW_BGC", "Local_Resilience_Forums_December_2024_Boundaries_EW_BFC", "LRF_DEC_2024_EW_BUC"]


def test_only_feature_services_are_kept():
    assert all("BFE" not in n for n in rank_services(LISTING, [["resilience"]]))


def test_a_single_group_of_words_and_an_empty_listing_are_accepted():
    assert rank_services(LISTING, ["lrf"]) == ["LRF_DEC_2024_EW_BUC"]
    assert rank_services(None, ["lrf"]) == []


def test_names_and_codes_tables_are_not_offered():
    listing = {"services": [{"name": "LRF_DEC_2024_EW_NC", "type": "FeatureServer"}, {"name": "LRF_DEC_2024_EW_BGC", "type": "FeatureServer"}]}
    assert rank_services(listing, ["lrf"]) == ["LRF_DEC_2024_EW_BGC"]


def test_a_failed_read_reports_the_server_reply_without_raising():
    from utils.ons_services import server_reply
    assert isinstance(server_reply("http://127.0.0.1:9/none", timeout=2), str)


def test_the_layer_id_is_the_services_own_when_layer_zero_does_not_exist():
    from utils.ons_services import pick_layer_id
    meta = {"layers": [{"id": 3, "name": "points", "geometryType": "esriGeometryPoint"}, {"id": 4, "name": "LRF", "geometryType": "esriGeometryPolygon"}]}
    assert pick_layer_id(meta, 0) == 4
    assert pick_layer_id({"layers": [{"id": 0}, {"id": 1}]}, 0) == 0
    assert pick_layer_id({"layers": [{"id": 2}]}, 0) == 2
    assert pick_layer_id({"layers": []}, 0) is None and pick_layer_id(None, 0) is None


def test_a_url_that_cannot_be_described_is_left_alone():
    from utils.ons_services import with_real_layer
    u = "http://127.0.0.1:9/x/FeatureServer/0/query?where=1%3D1"
    assert with_real_layer(u, timeout=2) == u
    assert with_real_layer("http://x/y") == "http://x/y"
