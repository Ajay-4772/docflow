"""Indian GST deterministic helpers: GSTIN regex/checksum, state codes, HSN/SAC, and slabs."""

import re
from decimal import Decimal

GSTIN_REGEX = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$")
HSN_SAC_REGEX = re.compile(r"^[0-9]{4}([0-9]{2}([0-9]{2})?)?$")

_MOD36_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

VALID_STATE_CODES: dict[str, str] = {
    "01": "Jammu & Kashmir",
    "02": "Himachal Pradesh",
    "03": "Punjab",
    "04": "Chandigarh",
    "05": "Uttarakhand",
    "06": "Haryana",
    "07": "Delhi",
    "08": "Rajasthan",
    "09": "Uttar Pradesh",
    "10": "Bihar",
    "11": "Sikkim",
    "12": "Arunachal Pradesh",
    "13": "Nagaland",
    "14": "Manipur",
    "15": "Mizoram",
    "16": "Tripura",
    "17": "Meghalaya",
    "18": "Assam",
    "19": "West Bengal",
    "20": "Jharkhand",
    "21": "Odisha",
    "22": "Chhattisgarh",
    "23": "Madhya Pradesh",
    "24": "Gujarat",
    "25": "Daman & Diu",
    "26": "Dadra & Nagar Haveli",
    "27": "Maharashtra",
    "28": "Andhra Pradesh (Old)",
    "29": "Karnataka",
    "30": "Goa",
    "31": "Lakshadweep",
    "32": "Kerala",
    "33": "Tamil Nadu",
    "34": "Puducherry",
    "35": "Andaman & Nicobar Islands",
    "36": "Telangana",
    "37": "Andhra Pradesh",
    "38": "Ladakh",
    "97": "Other Territory",
    "99": "Centre Jurisdiction",
}

STANDARD_GST_SLABS: tuple[Decimal, ...] = (
    Decimal("0"),
    Decimal("0.25"),
    Decimal("3"),
    Decimal("5"),
    Decimal("12"),
    Decimal("18"),
    Decimal("28"),
)


def compute_gstin_checksum_char(first_14: str) -> str:
    """Compute the 15th GSTN Mod-36 check character for a 14-character prefix."""
    total = 0
    for idx, ch in enumerate(first_14.upper()):
        val = _MOD36_ALPHABET.index(ch)
        factor = 2 if idx % 2 == 1 else 1
        prod = val * factor
        total += (prod // 36) + (prod % 36)
    rem = (36 - (total % 36)) % 36
    return _MOD36_ALPHABET[rem]


def validate_gstin(gstin: str) -> tuple[bool, str]:
    """Validate GSTIN format, state code, and Mod-36 checksum."""
    norm = gstin.strip().upper()
    if not GSTIN_REGEX.match(norm):
        return False, f"Invalid GSTIN format: '{norm}'"
    state_code = norm[:2]
    if state_code not in VALID_STATE_CODES:
        return False, f"Invalid GSTIN state code: '{state_code}'"
    expected_check = compute_gstin_checksum_char(norm[:14])
    if norm[14] != expected_check:
        return (
            False,
            f"GSTIN checksum mismatch for '{norm}' (expected '{expected_check}', got '{norm[14]}')",
        )
    return True, "Valid GSTIN format and checksum"


def extract_state_code(place_of_supply: str | None) -> str | None:
    """Extract 2-digit Indian state code from place_of_supply string."""
    if not place_of_supply:
        return None
    s = place_of_supply.strip()
    m = re.match(r"^(\d{2})\b", s)
    if m and m.group(1) in VALID_STATE_CODES:
        return m.group(1)
    s_lower = s.lower()
    for code, name in VALID_STATE_CODES.items():
        if name.lower() in s_lower or s_lower in name.lower():
            return code
    return None


def is_valid_hsn_sac(code: str | None) -> bool:
    """Return True if HSN/SAC is 4, 6, or 8 digits."""
    if not code:
        return False
    return bool(HSN_SAC_REGEX.match(code.strip()))
