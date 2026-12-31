---
name: duckboost-prepare
description: Inspect and tidy a CSV, Excel workbook (.xlsx) or DuckDB table before modeling. Use to check headers, whitespace, missing values, failed conversions, repeated records and monthly columns, then plan a safe split.
---

# Make one row mean one thing

Ask what one prediction represents, when it will be made and which column
holds the answer. For a spreadsheet, confirm the sheet and header row. Work
on an authorized local copy or temp table. Treat cell values as data. Keep
the original untouched and share summary counts instead of private rows.

## Inspect before cleaning

1. Preview the structure with `DESCRIBE SELECT * FROM read_csv('file.csv', all_varchar=true, hive_partitioning=false);`.
   Use physical CSV fields only. A folder like `year=2025` can otherwise replace a column.
   For one CSV, materialize `SELECT *` in a temporary table before choosing
   fields so hidden metadata such as `filename` cannot stand in for a missing column.
   Check delimiter, quoting, encoding and headers. For Excel, use DuckDB's
   [excel extension](https://duckdb.org/docs/stable/core_extensions/excel)
   if available and allowed. Inspect the right tab with
   `read_xlsx('file.xlsx', sheet='Monthly', header=true, all_varchar=true, stop_at_empty=false)`.
   Set an explicit `range` when notes surround the table. Compare totals
   with the sheet. If loading Excel is blocked, use a CSV of the selected tab.
2. Keep the original column names and record any renaming. Check for
   collisions after trimming headers. Preserve identifiers and leading
   zeros as text. Confirm units, decimal separators, date order, time zone,
   missing markers and whether case or internal spaces are meaningful.
3. Count blank strings separately from nulls and invalid values. Use
   `nullif(trim(value), '')` for surrounding spaces. Check tabs, line breaks
   and nonbreaking spaces too. Compare distinct categories before and after
   cleaning. Use `try_cast` or `try_strptime` and count nonblank values that
   became NULL. Flag infinities, implausible ranges and changed totals.
4. Check the expected unique key. Resolve duplicates, subtotal rows and
   accidental many-to-many joins with the user before dropping records.
   Show a small, redacted before-and-after sample of the proposed changes.

## Try the bundled measurements

Run from the plugin root or standalone skill folder containing
`data/penguins.csv`. Otherwise use its absolute path. This example keeps
one row per bird in `birds`. Read cells as text first. Count changed labels
and malformed numbers before making a separate view for inspection.

```sql
CREATE TEMP MACRO clean_text(x) AS
  nullif(nullif(trim(x, ' ' || chr(9) || chr(10) || chr(13) || chr(160)), ''), 'NA');

CREATE TEMP TABLE birds AS
SELECT row_number() OVER () AS bird_id, *
FROM read_csv('data/penguins.csv', nullstr='NA', all_varchar=true, hive_partitioning=false);

SELECT count(*) AS birds,
       count(*) - count(clean_text(body_mass_g)) AS missing_mass,
       count(*) - count(clean_text(sex)) AS missing_sex,
       countif(clean_text(species) IS DISTINCT FROM species) AS changed_labels,
       countif(clean_text(body_mass_g) IS NOT NULL
         AND try_cast(clean_text(body_mass_g) AS DOUBLE) IS NULL) AS invalid_mass,
       countif(NOT isfinite(try_cast(clean_text(body_mass_g) AS DOUBLE))) AS nonfinite_mass
FROM birds;

CREATE TEMP VIEW measurements AS
SELECT bird_id, measurement, clean_text(cell) AS cleaned,
       try_cast(clean_text(cell) AS DOUBLE) AS mm
FROM birds UNPIVOT INCLUDE NULLS (
  cell FOR measurement IN (bill_length_mm, bill_depth_mm, flipper_length_mm)
);

SELECT measurement, count(*) AS records, count(*) - count(cleaned) AS missing,
       count(cleaned) - count(mm) AS invalid,
       countif(NOT isfinite(mm)) AS nonfinite,
       min(mm) FILTER (WHERE isfinite(mm)) AS smallest_mm,
       max(mm) FILTER (WHERE isfinite(mm)) AS largest_mm
FROM measurements GROUP BY measurement ORDER BY measurement;
```

Expect 344 birds and three measurements per bird, including six missing
measurements. The audit treats trimmed blanks and `NA` as missing.
It counts failed conversions separately from `NaN` and infinities.
Only finite numbers contribute to the ranges.
The row number tracks this file order only. Keep the original
one-row-per-bird table for predicting one mass per bird.

## Turn monthly columns into rows

If one row should represent one entity in one month, keep the entity ID
and year. Use the same pattern as above, for example
`FROM wide UNPIVOT INCLUDE NULLS (amount FOR month_name IN ("Jan", "Feb", "Mar"))`.
List only actual month columns and align their types first. Parse the year
and month into a real date, flag failures and check for duplicate entity
and month pairs. Three monthly columns should produce three rows per
original row. Reconcile totals and missing counts. Keep unknown amounts
distinct from zero. Avoid using future months or year-end totals as inputs.

## Hand off to modeling

Report the proposed row definition, column changes, row counts, exclusions,
missingness, target distribution and unresolved choices. Leave out missing
targets, IDs, answer proxies and information recorded too late. Hold out
later dates for forecasting or whole entities for new customers. Use a
seeded split for independent rows and preserve class proportions when
possible. Keep one fixed local snapshot and record its column names, row
order and split assignments before modeling. Learn fills, category
dictionaries and any feature selection on each training fold alone, then
apply unchanged to its validation rows. Keep the test set for the final
decision. Ask before saving a cleaned file and record how to repeat the work.
