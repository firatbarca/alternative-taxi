"""Global constants and strict enumerations shared across backend and clients."""

from decimal import Decimal
from enum import StrEnum

APP_NAME = "AlternativeTaxiGlobal"
APP_VERSION = "0.2.0"

MAX_ADDRESS_LENGTH = 500
MIN_ADDRESS_LENGTH = 2
MAX_URL_LENGTH = 2048
MAX_DISTANCE_KM = 5000.0
MAX_DURATION_MIN = 2880.0
# Accommodates high-denomination currencies (JPY, IDR, VND)
MAX_PRICE_AMOUNT = Decimal("10000000.00")


class SortBy(StrEnum):
    price = "price"
    eta = "eta"
    preference = "preference"
    value = "value"


class DistanceUnit(StrEnum):
    km = "km"
    mi = "mi"


class VehicleCategory(StrEnum):
    economy = "economy"
    comfort = "comfort"
    estate_kombi = "estate_kombi"
    xl_van = "xl_van"
    eco_ev = "eco_ev"
    luxury = "luxury"
    metered_taxi = "metered_taxi"
    moto = "moto"
    auto_rickshaw = "auto_rickshaw"
    wheelchair = "wheelchair"
    pet_friendly = "pet_friendly"
    women_only = "women_only"
    autonomous = "autonomous"


class OfferFeature(StrEnum):
    eco = "eco"
    female_driver = "female_driver"
    pet_friendly = "pet_friendly"
    wheelchair = "wheelchair"
    advance_booking = "advance_booking"
    fixed_price = "fixed_price"
    cashless = "cashless"
    child_seat = "child_seat"
    foreign_language_driver = "foreign_language_driver"
    flight_tracking = "flight_tracking"
    meter_regulated = "meter_regulated"
    price_negotiation = "price_negotiation"


class DataSourceType(StrEnum):
    live_bookable = "live_bookable"
    live_quote = "live_quote"
    regulated_cap = "regulated_cap"
    algorithmic_estimate = "algorithmic_estimate"
    crowd_calibrated = "crowd_calibrated"
    deeplink_only = "deeplink_only"
    unavailable = "unavailable"


class BookingMode(StrEnum):
    in_app_partner = "in_app_partner"
    deep_link = "deep_link"
    phone_dispatch = "phone_dispatch"
    street_hail = "street_hail"


class FairFareStatus(StrEnum):
    below_cap = "below_cap"
    within_cap = "within_cap"
    above_cap = "above_cap"
    surge_warning = "surge_warning"
    reference_cap = "reference_cap"
    unknown = "unknown"
