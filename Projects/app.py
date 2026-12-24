"""
Transport Management System
Flask + SQLite  |  Vehicles, Drivers, Routes, Trips, Fuel Expenses
Run:  python app.py          (first run creates DB with sample data)
      python app.py --reset  (re-create DB)
"""
import csv
import io
import os
import re
import sqlite3
import sys
from datetime import date

from flask import (Flask, Response, abort, flash, g, redirect,
                   render_template, request, url_for)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "transport.db")

app = Flask(__name__)
app.secret_key = "change-this-secret-key"


# ----------------------------------------------------------------------------
# Database helpers
# ----------------------------------------------------------------------------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(seed=True):
    db = sqlite3.connect(DB_PATH)
    for filename in ["schema.sql"] + (["seed.sql"] if seed else []):
        with open(os.path.join(BASE_DIR, filename), encoding="utf-8") as f:
            db.executescript(f.read())
    db.commit()
    db.close()
    print("Database initialised:", DB_PATH)


def sync_vehicle_status(db, vehicle_id):
    """Vehicle becomes 'On Trip' if it has an In Progress trip, else 'Available'.
    Maintenance / Retired are never changed automatically."""
    busy = db.execute(
        "SELECT 1 FROM trips WHERE vehicle_id=? AND status='In Progress' LIMIT 1",
        (vehicle_id,)).fetchone()
    db.execute(
        "UPDATE vehicles SET status=? WHERE id=? AND status IN ('Available','On Trip')",
        ("On Trip" if busy else "Available", vehicle_id))


# ----------------------------------------------------------------------------
# Validators (business rules)  -> return list of error messages
# ----------------------------------------------------------------------------
def validate_vehicle(d, db, item_id):
    return []


def validate_driver(d, db, item_id):
    errs = []
    if d["license_expiry"] <= d["hire_date"]:
        errs.append("License expiry must be after the hire date.")
    if not re.fullmatch(r"[+\d][\d\s\-]{6,19}", d["phone"]):
        errs.append("Phone number is not valid.")
    return errs


def validate_route(d, db, item_id):
    if d["origin"].strip().lower() == d["destination"].strip().lower():
        return ["Origin and destination must be different."]
    return []


def validate_trip(d, db, item_id):
    errs = []
    v = db.execute("SELECT * FROM vehicles WHERE id=?", (d["vehicle_id"],)).fetchone()
    dr = db.execute("SELECT * FROM drivers WHERE id=?", (d["driver_id"],)).fetchone()

    if d["end_time"] and d["end_time"] < d["start_time"]:
        errs.append("End time cannot be before start time.")
    if d["status"] == "Completed" and not d["end_time"]:
        errs.append("A completed trip must have an end time.")
    if d["status"] in ("Planned", "In Progress"):
        if v and v["status"] in ("Maintenance", "Retired"):
            errs.append(f"Vehicle {v['plate_number']} is {v['status']} and cannot be assigned.")
        if dr and dr["status"] != "Active":
            errs.append(f"Driver {dr['full_name']} is not active.")
    if v and d["load_kg"] > v["capacity_kg"]:
        errs.append(f"Load ({d['load_kg']} kg) exceeds vehicle capacity ({v['capacity_kg']} kg).")
    if dr and dr["license_expiry"] < d["start_time"][:10]:
        errs.append(f"Driver's license expires on {dr['license_expiry']} (before the trip).")

    if d["status"] != "Cancelled":
        new_end = d["end_time"] or "9999-12-31T23:59"
        for col, label in (("vehicle_id", "vehicle"), ("driver_id", "driver")):
            clash = db.execute(
                f"""SELECT id FROM trips
                    WHERE {col}=? AND status!='Cancelled' AND id!=?
                      AND start_time < ?
                      AND COALESCE(end_time,'9999-12-31T23:59') > ?""",
                (d[col], item_id or 0, new_end, d["start_time"])).fetchone()
            if clash:
                errs.append(f"The selected {label} is already assigned to trip #{clash['id']} "
                            f"in this time range.")
    return errs


