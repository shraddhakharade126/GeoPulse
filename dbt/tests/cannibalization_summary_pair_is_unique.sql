SELECT
    STORE_ID_A,
    STORE_ID_B
FROM {{ ref('mart_cannibalization_summary') }}
GROUP BY STORE_ID_A, STORE_ID_B
HAVING COUNT(*) > 1
