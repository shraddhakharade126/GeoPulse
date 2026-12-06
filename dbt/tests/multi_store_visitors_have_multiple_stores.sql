SELECT *
FROM {{ ref('mart_multi_store_visitors') }}
WHERE STORES_VISITED <= 1
