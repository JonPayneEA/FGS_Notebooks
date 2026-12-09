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
