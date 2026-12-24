INSERT INTO vehicles (plate_number, make, model, year, vehicle_type, capacity_kg, fuel_type, odometer_km, status) VALUES
('TR-1001','Volvo','FH16',2020,'Truck',18000,'Diesel',245000,'Available'),
('TR-1002','Mercedes','Actros',2019,'Truck',16000,'Diesel',310500,'On Trip'),
('VN-2001','Ford','Transit',2021,'Van',1200,'Diesel',98000,'Available'),
('VN-2002','Mercedes','Sprinter',2022,'Van',1500,'Diesel',54000,'Available'),
('PK-3001','Toyota','Hilux',2018,'Pickup',1000,'Petrol',176000,'Maintenance'),
('TR-1003','MAN','TGS',2016,'Truck',20000,'Diesel',420000,'Available');

INSERT INTO drivers (full_name, license_number, phone, hire_date, license_expiry, status) VALUES
('Ali Rezaei',       'LIC-1001','+98 912 111 1111','2018-03-01', date('now','+500 days'),'Active'),
('Sara Ahmadi',      'LIC-1002','+98 912 222 2222','2020-06-15', date('now','+20 days'), 'Active'),
('Reza Karimi',      'LIC-1003','+98 912 333 3333','2019-09-10', date('now','+700 days'),'Active'),
('Maryam Hosseini',  'LIC-1004','+98 912 444 4444','2021-01-20', date('now','+900 days'),'Active'),
('Hassan Mohammadi', 'LIC-1005','+98 912 555 5555','2015-05-05', date('now','+300 days'),'Inactive');

INSERT INTO routes (name, origin, destination, distance_km, est_hours) VALUES
('Tehran - Isfahan','Tehran','Isfahan',450,5.5),
('Tehran - Mashhad','Tehran','Mashhad',900,10.5),
('Tehran - Tabriz','Tehran','Tabriz',630,7.5),
('Isfahan - Shiraz','Isfahan','Shiraz',480,5.5),
('Tehran - Qom','Tehran','Qom',150,2);

INSERT INTO trips (vehicle_id, driver_id, route_id, start_time, end_time, status, load_kg, revenue, notes) VALUES
(1,1,1,'2025-01-10T06:00','2025-01-10T12:00','Completed',15000,1200,'Steel pipes'),
(2,3,2,'2025-01-12T05:00','2025-01-12T16:30','Completed',14000,2400,'Food supplies'),
(3,2,5,'2025-01-15T08:00','2025-01-15T10:30','Completed',900,250,'Electronics'),
(4,4,3,'2025-01-20T07:00','2025-01-20T15:00','Completed',1300,700,'Documents & parcels'),
(1,1,4,'2025-02-01T06:00','2025-02-01T12:00','Completed',16000,1100,'Construction material'),
(6,3,2,'2025-02-05T04:00','2025-02-05T15:00','Completed',18500,2700,'Cement'),
(2,1,3,'2025-02-10T07:00','2025-02-10T15:00','Completed',12000,1500,'Furniture'),
(3,4,1,'2025-02-14T08:00',NULL,'Cancelled',800,0,'Cancelled by customer'),
(2,3,1,'2025-03-01T06:00',NULL,'In Progress',15000,0,'Ongoing delivery'),
(4,2,5,'2025-03-05T09:00','2025-03-05T11:30','Planned',1000,300,'Scheduled delivery');

INSERT INTO fuel_expenses (vehicle_id, trip_id, fuel_date, liters, price_per_liter, odometer_km, station) VALUES
(1,1,'2025-01-10',160,0.85,244350,'Shell - Tehran'),
(1,5,'2025-02-01',170,0.87,244850,'Shell - Isfahan'),
(2,2,'2025-01-12',340,0.85,309000,'Total - Karaj'),
(2,7,'2025-02-10',240,0.88,310200,'Total - Qazvin'),
(3,3,'2025-01-15',16,0.86,97500,'City Station'),
(4,4,'2025-01-20',76,0.86,53500,'City Station'),
(6,6,'2025-02-05',360,0.88,419600,'Shell - Semnan'),
(5,NULL,'2025-01-25',45,1.10,175500,'City Station');