-- 1) All trips with full details
SELECT t.id, v.plate_number, d.full_name, r.name AS route, t.start_time, t.status
FROM trips t
JOIN vehicles v ON v.id = t.vehicle_id
JOIN drivers  d ON d.id = t.driver_id
JOIN routes   r ON r.id = t.route_id
ORDER BY t.start_time DESC;

-- 2) Total fuel cost per vehicle
SELECT v.plate_number, ROUND(SUM(f.liters * f.price_per_liter), 2) AS total_fuel_cost
FROM fuel_expenses f JOIN vehicles v ON v.id = f.vehicle_id
GROUP BY v.id ORDER BY total_fuel_cost DESC;

-- 3) Monthly fuel expenses
SELECT strftime('%Y-%m', fuel_date) AS month,
       ROUND(SUM(liters), 1) AS liters,
       ROUND(SUM(liters * price_per_liter), 2) AS cost
FROM fuel_expenses GROUP BY month ORDER BY month;

-- 4) Drivers whose license expires within 30 days
SELECT full_name, license_expiry FROM drivers
WHERE license_expiry <= date('now', '+30 days') ORDER BY license_expiry;

-- 5) Most profitable route
SELECT r.name, SUM(t.revenue) AS revenue
FROM trips t JOIN routes r ON r.id = t.route_id
WHERE t.status = 'Completed' GROUP BY r.id ORDER BY revenue DESC LIMIT 1;

-- 6) Vehicles never used in a trip
SELECT plate_number FROM vehicles
WHERE id NOT IN (SELECT vehicle_id FROM trips);

-- 7) Vehicle performance (view)
SELECT * FROM v_vehicle_summary ORDER BY profit DESC;

-- 8) Driver with most completed trips
SELECT full_name, trips FROM v_driver_summary ORDER BY trips DESC LIMIT 1;