def validate_fuel(d, db, item_id):
    errs = []
    if d["fuel_date"] > date.today().isoformat():
        errs.append("Fuel date cannot be in the future.")
    if d["trip_id"]:
        t = db.execute("SELECT vehicle_id FROM trips WHERE id=?", (d["trip_id"],)).fetchone()
        if t and t["vehicle_id"] != d["vehicle_id"]:
            errs.append("The selected trip belongs to a different vehicle.")
    return errs


# ----------------------------------------------------------------------------
# Entity configuration (drives the generic list / form / CRUD views)
# ----------------------------------------------------------------------------
def F(name, label, type="text", required=True, **kw):
    return {"name": name, "label": label, "type": type, "required": required, **kw}


ENTITIES = {
    "vehicles": {
        "title": "Vehicles", "singular": "Vehicle", "table": "vehicles",
        "validator": validate_vehicle,
        "list_sql": "SELECT * FROM vehicles ORDER BY id",
        "columns": [("id", "ID"), ("plate_number", "Plate"), ("make", "Make"),
                    ("model", "Model"), ("year", "Year"), ("vehicle_type", "Type"),
                    ("capacity_kg", "Capacity (kg)"), ("fuel_type", "Fuel"),
                    ("odometer_km", "Odometer (km)"), ("status", "Status")],
        "fields": [
            F("plate_number", "Plate Number"),
            F("make", "Make"),
            F("model", "Model"),
            F("year", "Year", "int", min=1980, max=2100, default=date.today().year),
            F("vehicle_type", "Vehicle Type", "select",
              choices=["Truck", "Van", "Bus", "Pickup", "Car"], default="Truck"),
            F("capacity_kg", "Capacity (kg)", "int", min=1),
            F("fuel_type", "Fuel Type", "select", choices=["Diesel", "Petrol", "CNG"],
              default="Diesel"),
            F("odometer_km", "Odometer (km)", "int", min=0, default=0),
            F("status", "Status", "select",
              choices=["Available", "On Trip", "Maintenance", "Retired"], default="Available"),
        ],
    },
    "drivers": {
        "title": "Drivers", "singular": "Driver", "table": "drivers",
        "validator": validate_driver,
        "list_sql": "SELECT * FROM drivers ORDER BY id",
        "columns": [("id", "ID"), ("full_name", "Name"), ("license_number", "License No."),
                    ("phone", "Phone"), ("hire_date", "Hire Date"),
                    ("license_expiry", "License Expiry"), ("status", "Status")],
        "fields": [
            F("full_name", "Full Name"),
            F("license_number", "License Number"),
            F("phone", "Phone"),
            F("hire_date", "Hire Date", "date", default=date.today().isoformat()),
            F("license_expiry", "License Expiry", "date"),
            F("status", "Status", "select", choices=["Active", "Inactive"], default="Active"),
        ],
    },
    "routes": {
        "title": "Routes", "singular": "Route", "table": "routes",
        "validator": validate_route,
        "list_sql": "SELECT * FROM routes ORDER BY id",
        "columns": [("id", "ID"), ("name", "Name"), ("origin", "Origin"),
                    ("destination", "Destination"), ("distance_km", "Distance (km)"),
                    ("est_hours", "Est. Hours")],
        "fields": [
            F("name", "Route Name"),
            F("origin", "Origin"),
            F("destination", "Destination"),
            F("distance_km", "Distance (km)", "float", min=0.1),
            F("est_hours", "Estimated Hours", "float", min=0.1),
        ],
    },
    "trips": {
        "title": "Trips", "singular": "Trip", "table": "trips",
        "validator": validate_trip,
        "list_sql": """
            SELECT t.id, v.plate_number AS vehicle, d.full_name AS driver, r.name AS route,
                   t.start_time, t.end_time, t.load_kg, t.revenue, t.status
            FROM trips t
            JOIN vehicles v ON v.id = t.vehicle_id
            JOIN drivers  d ON d.id = t.driver_id
            JOIN routes   r ON r.id = t.route_id
            ORDER BY t.start_time DESC""",
        "columns": [("id", "ID"), ("vehicle", "Vehicle"), ("driver", "Driver"),
                    ("route", "Route"), ("start_time", "Start"), ("end_time", "End"),
                    ("load_kg", "Load (kg)"), ("revenue", "Revenue"), ("status", "Status")],
        "fields": [
            F("vehicle_id", "Vehicle", "select", fk=True,
              options_sql="SELECT id, plate_number || ' - ' || make || ' ' || model AS label "
                          "FROM vehicles ORDER BY plate_number"),
            F("driver_id", "Driver", "select", fk=True,
              options_sql="SELECT id, full_name AS label FROM drivers ORDER BY full_name"),
            F("route_id", "Route", "select", fk=True,
              options_sql="SELECT id, name AS label FROM routes ORDER BY name"),
            F("start_time", "Start Time", "datetime"),
            F("end_time", "End Time", "datetime", required=False),
            F("status", "Status", "select",
              choices=["Planned", "In Progress", "Completed", "Cancelled"], default="Planned"),
            F("load_kg", "Load (kg)", "int", min=0, default=0),
            F("revenue", "Revenue", "float", min=0, default=0),
            F("notes", "Notes", "textarea", required=False),
        ],
    },
    "fuel": {
        "title": "Fuel Expenses", "singular": "Fuel Expense", "table": "fuel_expenses",
        "validator": validate_fuel,
        "list_sql": """
            SELECT f.id, f.fuel_date, v.plate_number AS vehicle,
                   CASE WHEN f.trip_id IS NULL THEN NULL ELSE '#' || f.trip_id END AS trip,
                   f.liters, f.price_per_liter, f.liters * f.price_per_liter AS total_cost,
                   f.odometer_km, f.station
            FROM fuel_expenses f JOIN vehicles v ON v.id = f.vehicle_id
            ORDER BY f.fuel_date DESC, f.id DESC""",
        "columns": [("id", "ID"), ("fuel_date", "Date"), ("vehicle", "Vehicle"),
                    ("trip", "Trip"), ("liters", "Liters"), ("price_per_liter", "Price/L"),
                    ("total_cost", "Total Cost"), ("odometer_km", "Odometer"),
                    ("station", "Station")],
        "fields": [
            F("vehicle_id", "Vehicle", "select", fk=True,
              options_sql="SELECT id, plate_number || ' - ' || make || ' ' || model AS label "
                          "FROM vehicles ORDER BY plate_number"),
            F("trip_id", "Trip (optional)", "select", fk=True, required=False,
              options_sql="SELECT t.id, '#' || t.id || ' ' || r.name || ' (' || v.plate_number || ')' "
                          "AS label FROM trips t JOIN routes r ON r.id=t.route_id "
                          "JOIN vehicles v ON v.id=t.vehicle_id ORDER BY t.id DESC"),
            F("fuel_date", "Date", "date", default=date.today().isoformat()),
            F("liters", "Liters", "float", min=0.1),
            F("price_per_liter", "Price per Liter", "float", min=0.01),
            F("odometer_km", "Odometer (km)", "int", required=False, min=0),
            F("station", "Station", required=False),
        ],
    },
}

