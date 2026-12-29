"""Fixed 1967 Monterrey reference, tropical signs, not IAU constellations."""

from datetime import date
from math import atan2, cos, degrees, radians, sin, tan

SIGNS = "Aries Tauro Géminis Cáncer Leo Virgo Libra Escorpio Sagitario Capricornio Acuario Piscis".split()
LAT = radians(25 + 40 / 60)
EAST = -(100 + 18 / 60)


def angles(day, hour):
    """Apparent solar longitude and eastern ecliptic crossing, degrees."""
    # America/Monterrey remained at UTC-6 throughout 1967. J2000 is noon UT.
    d = (day - date(2000, 1, 1)).days + (hour + 6 - 12) / 24
    anomaly = radians(357.529 + 0.98560028 * d)
    sun = 280.459 + 0.98564736 * d + 1.915 * sin(anomaly) + 0.020 * sin(2 * anomaly)
    theta = radians(15 * (18.697375 + 24.065709824279 * d) + EAST)
    eps = radians(23.439 - 0.00000036 * d)
    # Dot the ecliptic unit vector with the zenith; choose the rising root.
    asc = atan2(cos(theta), -sin(theta) * cos(eps) - tan(LAT) * sin(eps))
    return sun % 360, degrees(asc) % 360


def sky(day):
    samples = [angles(day, hour) for hour in (6, 12, 18)]
    return {
        "sun": SIGNS[int(samples[1][0] // 30)],
        "rising": [SIGNS[int(asc // 30)] for _, asc in samples],
    }
