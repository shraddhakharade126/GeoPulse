SELECT
    gps.DEVICE_ID,
    gps.EVENT_TIMESTAMP,
    store.STORE_ID,
    store.STORE_NAME
FROM {{ ref('stg_gps_pings') }} AS gps
INNER JOIN {{ ref('stg_store_locations') }} AS store
    ON ST_DWITHIN(gps.GEO_LOCATION, store.GEO_LOCATION, 500)
