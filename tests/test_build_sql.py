from build_sql import (
    co_missing_sql,
    daily_coverage_sql,
    field_coverage_sql,
    field_present,
    ga4_field_problem,
    ga4_schema_sql,
    item_present,
    value_type_sql,
)


def test_item_present_for_text_excludes_not_set():
    assert item_present("item_name", "string") == "item.item_name IS NOT NULL AND item.item_name != '(not set)'"


def test_item_present_for_numbers_only_checks_null():
    assert item_present("price", "number") == "item.price IS NOT NULL"


def test_field_present_for_event_params_checks_the_key():
    assert (
        field_present("event_params", "transaction_id")
        == "EXISTS(SELECT 1 FROM UNNEST(event_params) WHERE key = 'transaction_id')"
    )


def test_field_present_for_ecommerce_checks_null():
    assert field_present("ecommerce", "purchase_revenue") == "ecommerce.purchase_revenue IS NOT NULL"


def test_daily_coverage_sql_counts_each_field_per_day():
    sql = daily_coverage_sql(
        [
            ("purchase", "event_params", "transaction_id", "string"),
            ("purchase", "ecommerce", "purchase_revenue", "number"),
        ]
    )
    assert sql.count("UNION ALL") == 1
    assert "COUNTIF(ecommerce.purchase_revenue IS NOT NULL) AS present" in sql
    assert "AND event_name = 'purchase' GROUP BY event_date" in sql


def test_daily_coverage_sql_only_counts_events_with_products_for_items_fields():
    sql = daily_coverage_sql([("add_to_cart", "items", "quantity", "number")])
    assert "AND event_name = 'add_to_cart' AND ARRAY_LENGTH(items) > 0 GROUP BY" in sql


def test_field_present_for_items_checks_any_product():
    assert (
        field_present("items", "quantity", "number")
        == "EXISTS(SELECT 1 FROM UNNEST(items) AS item WHERE item.quantity IS NOT NULL)"
    )


def test_co_missing_sql_counts_each_pair_once():
    sql = co_missing_sql(
        "purchase",
        [
            ("event_params", "transaction_id", "string"),
            ("event_params", "tax", "number"),
            ("ecommerce", "purchase_revenue", "number"),
        ],
    )
    assert sql.count("UNION ALL") == 2
    assert "NOT (ecommerce.purchase_revenue IS NOT NULL) AS f2" in sql
    assert "'transaction_id' AS field_a, 'tax' AS field_b" in sql
    assert "COUNTIF(TRUE AND f0 AND f1) AS missing_both, COUNTIF(TRUE) AS total" in sql
    assert "items" not in sql


def test_value_type_sql_only_counts_planned_pairs():
    sql = value_type_sql([("purchase", "transaction_id"), ("add_to_cart", "ga_session_id")])
    assert (
        "(event_name = 'purchase' AND param.key = 'transaction_id') OR (event_name = 'add_to_cart' AND param.key = 'ga_session_id')"
        in sql
    )
    assert "COUNTIF(param.value.string_value IS NOT NULL) AS text_values" in sql
    assert sql.endswith("GROUP BY event_date, event_name, field_name")


def test_co_missing_sql_counts_items_pairs_only_on_records_with_products():
    sql = co_missing_sql("add_to_cart", [("items", "quantity", "number"), ("event_params", "page_location", "string")])

    assert "ARRAY_LENGTH(items) > 0 AS has_products" in sql
    assert "COUNTIF(has_products AND f0 AND f1) AS missing_both, COUNTIF(has_products) AS total" in sql


def test_field_present_reads_geo_device_and_top_level_columns():
    assert field_present("device", "device_category", "string") == (
        "device.category IS NOT NULL AND device.category != '(not set)'"
    )
    assert field_present("geo", "country", "string") == "geo.country IS NOT NULL AND geo.country != '(not set)'"
    assert field_present("top_level", "platform", "string") == "platform IS NOT NULL AND platform != '(not set)'"
    assert field_present("ecommerce", "purchase_revenue", "number") == "ecommerce.purchase_revenue IS NOT NULL"


def test_field_coverage_sql_measures_any_planned_ecommerce_field():
    sql = field_coverage_sql([("purchase", "ecommerce", "transaction_id", "string")])

    assert "COUNTIF(ecommerce.transaction_id IS NOT NULL AND ecommerce.transaction_id != '(not set)')" in sql
    assert "AND event_name = 'purchase' GROUP BY event_name" in sql