CASTS = {"int": int, "float": float}
HTML_TYPES = {"text": "text", "int": "number", "float": "number",
              "date": "date", "datetime": "datetime-local"}


def get_cfg(entity):
    cfg = ENTITIES.get(entity)
    if cfg is None:
        abort(404)
    return cfg


def build_fields(cfg, db):
    """Copy field definitions and attach select options / html input type."""
    out = []
    for f in cfg["fields"]:
        f = dict(f)
        f["html_type"] = HTML_TYPES.get(f["type"], "text")
        if "options_sql" in f:
            f["options"] = [(r["id"], r["label"]) for r in db.execute(f["options_sql"])]
        elif "choices" in f:
            f["options"] = [(c, c) for c in f["choices"]]
        out.append(f)
    return out


def parse_form(cfg):
    data, errs = {}, []
    for f in cfg["fields"]:
        raw = request.form.get(f["name"], "").strip()
        if raw == "":
            data[f["name"]] = None
            if f["required"]:
                errs.append(f"{f['label']} is required.")
            continue
        cast = int if f.get("fk") else CASTS.get(f["type"], str)
        try:
            data[f["name"]] = cast(raw)
        except ValueError:
            data[f["name"]] = None
            errs.append(f"{f['label']} has an invalid value.")
    return data, errs


