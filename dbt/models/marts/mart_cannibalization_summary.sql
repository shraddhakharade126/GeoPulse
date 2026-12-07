WITH all_day_visits AS (
    SELECT
        DEVICE_ID,
        STORE_ID,
        STORE_NAME
    FROM {{ ref('int_store_visitor_periods') }}
    WHERE TIME_PERIOD = 'ALL_DAY'
    GROUP BY DEVICE_ID, STORE_ID, STORE_NAME
),
store_totals AS (
    SELECT
        STORE_ID,
        STORE_NAME,
        COUNT(*) AS UNIQUE_VISITORS
    FROM (
        SELECT DEVICE_ID, STORE_ID, STORE_NAME
        FROM all_day_visits
        GROUP BY DEVICE_ID, STORE_ID, STORE_NAME
    )
    GROUP BY STORE_ID, STORE_NAME
),
pair_overlap AS (
    SELECT
        a.STORE_ID AS STORE_ID_A,
        a.STORE_NAME AS STORE_NAME_A,
        b.STORE_ID AS STORE_ID_B,
        b.STORE_NAME AS STORE_NAME_B,
        COUNT(*) AS OVERLAPPING_VISITORS
    FROM all_day_visits AS a
    INNER JOIN all_day_visits AS b
        ON a.DEVICE_ID = b.DEVICE_ID
        AND a.STORE_ID < b.STORE_ID
    GROUP BY a.STORE_ID, a.STORE_NAME, b.STORE_ID, b.STORE_NAME
),
store_pairs AS (
    SELECT
        store_a.STORE_ID AS STORE_ID_A,
        store_a.STORE_NAME AS STORE_NAME_A,
        store_b.STORE_ID AS STORE_ID_B,
        store_b.STORE_NAME AS STORE_NAME_B
    FROM {{ ref('stg_store_locations') }} AS store_a
    INNER JOIN {{ ref('stg_store_locations') }} AS store_b
        ON store_a.STORE_ID < store_b.STORE_ID
)
SELECT
    pairs.STORE_ID_A,
    pairs.STORE_NAME_A,
    pairs.STORE_ID_B,
    pairs.STORE_NAME_B,
    COALESCE(totals_a.UNIQUE_VISITORS, 0) AS UNIQUE_VISITORS_A,
    COALESCE(totals_b.UNIQUE_VISITORS, 0) AS UNIQUE_VISITORS_B,
    COALESCE(overlap.OVERLAPPING_VISITORS, 0) AS OVERLAPPING_VISITORS,
    TO_DATE('{{ var("analysis_start_date", "1900-01-01") }}')
        AS ANALYSIS_START_DATE,
    TO_DATE('{{ var("analysis_end_date", "2999-12-31") }}')
        AS ANALYSIS_END_DATE,
    100.0 * COALESCE(overlap.OVERLAPPING_VISITORS, 0)
        / NULLIF(COALESCE(totals_a.UNIQUE_VISITORS, 0), 0) AS OVERLAP_PERCENT_A,
    100.0 * COALESCE(overlap.OVERLAPPING_VISITORS, 0)
        / NULLIF(COALESCE(totals_b.UNIQUE_VISITORS, 0), 0) AS OVERLAP_PERCENT_B,
    1.0 * COALESCE(overlap.OVERLAPPING_VISITORS, 0)
        / NULLIF(
            COALESCE(totals_a.UNIQUE_VISITORS, 0)
                + COALESCE(totals_b.UNIQUE_VISITORS, 0)
                - COALESCE(overlap.OVERLAPPING_VISITORS, 0),
            0
        ) AS JACCARD_SIMILARITY
FROM store_pairs AS pairs
LEFT JOIN pair_overlap AS overlap
    ON pairs.STORE_ID_A = overlap.STORE_ID_A
    AND pairs.STORE_ID_B = overlap.STORE_ID_B
LEFT JOIN store_totals AS totals_a ON pairs.STORE_ID_A = totals_a.STORE_ID
LEFT JOIN store_totals AS totals_b ON pairs.STORE_ID_B = totals_b.STORE_ID
