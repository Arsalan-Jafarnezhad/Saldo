from config.app import APP_NAME, APP_SLUG, PRODUCT_NAME, PRODUCT_SLUG


def test_product_name_is_the_single_display_name_source():
    assert PRODUCT_NAME == "Saldo"
    assert APP_NAME == PRODUCT_NAME


def test_product_slug_is_derived_from_product_name():
    assert PRODUCT_SLUG == "saldo"
    assert APP_SLUG == PRODUCT_SLUG


def test_legacy_user_data_directory_is_not_derived_from_brand():
    from config.paths import DATA_DIRECTORY_NAME

    assert DATA_DIRECTORY_NAME == "AxiomLite Economy"