def test_co_missing_sql_negates_the_whole_condition_for_text_fields():
    sql = co_missing_sql("purchase", [("ecommerce", "transaction_id", "string"), ("event_params", "value", "number")])

    assert "NOT (ecommerce.transaction_id IS NOT NULL AND ecommerce.transaction_id != '(not set)') AS f0" in sql


def test_co_missing_sql_never_uses_a_field_name_as_a_column_name():
    # rows is an SQL keyword, Value and value differ only in case, and has_products is the products flag.
    fields = [
        ("event_params", "rows", "number"),
        ("event_params", "Value", "number"),
        ("event_params", "value", "number"),
        ("event_params", "has_products", "string"),
        ("items", "quantity", "number"),
    ]
    sql = co_missing_sql("purchase", fields)

    for field in ("rows", "Value", "value", "quantity"):
        assert f"AS {field}" not in sql
        assert f"AND {field}" not in sql
    assert sql.count("AS has_products") == 1
    assert "AS f0, NOT" in sql
    assert "AS f4, ARRAY_LENGTH(items) > 0 AS has_products" in sql
    assert "'Value' AS field_a, 'value' AS field_b, COUNTIF(TRUE AND f1)" in sql


def test_nested_device_fields_map_to_ga4_columns():
    assert field_present("device", "device_web_info_browser", "string").startswith(
        "device.web_info.browser IS NOT NULL"
    )


# Some columns of the GA4 sample export, as its INFORMATION_SCHEMA lists them.
SAMPLE_SCHEMA = {
    "device.category": "STRING",
    "device.time_zone_offset_seconds": "INT64",
    "device.web_info.browser": "STRING",
    "device.web_info": "STRUCT<browser STRING, browser_version STRING>",
    "ecommerce.purchase_revenue": "FLOAT64",
    "geo.country": "STRING",
    "items.quantity": "INT64",
    "platform": "STRING",
    "stream_id": "INT64",
}


def test_ga4_fields_must_name_a_real_column_of_the_planned_type():
    assert ga4_field_problem("device", "device_category", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("device", "device_web_info_browser", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("geo", "country", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("ecommerce", "purchase_revenue", "number", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("items", "quantity", "number", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("top_level", "platform", "string", SAMPLE_SCHEMA) is None
    assert ga4_field_problem("event_params", "anything_goes", "string", SAMPLE_SCHEMA) is None
    assert (
        ga4_field_problem("device", "screen_size", "string", SAMPLE_SCHEMA)
        == "the export has no column device.screen_size"
    )
    assert ga4_field_problem("items", "quantty", "number", SAMPLE_SCHEMA) == "the export has no column items.quantty"
    assert ga4_field_problem("top_level", "plaform", "string", SAMPLE_SCHEMA) == "the export has no column plaform"
    assert (
        ga4_field_problem("device", "time_zone_offset_seconds", "string", SAMPLE_SCHEMA)
        == "device.time_zone_offset_seconds holds a number, not a string"
    )
    assert ga4_field_problem("device", "web_info", "string", SAMPLE_SCHEMA).startswith("device.web_info holds STRUCT")


def test_ga4_fields_are_checked_against_the_export_being_audited():
    # A real export holds stream_id as text and has device.browser; the obfuscated sample does not.
    real_export = SAMPLE_SCHEMA | {"stream_id": "STRING", "device.browser": "STRING"}

    assert ga4_field_problem("top_level", "stream_id", "string", real_export) is None
    assert ga4_field_problem("device", "device_browser", "string", real_export) is None
    assert (
        ga4_field_problem("top_level", "stream_id", "string", SAMPLE_SCHEMA) == "stream_id holds a number, not a string"
    )


def test_ga4_schema_sql_reads_the_tables_in_the_date_range():
    sql = ga4_schema_sql("project.dataset.events_*", "20201101", "20210131")
    assert sql == (
        "SELECT DISTINCT field_path, data_type FROM `project.dataset.INFORMATION_SCHEMA.COLUMN_FIELD_PATHS` "
        "WHERE table_name BETWEEN 'events_20201101' AND 'events_20210131'"
    )
    assert ga4_schema_sql("project.dataset.events_20210131", "20201101", "20210131").endswith(
        "WHERE table_name = 'events_20210131'"
    )
