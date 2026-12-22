"""Creates or updates the QuickSight datasets (SPICE), analysis and dashboard.

Needs AWS credentials, and the data source `smp-visakh-redshift`, which is made
by hand in QuickSight because it holds the database password.
Only items whose id starts with `smp-visakh` are touched.

Usage: python quicksight/deploy_dashboard.py --user <part of the QuickSight user name>
"""
import argparse
import time

import boto3

PREFIX = "smp-visakh"
SOURCE = f"{PREFIX}-redshift"
TAGS = [{"Key": "project", "Value": "smart-meter-pipeline"}, {"Key": "owner", "Value": "visakh"}]

BLUE, ORANGE, TEAL, RED, GOLD, NAVY, PURPLE = (
    "#2563EB", "#F97316", "#0D9488", "#DC2626", "#EAB308", "#0F2A4A", "#7C3AED")

# ---------- Datasets: one per Gold view. (database column, dashboard name, type) ----------
S, I, D, T = "STRING", "INTEGER", "DECIMAL", "DATETIME"

DATASETS = {
    "daily": ("daily-usage", """
SELECT reading_date, region, readings, total_kwh, corrected_readings,
       CASE WHEN reading_date <= DATE '2026-12-19' THEN 'Full load' ELSE 'Incremental load' END AS load_type
FROM gold.gold_daily_usage""", [
        ("reading_date", "Date", T), ("region", "Region", S), ("readings", "Readings", I),
        ("total_kwh", "Energy (kWh)", D), ("corrected_readings", "Corrected readings", I),
        ("load_type", "Loaded by", S)]),
    "tariff": ("usage-by-tariff", """
SELECT tariff_type, customers, active_customers, total_kwh, est_cost_gbp
FROM gold.gold_usage_by_tariff""", [
        ("tariff_type", "Tariff", S), ("customers", "Customers", I),
        ("active_customers", "Active customers", I), ("total_kwh", "Energy (kWh)", D),
        ("est_cost_gbp", "Estimated cost", D)]),
    "customer": ("customer-summary", """
SELECT customer_id, region, tariff_type, property_type, status, total_kwh, est_cost_gbp
FROM gold.gold_customer_summary""", [
        ("customer_id", "Customer", S), ("region", "Region", S), ("tariff_type", "Tariff", S),
        ("property_type", "Property type", S), ("status", "Status", S),
        ("total_kwh", "Energy (kWh)", D), ("est_cost_gbp", "Estimated cost", D)]),
    # A run is a rerun when the same source folder was already processed before
    "health": ("pipeline-health", """
SELECT run_number, load_type, rows_read, duplicates_removed, rows_rejected, rows_inserted,
       rows_updated, tariff_changes, reject_rate_pct, silver_rows_loaded,
       rejected_missing_field, rejected_invalid_kwh, rejected_invalid_date, rejected_unknown_meter,
       CASE WHEN rn > 1 THEN 'Yes' ELSE 'No' END AS is_rerun,
       run_number || '. ' ||
       CASE WHEN load_type = 'Full load' THEN 'Full load'
            WHEN source LIKE '%correction%' THEN 'Fixes ' || day_label
            ELSE 'New ' || day_label END ||
       CASE WHEN rn > 1 THEN ' (rerun test)' ELSE '' END AS run_label
FROM (SELECT h.*,
             ROW_NUMBER() OVER (PARTITION BY source ORDER BY started_at) AS rn,
             CASE WHEN source LIKE 'stream/%'
                  THEN LTRIM(SUBSTRING(RIGHT(RTRIM(source, '/'), 10), 9, 2), '0') || ' Dec' END AS day_label
      FROM gold.gold_pipeline_health h) x""", [
        ("run_number", "Run number", I), ("load_type", "Load type", S), ("rows_read", "Read", I),
        ("duplicates_removed", "Duplicates", I), ("rows_rejected", "Rejected", I),
        ("rows_inserted", "Inserted", I), ("rows_updated", "Updated", I),
        ("tariff_changes", "Tariff changes", I), ("reject_rate_pct", "Reject rate %", D),
        ("silver_rows_loaded", "Trusted readings", I),
        ("rejected_missing_field", "Missing field", I), ("rejected_invalid_kwh", "Impossible kWh", I),
        ("rejected_invalid_date", "Invalid date", I), ("rejected_unknown_meter", "Unknown meter", I),
        ("is_rerun", "Rerun", S), ("run_label", "Run", S)]),
}

