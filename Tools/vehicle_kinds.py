# U53.7, U53.8: the City Sample cars' kinds (model, colour, share), shared by import_vehicles.py (in the editor) and
# park_cars.py (outside it). Turkey's cars are mostly white, then grey, silver and black; the taxis yellow.

# linear BaseColor (the pack's own grey is 0.2-0.3)
COLOURS = {"white": (.78, .78, .76), "silver": (.42, .43, .44), "grey": (.11, .11, .115), "black": (.012, .012, .013),
           "blue": (.02, .05, .17), "red": (.32, .02, .02), "beige": (.38, .31, .22), "taxi": (.75, .5, .0), "bus": (.7, .7, .68)}
SHARE = {"white": 42, "silver": 14, "grey": 16, "black": 14, "blue": 5, "red": 5, "beige": 4}
ACCENT = ("blue", "red", "beige")
# model: its share of the private cars (vehicle07 has no whole-car mesh)
CARS = {"02": 22, "03": 14, "05": 22, "06": 10, "12": 10, "13": 10}


def body(n):
    return "Van" if n in ("01", "09") else "Bus" if n == "10" else "Truck" if n == "04" else "Car"


def kinds(taxi, vans, bus):
    """(model, colour, weight): each private model in white, silver or grey, black and one accent colour"""
    out = []
    for i, (n, w) in enumerate(CARS.items()):
        cols = ("white", "silver" if i % 2 else "grey", "black", ACCENT[i % 3])
        tot = sum(SHARE[c] for c in cols)
        out += [(n, c, w * SHARE[c] / tot) for c in cols]
    out += [("03", "taxi", taxi), ("01", "white", vans * .65), ("09", "white", vans * .35), ("04", "white", vans * .25)]
    if bus:
        out.append(("10", "bus", bus))
    return out


TRAFFIC = kinds(taxi=22.0, vans=12.0, bus=4.0)  # Istanbul's streets: many taxis and vans (the private cars' shares add to 88)
PARKED = kinds(taxi=7.0, vans=12.0, bus=0.0)
