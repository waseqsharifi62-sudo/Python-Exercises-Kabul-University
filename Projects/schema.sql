PRAGMA foreign_keys = ON;

DROP VIEW  IF EXISTS v_vehicle_summary;
DROP VIEW  IF EXISTS v_driver_summary;
DROP VIEW  IF EXISTS v_route_summary;
DROP TABLE IF EXISTS fuel_expenses;
DROP TABLE IF EXISTS trips;
DROP TABLE IF EXISTS routes;
DROP TABLE IF EXISTS drivers;
DROP TABLE IF EXISTS vehicles;

CREATE TABLE vehicles (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    plate_number  TEXT    NOT NULL UNIQUE,
    make          TEXT    NOT NULL,
    model         TEXT    NOT NULL,
    year          INTEGER NOT NULL CHECK (year BETWEEN 1980 AND 2100),
    vehicle_type  TEXT    NOT NULL DEFAULT 'Truck'
                  CHECK (vehicle_type IN ('Truck','Van','Bus','Pickup','Car')),
    capacity_kg   INTEGER NOT NULL CHECK (capacity_kg > 0),
    fuel_type     TEXT    NOT NULL CHECK (fuel_type IN ('Diesel','Petrol','CNG')),
    odometer_km   INTEGER NOT NULL DEFAULT 0 CHECK (odometer_km >= 0),
    status        TEXT    NOT NULL DEFAULT 'Available'
                  CHECK (status IN ('Available','On Trip','Maintenance','Retired'))
);

CREATE TABLE drivers (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name      TEXT NOT NULL,
    license_number TEXT NOT NULL UNIQUE,
    phone          TEXT NOT NULL,
    hire_date      TEXT NOT NULL,           -- YYYY-MM-DD
    license_expiry TEXT NOT NULL,           -- YYYY-MM-DD
    status         TEXT NOT NULL DEFAULT 'Active'
                   CHECK (status IN ('Active','Inactive')),
    CHECK (license_expiry > hire_date)
);

CREATE TABLE routes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    origin      TEXT NOT NULL,
    destination TEXT NOT NULL,
    distance_km REAL NOT NULL CHECK (distance_km > 0),
    est_hours   REAL NOT NULL CHECK (est_hours > 0),
    CHECK (origin <> destination)
);

CREATE TABLE trips (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE RESTRICT,
    driver_id  INTEGER NOT NULL REFERENCES drivers(id)  ON DELETE RESTRICT,
    route_id   INTEGER NOT NULL REFERENCES routes(id)   ON DELETE RESTRICT,
    start_time TEXT NOT NULL,               -- YYYY-MM-DDTHH:MM
    end_time   TEXT,
    status     TEXT NOT NULL DEFAULT 'Planned'
               CHECK (status IN ('Planned','In Progress','Completed','Cancelled')),
    load_kg    INTEGER NOT NULL DEFAULT 0 CHECK (load_kg >= 0),
    revenue    REAL    NOT NULL DEFAULT 0 CHECK (revenue >= 0),
    notes      TEXT,
    CHECK (end_time IS NULL OR end_time >= start_time)
);

CREATE TABLE fuel_expenses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    vehicle_id      INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE RESTRICT,
    trip_id         INTEGER REFERENCES trips(id) ON DELETE SET NULL,
    fuel_date       TEXT NOT NULL,          -- YYYY-MM-DD
    liters          REAL NOT NULL CHECK (liters > 0),
    price_per_liter REAL NOT NULL CHECK (price_per_liter > 0),
    odometer_km     INTEGER CHECK (odometer_km IS NULL OR odometer_km >= 0),
    station         TEXT
);

CREATE INDEX idx_trips_vehicle ON trips(vehicle_id);
CREATE INDEX idx_trips_driver  ON trips(driver_id);
CREATE INDEX idx_trips_route   ON trips(route_id);
CREATE INDEX idx_trips_start   ON trips(start_time);
CREATE INDEX idx_fuel_vehicle  ON fuel_expenses(vehicle_id);
CREATE INDEX idx_fuel_trip     ON fuel_expenses(trip_id);
CREATE INDEX idx_fuel_date     ON fuel_expenses(fuel_date);

-- ---------- Reporting views ----------
CREATE VIEW v_vehicle_summary AS
SELECT *,
       ROUND(revenue - fuel_cost, 2) AS profit,
       CASE WHEN distance_km > 0 THEN ROUND(liters * 100.0 / distance_km, 2) END AS l_per_100km
FROM (
    SELECT v.id, v.plate_number, v.make || ' ' || v.model AS vehicle,
      (SELECT COUNT(*) FROM trips t
        WHERE t.vehicle_id = v.id AND t.status = 'Completed')                    AS trips,
      (SELECT COALESCE(SUM(r.distance_km), 0) FROM trips t JOIN routes r ON r.id = t.route_id
        WHERE t.vehicle_id = v.id AND t.status = 'Completed')                    AS distance_km,
      (SELECT COALESCE(SUM(f.liters), 0) FROM fuel_expenses f
        WHERE f.vehicle_id = v.id)                                               AS liters,
      (SELECT COALESCE(SUM(f.liters * f.price_per_liter), 0) FROM fuel_expenses f
        WHERE f.vehicle_id = v.id)                                               AS fuel_cost,
      (SELECT COALESCE(SUM(t.revenue), 0) FROM trips t
        WHERE t.vehicle_id = v.id AND t.status = 'Completed')                    AS revenue
    FROM vehicles v
);

CREATE VIEW v_driver_summary AS
SELECT d.id, d.full_name, d.license_expiry, d.status,
       COUNT(t.id)                          AS trips,
       COALESCE(SUM(r.distance_km), 0)      AS distance_km,
       COALESCE(SUM(t.revenue), 0)          AS revenue
FROM drivers d
LEFT JOIN trips  t ON t.driver_id = d.id AND t.status = 'Completed'
LEFT JOIN routes r ON r.id = t.route_id
GROUP BY d.id;

CREATE VIEW v_route_summary AS
SELECT r.id, r.name, r.distance_km,
       COUNT(t.id)                                AS trips,
       COALESCE(SUM(t.revenue), 0)                AS revenue,
       COALESCE(ROUND(AVG(t.load_kg), 0), 0)      AS avg_load_kg
FROM routes r
LEFT JOIN trips t ON t.route_id = r.id AND t.status = 'Completed'
GROUP BY r.id;