# ---------- Small helpers for the dashboard definition ----------
def col(ds, name):
    return {"DataSetIdentifier": ds, "ColumnName": name}

def dim(fid, ds, name):
    return {"CategoricalDimensionField": {"FieldId": fid, "Column": col(ds, name)}}

def num(fid, ds, name, decimals=0, suffix=None, gbp=False, agg="SUM"):
    fmt = {"DecimalPlacesConfiguration": {"DecimalPlaces": decimals},
           "SeparatorConfiguration": {"ThousandsSeparator": {"Symbol": "COMMA", "Visibility": "VISIBLE"}},
           "NumberScale": "NONE"}
    if suffix:
        fmt["Suffix"] = suffix
    if gbp:
        fmt["Symbol"] = "GBP"
    key = "CurrencyDisplayFormatConfiguration" if gbp else "NumberDisplayFormatConfiguration"
    field = {"FieldId": fid, "Column": col(ds, name),
             "FormatConfiguration": {"FormatConfiguration": {key: fmt}}}
    if agg:
        field["AggregationFunction"] = {"SimpleNumericalAggregation": agg}
    return {"NumericalMeasureField": field}

def title(text):
    return {"Visibility": "VISIBLE", "FormatText": {"PlainText": text}}

HIDE = {"Visibility": "HIDDEN"}
SHOW = {"Visibility": "VISIBLE"}

def kpi(vid, text, value, color=NAVY):
    return {"KPIVisual": {"VisualId": vid, "Title": title(text), "Subtitle": HIDE,
                          "ChartConfiguration": {
                              "FieldWells": {"Values": [value]},
                              "KPIOptions": {"PrimaryValueFontConfiguration": {
                                  "FontColor": color, "FontWeight": {"Name": "BOLD"},
                                  "FontSize": {"Relative": "LARGE"}}}}}}

def bar(vid, text, category, values, subtitle=None, colors=None, horizontal=False, stacked=False,
        labels=True, legend=False, sort=None, limit=None, palette=None, color_map=None, label_color="#334155"):
    wells = {"Category": category, "Values": values}
    if colors:
        wells["Colors"] = colors
    config = {"FieldWells": {"BarChartAggregatedFieldWells": wells},
              "Orientation": "HORIZONTAL" if horizontal else "VERTICAL",
              "BarsArrangement": "STACKED" if stacked else "CLUSTERED",
              "DataLabels": {"Visibility": "VISIBLE" if labels else "HIDDEN", "Overlap": "DISABLE_OVERLAP",
                             "LabelColor": label_color},
              "CategoryAxis": {"ScrollbarOptions": HIDE},
              "Legend": {"Visibility": "VISIBLE", "Position": "TOP", "Title": HIDE} if legend else HIDE,
              "CategoryLabelOptions": HIDE, "ValueLabelOptions": HIDE, "ColorLabelOptions": HIDE}
    if labels:  # the numbers are on the bars, so the axis would only repeat them
        config["ValueAxis"] = {"GridLineVisibility": "HIDDEN", "TickLabelOptions": {"LabelOptions": HIDE}}
    if sort:
        config["SortConfiguration"] = {"CategorySort": [{"FieldSort": {"FieldId": sort[0], "Direction": sort[1]}}]}
        if limit:
            config["SortConfiguration"]["CategoryItemsLimit"] = {"ItemsLimit": limit, "OtherCategories": "EXCLUDE"}
    if palette or color_map:
        config["VisualPalette"] = {}
        if palette:
            config["VisualPalette"]["ChartColor"] = palette
        if color_map:
            config["VisualPalette"]["ColorMap"] = [
                {"Element": {"FieldId": f, "FieldValue": v}, "Color": c} for f, v, c in color_map]
    sub = {"Visibility": "VISIBLE", "FormatText": {"PlainText": subtitle}} if subtitle else HIDE
    return {"BarChartVisual": {"VisualId": vid, "Title": title(text), "Subtitle": sub, "ChartConfiguration": config}}

