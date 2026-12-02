"""產業先驗：以 Yahoo Finance 的 industry 名稱對應景氣敏感度、供應鏈階次、大宗商品屬性。

GICS 需付費授權，這裡用 Yahoo 的產業名稱代替；之後若改用 GICS，只要換掉這張表。
"""
from __future__ import annotations

DEEP = {
    "Steel", "Copper", "Aluminum", "Other Industrial Metals & Mining", "Gold", "Silver", "Other Precious Metals & Mining",
    "Coking Coal", "Thermal Coal", "Uranium", "Chemicals", "Agricultural Inputs", "Lumber & Wood Production",
    "Oil & Gas E&P", "Oil & Gas Integrated", "Oil & Gas Drilling", "Oil & Gas Equipment & Services",
    "Oil & Gas Refining & Marketing", "Auto Manufacturers", "Airlines", "Marine Shipping", "Residential Construction",
    "Paper & Paper Products",
}
CYC = {
    "Semiconductor Equipment & Materials", "Specialty Industrial Machinery", "Farm & Heavy Construction Machinery",
    "Integrated Freight & Logistics", "Trucking", "Railroads", "Auto Parts", "Building Materials",
    "Building Products & Equipment", "Specialty Retail", "Home Improvement Retail", "Advertising Agencies",
    "Rental & Leasing Services", "Engineering & Construction", "Industrial Distribution", "Leisure",
    "Resorts & Casinos", "Travel Services", "Lodging", "Furnishings, Fixtures & Appliances", "Apparel Retail",
    "Apparel Manufacturing", "Packaging & Containers", "Specialty Chemicals", "Electrical Equipment & Parts",
    "Conglomerates", "Metal Fabrication", "Recreational Vehicles", "Department Stores", "Footwear & Accessories",
    "Staffing & Employment Services", "Real Estate Services", "Tools & Accessories",
}
DEFENSIVE = {
    "Beverages - Non-Alcoholic", "Beverages - Brewers", "Beverages - Wineries & Distilleries",
    "Household & Personal Products", "Packaged Foods", "Confectioners", "Tobacco", "Utilities - Regulated Electric",
    "Utilities - Regulated Gas", "Utilities - Diversified", "Utilities - Regulated Water", "Telecom Services",
    "Waste Management", "Discount Stores", "Grocery Stores", "Drug Manufacturers - General", "Healthcare Plans",
    "Medical Distribution", "Pharmaceutical Retailers", "Food Distribution", "Farm Products",
}
COMMODITY = {
    "Steel", "Copper", "Aluminum", "Other Industrial Metals & Mining", "Gold", "Silver", "Other Precious Metals & Mining",
    "Coking Coal", "Thermal Coal", "Uranium", "Chemicals", "Agricultural Inputs", "Lumber & Wood Production",
    "Oil & Gas E&P", "Oil & Gas Integrated", "Oil & Gas Drilling", "Oil & Gas Refining & Marketing",
    "Paper & Paper Products", "Farm Products",
}
UP = {
    "Semiconductor Equipment & Materials", "Oil & Gas Equipment & Services", "Oil & Gas Drilling", "Oil & Gas E&P",
    "Specialty Chemicals", "Chemicals", "Steel", "Copper", "Aluminum", "Other Industrial Metals & Mining", "Gold",
    "Silver", "Coking Coal", "Thermal Coal", "Uranium", "Specialty Industrial Machinery",
    "Farm & Heavy Construction Machinery", "Building Materials", "Lumber & Wood Production", "Agricultural Inputs",
    "Industrial Distribution", "Metal Fabrication", "Electrical Equipment & Parts", "Scientific & Technical Instruments",
    "Tools & Accessories", "Rental & Leasing Services", "Engineering & Construction",
}
MID = {
    "Semiconductors", "Electronic Components", "Computer Hardware", "Communication Equipment", "Auto Parts",
    "Packaging & Containers", "Oil & Gas Refining & Marketing", "Oil & Gas Midstream", "Oil & Gas Integrated",
    "Integrated Freight & Logistics", "Trucking", "Railroads", "Marine Shipping", "Aerospace & Defense",
    "Specialty Business Services", "Information Technology Services", "Medical Instruments & Supplies",
    "Paper & Paper Products", "Food Distribution", "Medical Distribution", "Electronics & Computer Distribution",
}


def cycle_prior(industry: str | None) -> str | None:
    if not industry:
        return None
    if industry in DEEP:
        return "deep"
    if industry in CYC:
        return "cyc"
    if industry in DEFENSIVE or industry.startswith("Utilities"):
        return "defensive"
    return None


def tier_prior(industry: str | None) -> str | None:
    if not industry:
        return None
    if industry in UP:
        return "up"
    if industry in MID:
        return "mid"
    return "end"


def is_commodity(industry: str | None) -> bool:
    return bool(industry) and industry in COMMODITY


def is_utility(industry: str | None) -> bool:
    return bool(industry) and industry.startswith("Utilities")
