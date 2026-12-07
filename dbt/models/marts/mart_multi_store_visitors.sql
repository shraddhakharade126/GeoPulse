WITH analysis_window_visits AS (
    SELECT
        DEVICE_ID,
        STORE_ID,
        STORE_NAME
    FROM {{ ref('int_store_visitor_periods') }}
    WHERE TIME_PERIOD = 'ALL_DAY'
    GROUP BY DEVICE_ID, STORE_ID, STORE_NAME
)
SELECT
    DEVICE_ID,
    COUNT(*) AS STORES_VISITED,
    LISTAGG(STORE_ID, ',') WITHIN GROUP (ORDER BY STORE_ID) AS STORE_IDS,
    LISTAGG(STORE_NAME, ', ') WITHIN GROUP (ORDER BY STORE_ID) AS STORE_NAMES,
    TO_DATE('{{ var("analysis_start_date", "1900-01-01") }}') AS ANALYSIS_START_DATE,
    TO_DATE('{{ var("analysis_end_date", "2999-12-31") }}') AS ANALYSIS_END_DATE
FROM analysis_window_visits
GROUP BY DEVICE_ID
HAVING COUNT(*) > 1
