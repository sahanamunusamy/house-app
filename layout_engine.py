def overlap(a, b):
    return not (
        a["x"] + a["w"] <= b["x"] or
        b["x"] + b["w"] <= a["x"] or
        a["y"] + a["h"] <= b["y"] or
        b["y"] + b["h"] <= a["y"]
    )

def resolve_overlap(rooms):
    for _ in range(8):
        changed = False
        for i in range(len(rooms)):
            for j in range(i):
                if overlap(rooms[i], rooms[j]):
                    rooms[i]["x"] += 1
                    rooms[i]["y"] += 1
                    changed = True
        if not changed:
            break
    return rooms


def fit_within_plot(room, width, length, margin=1):
    room["w"] = max(4, min(room["w"], max(4, width - 2 * margin)))
    room["h"] = max(4, min(room["h"], max(4, length - 2 * margin)))
    if room.get("type") == "parking":
        # Parking can be placed outside the main house footprint.
        return room
    room["x"] = max(margin, min(room["x"], width - room["w"] - margin))
    room["y"] = max(margin, min(room["y"], length - room["h"] - margin))
    return room


def _clamp(value, low, high):
    return max(low, min(high, value))


def _resize_room(room, scale, min_w, min_h, max_w, max_h):
    room["w"] = _clamp(int(room["w"] * scale), min_w, max_w)
    room["h"] = _clamp(int(room["h"] * scale), min_h, max_h)
    return room


def _room(name, room_type, w, h):
    return {"name": name, "type": room_type, "x": 0, "y": 0, "w": int(w), "h": int(h)}


def _add_common_rooms(width, length, bedrooms, include_ground_rooms):
    rooms = [
        _room("Living", "living", max(10, int(width * 0.35)), max(8, int(length * 0.26))),
        _room("Bedroom 1", "bedroom", max(8, int(width * 0.30)), max(7, int(length * 0.24))),
    ]
    for i in range(2, bedrooms + 1):
        rooms.append(
            _room(f"Bedroom {i}", "bedroom", max(7, int(width * 0.26)), max(6, int(length * 0.20)))
        )

    rooms.append(_room("Bathroom", "bath", max(5, int(width * 0.13)), max(5, int(length * 0.12))))
    rooms.append(_room("WC", "wc", max(4, int(width * 0.10)), max(4, int(length * 0.10))))

    if include_ground_rooms:
        rooms.append(_room("Dining", "dining", max(7, int(width * 0.20)), max(6, int(length * 0.18))))
        rooms.append(_room("Kitchen", "kitchen", max(7, int(width * 0.20)), max(6, int(length * 0.17))))
        rooms.append(_room("Parking", "parking", max(8, int(width * 0.26)), max(6, int(length * 0.20))))

    return rooms


def _apply_fsi_scaling(rooms, width, length, target_floor_area):
    if target_floor_area is None:
        return rooms

    plot_area = width * length
    effective_target = _clamp(int(target_floor_area), int(plot_area * 0.35), int(plot_area * 0.92))
    current_area = sum(r["w"] * r["h"] for r in rooms)
    if current_area <= 0:
        return rooms

    area_scale = (effective_target / current_area) ** 0.5
    for room in rooms:
        _resize_room(
            room=room,
            scale=area_scale,
            min_w=4,
            min_h=4,
            max_w=max(6, width - 2),
            max_h=max(6, length - 2)
        )
    return rooms


