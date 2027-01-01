-- Questions answered with plain SQL on data/dhaka_access.gpkg.
-- Run them with:  python src/run_queries.py

-- name: metro_by_thana
-- Which thanas have the most residents within a 15 minute walk (1,200 m) of the metro?
SELECT a.area, a.city,
       ROUND(SUM(h.people)) AS residents,
       ROUND(SUM(CASE WHEN w.walk_m <= 1200 THEN h.people ELSE 0 END)) AS within_walk,
       ROUND(100.0 * SUM(CASE WHEN w.walk_m <= 1200 THEN h.people ELSE 0 END) / SUM(h.people), 1) AS percent
FROM homes h
JOIN areas a USING (area_id)
JOIN walks w ON w.home_id = h.home_id AND w.service = 'Metro station'
GROUP BY a.area_id
HAVING within_walk > 0
ORDER BY within_walk DESC;

-- name: circle_mistakes
-- For each service, how many people does a 1,200 m circle count although their walk is longer?
SELECT w.service,
       ROUND(SUM(h.people)) AS miscounted_people,
       ROUND(SUM(h.people * w.walk_m) / SUM(h.people)) AS their_average_walk_m
FROM walks w JOIN homes h USING (home_id)
WHERE w.straight_m <= 1200 AND w.walk_m > 1200
GROUP BY w.service
ORDER BY miscounted_people DESC;

-- name: unmapped_thanas
-- Where is the map too thin to judge access? Counts of each service per 10,000 residents.
WITH counted AS (
  SELECT area_id, COUNT(*) AS places, SUM(service = 'Pharmacy') AS pharmacies
  FROM services WHERE service <> 'Metro station' GROUP BY area_id
)
SELECT a.area, ROUND(a.people) AS residents, COALESCE(c.places, 0) AS places, COALESCE(c.pharmacies, 0) AS pharmacies,
       ROUND(COALESCE(c.places, 0) / a.people * 10000, 2) AS per_10k,
       RANK() OVER (ORDER BY COALESCE(c.places, 0) / a.people) AS thinnest
FROM areas a LEFT JOIN counted c USING (area_id)
ORDER BY thinnest LIMIT 10;

-- name: services_near_a_station
-- What stands within about 500 m of Mirpur 10 station? The R-tree index finds the candidates quickly.
WITH station AS (
  SELECT r.minx AS x, r.miny AS y FROM services s JOIN rtree_services_geom r ON r.id = s.fid
  WHERE s.service = 'Metro station' AND s.name_en = 'Mirpur 10'
)
SELECT s.service, COUNT(*) AS places
FROM station, rtree_services_geom r JOIN services s ON s.fid = r.id
WHERE r.minx BETWEEN station.x - 500 AND station.x + 500
  AND r.miny BETWEEN station.y - 500 AND station.y + 500
  AND (r.minx - station.x) * (r.minx - station.x) + (r.miny - station.y) * (r.miny - station.y) <= 500 * 500
  AND s.service <> 'Metro station'
GROUP BY s.service ORDER BY places DESC;

-- name: street_types
-- What is the city's street network made of?
SELECT highway, COUNT(*) AS segments, ROUND(SUM(length) / 1000) AS km,
       ROUND(100.0 * SUM(length) / SUM(SUM(length)) OVER (), 1) AS percent
FROM streets WHERE area_id IS NOT NULL
GROUP BY highway ORDER BY km DESC LIMIT 8;