def text_box(tid, heading, line):
    return {"SheetTextBoxId": tid, "Content":
            f'<text-box><inline font-size="24px" color="{NAVY}"><b>{heading}</b></inline><br/>'
            f'<inline font-size="14px" color="#475569">{line}</inline></text-box>'}

def layout(rows):
    """rows: list of (height, [(element id, type, width out of 36), ...])"""
    elements, y = [], 0
    for height, items in rows:
        x = 0
        for eid, kind, width in items:
            elements.append({"ElementId": eid, "ElementType": kind, "ColumnIndex": x, "ColumnSpan": width,
                             "RowIndex": y, "RowSpan": height})
            x += width
        y += height
    return [{"Configuration": {"GridLayout": {"Elements": elements, "CanvasSizeOptions": {
        "ScreenCanvasSizeOptions": {"ResizeOption": "FIXED", "OptimizedViewPortWidth": "1600px"}}}}}]

V, TB = "VISUAL", "TEXT_BOX"

def build_definition(arns):
    business = {
        "SheetId": "business", "Name": "Business overview",
        "TextBoxes": [text_box("t1", "UK Smart Meter Energy: Business overview",
                               "Trusted readings only. Costs are illustrative, using current tariff rates. All data is synthetic.")],
        "Visuals": [
            kpi("k1", "Total energy", num("k1v", "daily", "Energy (kWh)", suffix=" kWh"), BLUE),
            kpi("k2", "Average energy per day", num("k2v", "daily", "Average daily kWh", suffix=" kWh", agg=None), BLUE),
            kpi("k3", "Active customers", num("k3v", "tariff", "Active customers"), TEAL),
            kpi("k4", "Estimated cost (illustrative)", num("k4v", "tariff", "Estimated cost", gbp=True), PURPLE),
            bar("trend", "Energy used per day (kWh)",
                [{"DateDimensionField": {"FieldId": "trd", "Column": col("daily", "Date"), "DateGranularity": "DAY",
                  "FormatConfiguration": {"DateTimeFormat": "D MMM"}}}],
                [num("trv", "daily", "Energy (kWh)")], colors=[dim("trc", "daily", "Loaded by")],
                subtitle="Blue days came from the full load, orange days were added by incremental loads. "
                         "22 December brought corrections only.",
                stacked=True, labels=False, legend=True, sort=("trd", "ASC"),
                color_map=[("trc", "Full load", BLUE), ("trc", "Incremental load", ORANGE)]),
            bar("region", "Energy by region (kWh)", [dim("rgd", "daily", "Region")],
                [num("rgv", "daily", "Energy (kWh)")], horizontal=True, sort=("rgv", "DESC"), palette=BLUE),
            bar("tariffk", "Energy by tariff (kWh)", [dim("tkd", "tariff", "Tariff")],
                [num("tkv", "tariff", "Energy (kWh)")], horizontal=True, sort=("tkv", "DESC"), palette=TEAL),
            bar("tariffc", "Estimated cost by tariff (illustrative)", [dim("tcd", "tariff", "Tariff")],
                [num("tcv", "tariff", "Estimated cost", gbp=True)], horizontal=True, sort=("tcv", "DESC"), palette=GOLD),
            bar("top10", "Top 10 customers by energy (kWh)", [dim("tpd", "customer", "Customer")],
                [num("tpv", "customer", "Energy (kWh)")], horizontal=True, sort=("tpv", "DESC"), limit=10, palette=NAVY),
            bar("property", "Average energy per customer by property type (kWh)",
                [dim("prd", "customer", "Property type")],
                [num("prv", "customer", "Energy (kWh)", agg="AVERAGE")], horizontal=True, sort=("prv", "DESC"),
                palette=PURPLE),
        ],
        "Layouts": layout([
            (2, [("t1", TB, 36)]),
            (4, [("k1", V, 9), ("k2", V, 9), ("k3", V, 9), ("k4", V, 9)]),
            (10, [("trend", V, 36)]),
            (9, [("region", V, 12), ("tariffk", V, 12), ("tariffc", V, 12)]),
            (11, [("top10", V, 18), ("property", V, 18)]),
        ]),
    }
    n = lambda f, c: num(f, "health", c)
    quality = {
        "SheetId": "quality", "Name": "Data quality and loads",
        "TextBoxes": [text_box("t2", "Data quality and load history",
                               "What each load changed. Totals and charts leave out the two rerun tests, "
                               "which stay visible in the table. New = new readings, Fixes = corrections.")],
        "Visuals": [
            kpi("q1", "Records read", n("q1v", "Read"), NAVY),
            kpi("q2", "Trusted readings", n("q2v", "Inserted"), BLUE),
            kpi("q3", "Records rejected", n("q3v", "Rejected"), RED),
            kpi("q4", "Duplicates removed", n("q4v", "Duplicates"), RED),
            kpi("q5", "Readings corrected", n("q5v", "Updated"), ORANGE),
            kpi("q6", "Tariff changes", n("q6v", "Tariff changes"), TEAL),
            bar("growth", "Trusted readings after each load", [dim("grd", "health", "Run")],
                [num("grv", "health", "Trusted readings", agg="MAX")],
                subtitle="The full load builds the base. Incremental loads add to it. Corrections change values, not the count.",
                colors=[dim("grc", "health", "Load type")], stacked=True, legend=True, horizontal=True, label_color="#FFFFFF", sort=("grd", "ASC"),
                color_map=[("grc", "Full load", BLUE), ("grc", "Incremental load", ORANGE)]),
            bar("changes", "What changed in each incremental load", [dim("chd", "health", "Run")],
                [n("ch1", "Inserted"), n("ch2", "Updated"), n("ch3", "Tariff changes"), n("ch4", "Rejected")],
                legend=True, horizontal=True, sort=("chd", "ASC")),
            bar("rate", "Reject rate per load (%)", [dim("rtd", "health", "Run")],
                [num("rtv", "health", "Reject rate %", decimals=2, suffix="%", agg="MAX")],
                subtitle="An email alert is sent above 10%.", horizontal=True, sort=("rtd", "ASC"), palette=RED),
            bar("reasons", "Why records were rejected", [dim("rsd", "health", "Load type")],
                [n("rs1", "Missing field"), n("rs2", "Impossible kWh"), n("rs3", "Unknown meter"), n("rs4", "Invalid date")],
                legend=True, sort=("rsd", "ASC")),
            {"TableVisual": {"VisualId": "runs", "Title": title("Load history (every run, including rerun tests)"),
                             "Subtitle": HIDE, "ChartConfiguration": {
                "FieldWells": {"TableAggregatedFieldWells": {
                    "GroupBy": [dim("rn0", "health", "Run")],
                    "Values": [n("rn1", "Read"), n("rn2", "Duplicates"), n("rn3", "Rejected"), n("rn4", "Inserted"),
                               n("rn5", "Updated"), n("rn6", "Tariff changes"),
                               num("rn7", "health", "Reject rate %", decimals=2, suffix="%", agg="MAX")]}},
                "SortConfiguration": {"RowSort": [{"FieldSort": {"FieldId": "rn0", "Direction": "ASC"}}]},
                "FieldOptions": {"SelectedFieldOptions":
                    [{"FieldId": "rn0", "Width": "370px"}] +
                    [{"FieldId": f"rn{i}", "Width": "168px", "CustomLabel": c} for i, c in enumerate(
                        ["Read", "Duplicates", "Rejected", "Inserted", "Updated", "Tariff changes", "Reject rate"], 1)]}}}},
        ],
        "Layouts": layout([
            (2, [("t2", TB, 36)]),
            (4, [(f"q{i}", V, 6) for i in range(1, 7)]),
            (11, [("growth", V, 18), ("changes", V, 18)]),
            (9, [("rate", V, 18), ("reasons", V, 18)]),
            (7, [("runs", V, 36)]),
        ]),
    }

    def only(fid, column, value, visuals):
        return {"FilterGroupId": fid, "Status": "ENABLED", "CrossDataset": "SINGLE_DATASET",
                "Filters": [{"CategoryFilter": {"FilterId": f"{fid}-f", "Column": col("health", column),
                    "Configuration": {"FilterListConfiguration": {"MatchOperator": "CONTAINS", "CategoryValues": [value]}}}}],
                "ScopeConfiguration": {"SelectedSheets": {"SheetVisualScopingConfigurations": [
                    {"SheetId": "quality", "Scope": "SELECTED_VISUALS", "VisualIds": visuals}]}}}

    return {
        "DataSetIdentifierDeclarations": [{"Identifier": k, "DataSetArn": a} for k, a in arns.items()],
        "CalculatedFields": [{"DataSetIdentifier": "daily", "Name": "Average daily kWh",
                              "Expression": "sum({Energy (kWh)}) / distinct_count({Date})"}],
        "Sheets": [business, quality],
        "FilterGroups": [
            only("no-reruns", "Rerun", "No", [f"q{i}" for i in range(1, 7)] + ["growth", "changes", "rate", "reasons"]),
            only("incremental-only", "Load type", "Incremental load", ["changes"]),
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--user", required=True, help="part of the QuickSight user name that will own the items")
    args = parser.parse_args()

    qs = boto3.client("quicksight")
    account = boto3.client("sts").get_caller_identity()["Account"]

    def pages(operation, key, **kw):
        for page in qs.get_paginator(operation).paginate(AwsAccountId=account, **kw):
            yield from page[key]

    users = [u["Arn"] for u in pages("list_users", "UserList", Namespace="default") if args.user in u["UserName"]]
    sources = [d["Arn"] for d in pages("list_data_sources", "DataSources") if d.get("Name") == SOURCE]
    if len(users) != 1 or len(sources) != 1:
        raise SystemExit(f"Need exactly 1 user and 1 data source, found {len(users)} and {len(sources)}")
    owner, source = users[0], sources[0]

    def permissions(actions):
        return [{"Principal": owner, "Actions": [f"quicksight:{a}" for a in actions]}]

    def exists(call, **kw):
        try:
            return call(AwsAccountId=account, **kw)
        except qs.exceptions.ResourceNotFoundException:
            return None

    # 1. Datasets, stored in SPICE
    arns = {}
    for key, (name, sql, columns) in DATASETS.items():
        ds_id = f"{PREFIX}-{name}"
        body = dict(
            AwsAccountId=account, DataSetId=ds_id, Name=ds_id, ImportMode="SPICE",
            PhysicalTableMap={"source": {"CustomSql": {
                "DataSourceArn": source, "Name": name, "SqlQuery": sql.strip(),
                "Columns": [{"Name": c, "Type": t} for c, _, t in columns]}}},
            LogicalTableMap={"final": {
                "Alias": name, "Source": {"PhysicalTableId": "source"},
                "DataTransforms": [{"RenameColumnOperation": {"ColumnName": c, "NewColumnName": f}}
                                   for c, f, _ in columns]}})
        if exists(qs.describe_data_set, DataSetId=ds_id):
            result = qs.update_data_set(**body)
        else:
            result = qs.create_data_set(**body, Tags=TAGS, Permissions=permissions([
                "DescribeDataSet", "DescribeDataSetPermissions", "PassDataSet", "DescribeIngestion", "ListIngestions",
                "UpdateDataSet", "DeleteDataSet", "CreateIngestion", "CancelIngestion", "UpdateDataSetPermissions"]))
        arns[key] = result["Arn"]
        ingestion = result.get("IngestionId")
        while ingestion:
            state = qs.describe_ingestion(AwsAccountId=account, DataSetId=ds_id, IngestionId=ingestion)["Ingestion"]
            if state["IngestionStatus"] in ("COMPLETED", "FAILED", "CANCELLED"):
                print(f"{ds_id}: {state['IngestionStatus']} rows={state.get('RowInfo', {}).get('RowsIngested')} "
                      f"{state.get('ErrorInfo', '')}")
                if state["IngestionStatus"] != "COMPLETED":
                    raise SystemExit(1)
                break
            time.sleep(3)

    # 2. Theme, then analysis (editable) and dashboard (published), from the same definition
    theme_id = f"{PREFIX}-theme"
    theme = dict(AwsAccountId=account, ThemeId=theme_id, Name=theme_id, BaseThemeId="CLASSIC", Configuration={
        "DataColorPalette": {"Colors": [BLUE, ORANGE, TEAL, RED, PURPLE, GOLD, NAVY, "#64748B"]},
        "UIColorPalette": {"PrimaryForeground": "#1E293B", "PrimaryBackground": "#FFFFFF",
                           "SecondaryForeground": "#1E293B", "SecondaryBackground": "#E8EFF9",
                           "Accent": BLUE, "AccentForeground": "#FFFFFF"},
        "Sheet": {"Tile": {"Border": {"Show": False}},
                  "TileLayout": {"Gutter": {"Show": True}, "Margin": {"Show": True}}}})
    if exists(qs.describe_theme, ThemeId=theme_id):
        theme_arn = qs.update_theme(**theme)["Arn"]
    else:
        theme_arn = qs.create_theme(**theme, Tags=TAGS, Permissions=permissions([
            "DescribeTheme", "DescribeThemeAlias", "ListThemeAliases", "ListThemeVersions", "DeleteTheme",
            "UpdateTheme", "CreateThemeAlias", "DeleteThemeAlias", "UpdateThemeAlias", "UpdateThemePermissions",
            "DescribeThemePermissions"]))["Arn"]
    while qs.describe_theme(AwsAccountId=account, ThemeId=theme_id)["Theme"]["Version"]["Status"].endswith("IN_PROGRESS"):
        time.sleep(2)

    definition = build_definition(arns)
    item = f"{PREFIX}-energy-dashboard"
    title_text = f"{PREFIX} Smart Meter Energy"

    def wait(call, key, **kw):
        while True:
            r = call(AwsAccountId=account, **kw)[key]
            r = r.get("Version", r) if key == "Dashboard" else r
            if not r["Status"].endswith("IN_PROGRESS"):
                print(f"{key}: {r['Status']} {r.get('Errors', '')}")
                if "FAILED" in r["Status"]:
                    raise SystemExit(1)
                return
            time.sleep(2)

    common = dict(AwsAccountId=account, Name=title_text, Definition=definition, ThemeArn=theme_arn)
    found = exists(qs.describe_analysis, AnalysisId=item)
    if found and found["Analysis"]["Status"] != "DELETED":
        qs.update_analysis(AnalysisId=item, **common)
    else:
        qs.create_analysis(AnalysisId=item, **common, Tags=TAGS, Permissions=permissions([
            "RestoreAnalysis", "UpdateAnalysisPermissions", "DeleteAnalysis", "DescribeAnalysisPermissions",
            "QueryAnalysis", "DescribeAnalysis", "UpdateAnalysis"]))
    wait(qs.describe_analysis, "Analysis", AnalysisId=item)

    if exists(qs.describe_dashboard, DashboardId=item):
        arn = qs.update_dashboard(DashboardId=item, **common)["VersionArn"]
        version = int(arn.rsplit("/", 1)[1])
        wait(qs.describe_dashboard, "Dashboard", DashboardId=item, VersionNumber=version)
        qs.update_dashboard_published_version(AwsAccountId=account, DashboardId=item, VersionNumber=version)
    else:
        qs.create_dashboard(DashboardId=item, **common, Tags=TAGS, Permissions=permissions([
            "DescribeDashboard", "ListDashboardVersions", "UpdateDashboardPermissions", "QueryDashboard",
            "UpdateDashboard", "DeleteDashboard", "DescribeDashboardPermissions", "UpdateDashboardPublishedVersion"]))
        wait(qs.describe_dashboard, "Dashboard", DashboardId=item)
    print(f"https://{qs.meta.region_name}.quicksight.aws.amazon.com/sn/dashboards/{item}")


if __name__ == "__main__":
    main()
