from flask import Flask, jsonify, render_template, request
import math
from layout_engine import generate_plan

app = Flask(__name__)


def parse_plan_inputs(source):
    plot_w = int(source.get("plot_width", 40))
    plot_h = int(source.get("plot_height", 60))
    fsi = float(source.get("fsi", 1.5))
    floors = int(source.get("floors", 2))
    bedrooms = int(source.get("bedrooms", 2))
    vastu_raw = source.get("vastu", "")
    vastu = str(vastu_raw).lower() in ("1", "true", "on", "yes")
    return plot_w, plot_h, fsi, floors, bedrooms, vastu


def _center_of(room):
    return room["x"] + room["w"] / 2, room["y"] + room["h"] / 2


def _in_north(y, plot_h):
    return y <= plot_h / 3


def _in_west(x, plot_w):
    return x <= plot_w / 2


def _in_east(x, plot_w):
    return x >= plot_w / 2


def _in_south(y, plot_h):
    return y >= plot_h / 2


def _build_vastu_report(floor_data, plot_w, plot_h, vastu_enabled):
    report = []
    if not vastu_enabled or 1 not in floor_data:
        return report

    rooms = floor_data[1]["rooms"]
    by_type = {}
    for room in rooms:
        by_type.setdefault(room["type"], []).append(room)

    kitchen = by_type.get("kitchen", [None])[0]
    living = by_type.get("living", [None])[0]
    bedrooms = by_type.get("bedroom", [])
    bathroom = by_type.get("bath", [None])[0]
    wc = by_type.get("wc", [None])[0]

    if kitchen:
        x, y = _center_of(kitchen)
        ok = _in_south(y, plot_h) and _in_east(x, plot_w)
        report.append({
            "rule": "Kitchen in South-East zone",
            "status": "pass" if ok else "warn",
            "detail": f"Current center: ({int(x)}, {int(y)})"
        })

    if living:
        x, y = _center_of(living)
        ok = _in_north(y, plot_h)
        report.append({
            "rule": "Living room in North/North-East zone",
            "status": "pass" if ok else "warn",
            "detail": f"Current center: ({int(x)}, {int(y)})"
        })

    if bedrooms:
        master = bedrooms[0]
        x, y = _center_of(master)
        ok = _in_south(y, plot_h) and _in_west(x, plot_w)
        report.append({
            "rule": "Master bedroom in South-West zone",
            "status": "pass" if ok else "warn",
            "detail": f"Current center: ({int(x)}, {int(y)})"
        })

    wet_rooms = [r for r in (bathroom, wc) if r]
    if wet_rooms:
        checks = []
        for r in wet_rooms:
            x, y = _center_of(r)
            # West / North-West allowed, North-East avoided.
            checks.append(_in_west(x, plot_w) and not (_in_north(y, plot_h) and _in_east(x, plot_w)))
        ok = all(checks)
        report.append({
            "rule": "Bath/WC in West or North-West (avoid North-East)",
            "status": "pass" if ok else "warn",
            "detail": f"Checked rooms: {len(wet_rooms)}"
        })

    return report


def _compute_render_bounds(floor_data, plot_w, plot_h):
    min_x, min_y = 0, 0
    max_x, max_y = plot_w, plot_h
    for fdata in floor_data.values():
        for room in fdata.get("rooms", []):
            min_x = min(min_x, room["x"])
            min_y = min(min_y, room["y"])
            max_x = max(max_x, room["x"] + room["w"])
            max_y = max(max_y, room["y"] + room["h"])

    pad = 2
    min_x -= pad
    min_y -= pad
    max_x += pad
    max_y += pad
    return {
        "render_min_x": min_x,
        "render_min_y": min_y,
        "render_w": max_x - min_x,
        "render_h": max_y - min_y,
        "render_center_x": min_x + ((max_x - min_x) / 2),
        "render_center_y": min_y + ((max_y - min_y) / 2),
    }

@app.route("/", methods=["GET", "POST"])
def index():
    floors_data = {}
    info = {}
    vastu_report = []

    if request.method == "POST":
        plot_w, plot_h, fsi, floors, bedrooms, vastu = parse_plan_inputs(request.form)

        plot_area = plot_w * plot_h
        total_builtup = plot_area * fsi
        per_floor_area = total_builtup / floors

        floors_data = generate_plan(
            width=plot_w,
            length=plot_h,
            floors=floors,
            bedrooms=bedrooms,
            vastu=vastu,
            fsi=fsi
        )

        used_values = [fdata["used_area"] for fdata in floors_data.values()]
        target_values = [fdata["target_area"] for fdata in floors_data.values() if fdata["target_area"] is not None]
        avg_used = math.floor(sum(used_values) / len(used_values)) if used_values else 0
        avg_target = math.floor(sum(target_values) / len(target_values)) if target_values else 0
        utilization = round((avg_used / avg_target) * 100, 1) if avg_target else 0
        bounds = _compute_render_bounds(floors_data, plot_w, plot_h)

        info = {
            "plot_area": plot_area,
            "total_builtup": total_builtup,
            "per_floor": math.floor(per_floor_area),
            "plot_w": plot_w,
            "plot_h": plot_h,
            "floors": floors,
            "bedrooms": bedrooms,
            "vastu": vastu,
            "avg_used_area": avg_used,
            "avg_target_area": avg_target,
            "utilization_percent": utilization,
            **bounds
        }
        vastu_report = _build_vastu_report(
            floor_data=floors_data,
            plot_w=plot_w,
            plot_h=plot_h,
            vastu_enabled=vastu
        )

    return render_template(
        "index.html",
        floors=floors_data,
        info=info,
        real3d=False,
        query_string="",
        vastu_report=vastu_report
    )


@app.route("/view-3d")
def view_3d():
    return render_template(
        "index.html",
        floors={},
        info={},
        real3d=True,
        query_string=request.query_string.decode(),
        vastu_report=[]
    )


@app.route("/api/plan", methods=["GET"])
def api_plan():
    plot_w, plot_h, fsi, floors, bedrooms, vastu = parse_plan_inputs(request.args)
    plot_area = plot_w * plot_h
    total_builtup = plot_area * fsi
    per_floor_area = total_builtup / max(1, floors)

    floors_data = generate_plan(
        width=plot_w,
        length=plot_h,
        floors=floors,
        bedrooms=bedrooms,
        vastu=vastu,
        fsi=fsi
    )
    bounds = _compute_render_bounds(floors_data, plot_w, plot_h)

    return jsonify({
        "info": {
            "plot_w": plot_w,
            "plot_h": plot_h,
            "fsi": fsi,
            "floors": floors,
            "bedrooms": bedrooms,
            "vastu": vastu,
            "plot_area": plot_area,
            "total_builtup": total_builtup,
            "per_floor": math.floor(per_floor_area),
            **bounds
        },
        "floors": floors_data
    })


if __name__ == "__main__":
    app.run(debug=True)