def check_ranges(cfg, data):
    errs = []
    for f in cfg["fields"]:
        v = data[f["name"]]
        if v is None or f["type"] not in ("int", "float"):
            continue
        if "min" in f and v < f["min"]:
            errs.append(f"{f['label']} must be at least {f['min']}.")
        if "max" in f and v > f["max"]:
            errs.append(f"{f['label']} must be at most {f['max']}.")
    return errs


# ----------------------------------------------------------------------------
# Template helpers
# ----------------------------------------------------------------------------
DT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
BADGES = {"Available": "success", "Active": "success", "Completed": "success",
          "On Trip": "primary", "In Progress": "primary",
          "Maintenance": "warning", "Planned": "warning",
          "Retired": "secondary", "Inactive": "secondary", "Cancelled": "danger"}


@app.template_filter("show")
def show(v):
    if v is None or v == "":
        return "—"
    if isinstance(v, float):
        return f"{v:,.2f}"
    if isinstance(v, str) and DT_RE.match(v):
        return v.replace("T", " ")
    return v


@app.context_processor
def inject_globals():
    return {"nav_items": [(k, c["title"]) for k, c in ENTITIES.items()],
            "badge": lambda s: BADGES.get(s, "secondary"),
            "today": date.today().isoformat()}


# ----------------------------------------------------------------------------
# Dashboard & reports
# ----------------------------------------------------------------------------
@app.route("/")
def dashboard():
    db = get_db()

    def one(sql):
        return db.execute(sql).fetchone()[0]

    stats = {
        "vehicles": one("SELECT COUNT(*) FROM vehicles"),
        "available": one("SELECT COUNT(*) FROM vehicles WHERE status='Available'"),
        "drivers": one("SELECT COUNT(*) FROM drivers WHERE status='Active'"),
        "routes": one("SELECT COUNT(*) FROM routes"),
        "trips": one("SELECT COUNT(*) FROM trips"),
        "active_trips": one("SELECT COUNT(*) FROM trips WHERE status='In Progress'"),
        "revenue": one("SELECT COALESCE(SUM(revenue),0) FROM trips WHERE status='Completed'"),
        "fuel_cost": one("SELECT COALESCE(SUM(liters*price_per_liter),0) FROM fuel_expenses"),
    }
    stats["net"] = stats["revenue"] - stats["fuel_cost"]
    recent = db.execute(
        """SELECT t.id, v.plate_number AS vehicle, d.full_name AS driver, r.name AS route,
                  t.start_time, t.status
           FROM trips t JOIN vehicles v ON v.id=t.vehicle_id
           JOIN drivers d ON d.id=t.driver_id JOIN routes r ON r.id=t.route_id
           ORDER BY t.start_time DESC LIMIT 6""").fetchall()
    expiring = db.execute(
        """SELECT full_name, license_expiry FROM drivers
           WHERE license_expiry <= date('now','+30 days') ORDER BY license_expiry""").fetchall()
    status_counts = db.execute(
        "SELECT status, COUNT(*) AS n FROM trips GROUP BY status").fetchall()
    return render_template("index.html", stats=stats, recent=recent,
                           expiring=expiring, status_counts=status_counts)


@app.route("/reports")
def reports():
    db = get_db()
    return render_template(
        "reports.html",
        vehicles=db.execute("SELECT * FROM v_vehicle_summary ORDER BY profit DESC").fetchall(),
        drivers=db.execute("SELECT * FROM v_driver_summary ORDER BY trips DESC").fetchall(),
        routes=db.execute("SELECT * FROM v_route_summary ORDER BY revenue DESC").fetchall(),
        monthly=db.execute(
            """SELECT strftime('%Y-%m', fuel_date) AS month, ROUND(SUM(liters),1) AS liters,
                      SUM(liters*price_per_liter) AS cost
               FROM fuel_expenses GROUP BY month ORDER BY month DESC""").fetchall())