def _place_non_vastu(rooms, width, length, margin):
    by_name = {r["name"]: r for r in rooms}
    living = by_name.get("Living")
    dining = by_name.get("Dining")
    kitchen = by_name.get("Kitchen")
    parking = by_name.get("Parking")

    if living:
        living["x"], living["y"] = margin, margin
    if dining and living:
        dining["x"], dining["y"] = living["x"] + living["w"] + margin, margin
    if kitchen and dining:
        kitchen["x"], kitchen["y"] = dining["x"], dining["y"] + dining["h"] + margin
    if parking:
        px = width + (2 * margin)
        py = max(margin, int(length * 0.55) - int(parking["h"] * 0.5))
        parking["x"], parking["y"] = px, py

    bedrooms = [r for r in rooms if r["type"] == "bedroom"]
    start_x = margin
    start_y = (living["y"] + living["h"] + margin) if living else margin
    col_width = max(7, int((width - 2 * margin) / 2))
    row_height = max(6, int((length - start_y - 2 * margin) / 2))
    for i, br in enumerate(bedrooms):
        br["w"] = min(br["w"], col_width - 1)
        br["h"] = min(br["h"], row_height - 1)
        br["x"] = start_x + (i % 2) * col_width
        br["y"] = start_y + (i // 2) * row_height

    bath = by_name.get("Bathroom")
    wc = by_name.get("WC")
    if bedrooms:
        last = bedrooms[-1]
        if bath:
            bath["x"] = last["x"] + max(1, int(last["w"] * 0.55))
            bath["y"] = last["y"]
        if wc:
            wc["x"] = last["x"] + max(1, int(last["w"] * 0.55))
            wc["y"] = last["y"] + max(1, int(last["h"] * 0.55))

    return rooms


def _place_vastu(rooms, width, length, margin):
    # Direction map: top is North (low y), right is East (high x).
    # Enforced placement zones:
    # - Kitchen: South-East
    # - Living: North or North-East
    # - Master bedroom: South-West
    # - Bath/WC: West/North-West (avoid North-East)
    by_name = {r["name"]: r for r in rooms}
    living = by_name.get("Living")
    dining = by_name.get("Dining")
    kitchen = by_name.get("Kitchen")
    parking = by_name.get("Parking")
    bedrooms = [r for r in rooms if r["type"] == "bedroom"]
    bath = by_name.get("Bathroom")
    wc = by_name.get("WC")

    if living:
        living["x"] = max(margin, int(width * 0.55) - int(living["w"] * 0.5))
        living["y"] = margin

    if kitchen:
        kitchen["x"] = width - kitchen["w"] - margin
        kitchen["y"] = length - kitchen["h"] - margin

    if dining and kitchen:
        dining["x"] = kitchen["x"] - dining["w"] - margin
        dining["y"] = max(margin, kitchen["y"] - int(dining["h"] * 0.25))

    if bedrooms:
        master = bedrooms[0]
        master["x"] = margin
        master["y"] = length - master["h"] - margin

        for i, br in enumerate(bedrooms[1:], start=1):
            if i % 2 == 1:
                br["x"] = margin
                br["y"] = max(margin, int(length * 0.42) - br["h"])
            else:
                br["x"] = max(margin, int(width * 0.34) - int(br["w"] * 0.5))
                br["y"] = margin

    if bath:
        bath["x"] = margin
        bath["y"] = max(margin, int(length * 0.18))
    if wc:
        wc["x"] = margin + (bath["w"] if bath else 5) + margin
        wc["y"] = max(margin, int(length * 0.18))

    if parking:
        parking["x"] = width + (2 * margin)
        parking["y"] = max(margin, int(length * 0.58) - int(parking["h"] * 0.5))

    return rooms


def _compute_house_bounds(rooms):
    house_rooms = [r for r in rooms if r.get("type") != "parking"]
    if not house_rooms:
        return {"x": 0, "y": 0, "w": 0, "h": 0}

    min_x = min(r["x"] for r in house_rooms)
    min_y = min(r["y"] for r in house_rooms)
    max_x = max(r["x"] + r["w"] for r in house_rooms)
    max_y = max(r["y"] + r["h"] for r in house_rooms)
    return {"x": min_x, "y": min_y, "w": max_x - min_x, "h": max_y - min_y}


def _build_doors(rooms, floor_no, plot_w, plot_h, house_bounds):
    doors = []
    for room in rooms:
        cx = room["x"] + room["w"] / 2
        if room["type"] == "parking":
            room["door"] = {
                "x1": room["x"] + room["w"] * 0.25,
                "y1": room["y"] + room["h"],
                "x2": room["x"] + room["w"] * 0.75,
                "y2": room["y"] + room["h"],
                "kind": "room"
            }
            continue

        room["door"] = {
            "x1": cx - 1.0,
            "y1": room["y"] + room["h"],
            "x2": cx + 1.0,
            "y2": room["y"] + room["h"],
            "kind": "room"
        }

    living = next((r for r in rooms if r["name"] == "Living"), None)
    parking = next((r for r in rooms if r["type"] == "parking"), None)

    if floor_no == 1 and living:
        mx = living["x"] + living["w"] / 2
        my = house_bounds["y"] + house_bounds["h"]
        doors.append({
            "name": "Main Door",
            "kind": "main",
            "x1": mx - 1.6,
            "y1": my,
            "x2": mx + 1.6,
            "y2": my
        })

    if floor_no == 1 and parking:
        gx = max(plot_w - 3, parking["x"] + parking["w"] / 2)
        gy = min(plot_h, max(1, parking["y"] + parking["h"] / 2))
        doors.append({
            "name": "Building Door",
            "kind": "building",
            "x1": gx,
            "y1": gy - 1.6,
            "x2": gx,
            "y2": gy + 1.6
        })

    return doors


def _overlap_any(room, others):
    for other in others:
        if room is other:
            continue
        if overlap(room, other):
            return True
    return False


def _compact_house_rooms(rooms, width, length, margin):
    # Densify only indoor spaces. Parking intentionally stays outside footprint.
    indoor = [r for r in rooms if r.get("type") != "parking"]
    indoor.sort(key=lambda r: (r["y"], r["x"]))

    for room in indoor:
        # Push left as much as possible.
        while room["x"] > margin:
            room["x"] -= 1
            if _overlap_any(room, indoor):
                room["x"] += 1
                break

        # Push up as much as possible.
        while room["y"] > margin:
            room["y"] -= 1
            if _overlap_any(room, indoor):
                room["y"] += 1
                break

        # Keep room inside plot after compaction.
        room["x"] = _clamp(room["x"], margin, width - room["w"] - margin)
        room["y"] = _clamp(room["y"], margin, length - room["h"] - margin)

    return rooms


def generate_plan(width, length, floors, bedrooms, vastu, fsi=None):
    plans = {}
    width = max(20, int(width))
    length = max(20, int(length))
    floors = max(1, int(floors))
    bedrooms = max(1, int(bedrooms))
    margin = 1
    target_floor_area = (width * length * float(fsi) / floors) if fsi is not None else None

    for floor in range(1, floors + 1):
        include_ground_rooms = floor == 1
        rooms = _add_common_rooms(
            width=width,
            length=length,
            bedrooms=bedrooms,
            include_ground_rooms=include_ground_rooms
        )
        rooms = _apply_fsi_scaling(
            rooms=rooms,
            width=width,
            length=length,
            target_floor_area=target_floor_area
        )
        rooms = _place_vastu(rooms, width, length, margin) if vastu else _place_non_vastu(rooms, width, length, margin)

        rooms = [fit_within_plot(room, width, length, margin=margin) for room in rooms]
        rooms = resolve_overlap(rooms)
        rooms = _compact_house_rooms(rooms, width, length, margin)
        rooms = [fit_within_plot(room, width, length, margin=margin) for room in rooms]

        used_area = sum(r["w"] * r["h"] for r in rooms)
        for room in rooms:
            room["area"] = room["w"] * room["h"]
        house_bounds = _compute_house_bounds(rooms)
        doors = _build_doors(
            rooms=rooms,
            floor_no=floor,
            plot_w=width,
            plot_h=length,
            house_bounds=house_bounds
        )

        plans[floor] = {
            "rooms": rooms,
            "used_area": used_area,
            "target_area": int(target_floor_area) if target_floor_area is not None else None,
            "house_bounds": house_bounds,
            "doors": doors
        }

    return plans