# ----------------------------------------------------------------------------
# Generic CRUD
# ----------------------------------------------------------------------------
@app.route("/<entity>/")
def list_items(entity):
    cfg = get_cfg(entity)
    rows = [dict(r) for r in get_db().execute(cfg["list_sql"]).fetchall()]
    q = request.args.get("q", "").strip().lower()
    if q:
        rows = [r for r in rows
                if any(q in str(v).lower() for v in r.values() if v is not None)]
    return render_template("list.html", entity=entity, cfg=cfg, rows=rows, q=q)


@app.route("/<entity>/export.csv")
def export_csv(entity):
    cfg = get_cfg(entity)
    rows = get_db().execute(cfg["list_sql"]).fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([label for _, label in cfg["columns"]])
    for r in rows:
        writer.writerow([r[key] for key, _ in cfg["columns"]])
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={entity}.csv"})


@app.route("/<entity>/new", methods=["GET", "POST"])
@app.route("/<entity>/<int:item_id>/edit", methods=["GET", "POST"])
def form_view(entity, item_id=None):
    cfg = get_cfg(entity)
    db = get_db()
    fields = build_fields(cfg, db)

    item = None
    if item_id is not None:
        item = db.execute(f"SELECT * FROM {cfg['table']} WHERE id=?", (item_id,)).fetchone()
        if item is None:
            abort(404)
        values = dict(item)
    else:
        values = {f["name"]: f.get("default", "") for f in fields}

    if request.method == "POST":
        values = {f["name"]: request.form.get(f["name"], "") for f in fields}
        data, errs = parse_form(cfg)
        if not errs:
            errs = check_ranges(cfg, data)
        if not errs:
            errs = cfg["validator"](data, db, item_id)
        if not errs:
            names = [f["name"] for f in cfg["fields"]]
            params = [data[n] for n in names]
            try:
                if item_id is not None:
                    sets = ", ".join(f"{n}=?" for n in names)
                    db.execute(f"UPDATE {cfg['table']} SET {sets} WHERE id=?", params + [item_id])
                else:
                    db.execute(
                        f"INSERT INTO {cfg['table']} ({', '.join(names)}) "
                        f"VALUES ({', '.join('?' * len(names))})", params)
                if entity == "trips":
                    sync_vehicle_status(db, data["vehicle_id"])
                    if item and item["vehicle_id"] != data["vehicle_id"]:
                        sync_vehicle_status(db, item["vehicle_id"])
                db.commit()
                flash(f"{cfg['singular']} saved successfully.", "success")
                return redirect(url_for("list_items", entity=entity))
            except sqlite3.IntegrityError as e:
                db.rollback()
                errs = [f"Could not save: duplicate or invalid data ({e})."]
        for e in errs:
            flash(e, "danger")

    return render_template("form.html", entity=entity, cfg=cfg, fields=fields,
                           values=values, editing=item_id is not None)


@app.post("/<entity>/<int:item_id>/delete")
def delete_item(entity, item_id):
    cfg = get_cfg(entity)
    db = get_db()
    vehicle_id = None
    if entity == "trips":
        row = db.execute("SELECT vehicle_id FROM trips WHERE id=?", (item_id,)).fetchone()
        vehicle_id = row["vehicle_id"] if row else None
    try:
        db.execute(f"DELETE FROM {cfg['table']} WHERE id=?", (item_id,))
        if vehicle_id:
            sync_vehicle_status(db, vehicle_id)
        db.commit()
        flash(f"{cfg['singular']} deleted.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash(f"Cannot delete this {cfg['singular'].lower()}: it is referenced by other records.",
              "danger")
    return redirect(url_for("list_items", entity=entity))


if __name__ == "__main__":
    if "--reset" in sys.argv or not os.path.exists(DB_PATH):
        init_db()
    app.run(debug=True)