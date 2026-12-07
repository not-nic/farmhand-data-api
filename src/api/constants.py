"""
Module containing Enums used within the Farmhand application.
"""

from collections.abc import Iterable

from strenum import StrEnum


class ModHubMapFilters(StrEnum):
    """
    All map filters for the modhub, used to scrape all maps.
    """

    EUROPEAN_MAPS = "mapEurope"
    NORTH_AMERICAN_MAPS = "mapNorthAmerica"
    SOUTH_AMERICAN_MAPS = "mapSouthAmerica"
    OTHER_MAPS = "mapOthers"


class ModHubLabels(StrEnum):
    """
    ModHub mod labels.
    """

    NEW = "NEW!"
    PREFAB = "PREFAB!"
    UPDATE = "UPDATE!"
    UNTAGGED = "untagged"


class FarmhandMapFilters(StrEnum):
    """
    Map filters used internally within the farmhand application.
    """

    EUROPEAN_MAPS = "map_europe"
    NORTH_AMERICAN_MAPS = "map_north_america"
    SOUTH_AMERICAN_MAPS = "map_south_america"
    OTHER_MAPS = "map_others"


class GameVersions(StrEnum):
    """
    Versions of the supported and used for scraping.
    """

    FS_2025 = "fs2025"
    FS_2022 = "fs2022"


class ContentType(StrEnum):
    """
    Content types supported by Farming Simulator save games.
    """

    XML = "application/xml"
    I3D = "application/xml"
    PNG = "image/png"
    WEBP = "image/webp"
    JPG = "image/jpeg"
    JPEG = "image/jpeg"
    BINARY_OCTET_STREAM = "binary/octet-stream"


class IngestionStatus(StrEnum):
    """
    Ingestion Status Enums for map processing.

    Steps:
        - Pending: The Mod has been scraped from the ModHub.
        - Downloaded: The mod has been downloaded and stored in the S3/MinIO bucket.
        - Extracted: The required files have been extracted from the bucket, stored in S3,
                     and the archive deleted.
        - Parsed: The files are parsed, and the database updated with ModDesc, XML Data, etc.
        - Complete: The mod is ingested.
        - Failed: it failed on one of these steps and needs to be retried.
    """

    PENDING = "pending"
    DOWNLOADING = "downloading"
    DOWNLOADED = "downloaded"
    EXTRACTING = "extracting"
    EXTRACTED = "extracted"
    PARSING = "parsing"
    PARSED = "parsed"
    COMPLETE = "complete"
    FAILED = "failed"


class XmlHandler(StrEnum):
    """
    XML handlers run in the 'EXTRACTED' stage, used to re-run a subset on a reingest.
    """

    MOD_DESC = "mod_desc"
    VEHICLES = "vehicles"
    MAPS = "maps"
    INFO_LAYERS = "info_layers"
    FARMLANDS = "farmlands"
    CROPS = "crops"

    @staticmethod
    def names(handlers: Iterable[XmlHandler]) -> str:
        """
        :param handlers: XML handlers, e.g. {XmlHandler.VEHICLES, XmlHandler.MAPS}.
        :return: Their values for log messages, e.g. "maps, vehicles".
        """
        return ", ".join(sorted(handler.value for handler in handlers))


class AssetType(StrEnum):
    """
    Assets used in a farming simulator Mod,
    e.g. Icon, Overview and Preview .dds.

    Map assets:
        ICON - mod icon from modDesc.xml iconFilename.
        OVERVIEW - top-down map overview image from maps.xml.
        PREVIEW - map preview/thumbnail image.
    """

    ICON = "icon"
    OVERVIEW = "overview"
    PREVIEW = "preview"


class SoilType(StrEnum):
    """
    Precision Farming soil type classification, in soil map pixel value order.
    """

    LOAMY_SAND = "loamy_sand"
    SANDY_LOAM = "sandy_loam"
    LOAM = "loam"
    SILTY_CLAY = "silty_clay"


class SeedRateLevel(StrEnum):
    """
    Precision Farming seed rate levels, in the order the game lists their values.
    """

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class PrecisionFarmingPath(StrEnum):
    """
    Paths to Precision Farming entries, from the root of PrecisionFarming.xml (BASE_*)
    or a map.xml with its own <precisionFarming> block (MAP_*).
    """

    BASE_NITROGEN = "nitrogenMap/fruitRequirements/fruitRequirement"
    BASE_SEED_RATES = "seedRateMap/fruitTypes/fruitType"
    MAP_NITROGEN = "precisionFarming/fruitRequirements/fruitRequirement"
    MAP_SEED_RATES = "precisionFarming/seedRateMap/fruitTypes/fruitType"


# Growth periods in calendar order, paired with their real-world month.
GROWTH_PERIOD_MONTHS = (
    ("EARLY_SPRING", "March"),
    ("MID_SPRING", "April"),
    ("LATE_SPRING", "May"),
    ("EARLY_SUMMER", "June"),
    ("MID_SUMMER", "July"),
    ("LATE_SUMMER", "August"),
    ("EARLY_AUTUMN", "September"),
    ("MID_AUTUMN", "October"),
    ("LATE_AUTUMN", "November"),
    ("EARLY_WINTER", "December"),
    ("MID_WINTER", "January"),
    ("LATE_WINTER", "February"),
)

# Safety bound on the harvest month simulation; real crops settle well within two years.
MAX_GROWTH_SIMULATION_STEPS = 24


class MapCropOrigin(StrEnum):
    """
    Where a map crop's data came from.

        BASE - the base game catalogue crop, used as-is.
        OVERRIDE - a map-authored foliage XML replacing a catalogue crop of the same fruit type.
        CUSTOM - a map-authored foliage XML for a fruit type not in the catalogue.
    """

    BASE = "base"
    OVERRIDE = "override"
    CUSTOM = "custom"


class SoilMapSource(StrEnum):
    """
    Where a map's soil types were computed from.

        MAP - the map's own soil map, declared in maps.xml or the i3d.
        BASE_GAME - a soil map referenced through a "$data/maps/" path, see BaseGameSoilMap.
        GENERIC - Precision Farming's default, used when the map's soil map is missing.
    """

    MAP = "map"
    BASE_GAME = "base_game"
    GENERIC = "generic"


class BaseGameSoilMap(StrEnum):
    """
    Base game maps a mod map's soil map can point at, by folder name. Only mapEU
    ships its own soil map, the others come from the Precision Farming mod.
    """

    MAP_EU = "mapEU"
    MAP_US = "mapUS"
    MAP_AS = "mapAS"

    @classmethod
    def from_path(cls, soil_map_path: str) -> BaseGameSoilMap | None:
        """
        :param soil_map_path: A soil map path, e.g. "$data/maps/mapEU/data/infoLayer_soilMaps.grle".
        :return: The matching base game map, ignoring case, or None for any other path.
        """
        prefix = "$data/maps/"
        if not soil_map_path.startswith(prefix):
            return None

        folder = soil_map_path.removeprefix(prefix).split("/", 1)[0].lower()
        return next((soil_map for soil_map in cls if soil_map.value.lower() == folder), None)

    @property
    def resource_key(self) -> str:
        """
        :return: The converted soil map's key in the resources bucket.
        """
        if self is BaseGameSoilMap.MAP_EU:
            return f"base-soil-maps/{self.value}.png"

        return f"precision-farming-soil-maps/{self.value}.png"


class AreaType(StrEnum):
    """
    Area Type Enum used within a map.i3d file to split farmlands from unusable areas.
    """

    FARMLAND = "Open Land"
    CITY = "City"
    VILLAGE = "Village"
    HARBOR = "Harbor"
    INDUSTRIAL = "Industrial"
    OPEN_WATER = "Open Water"
    NO_WATER = "No Water"
    NEAR_WATER = "Near Water"
    UNKNOWN = "Unknown"


class IgnoredFillType(StrEnum):
    """
    Fill types that are internal to the game and never shown, e.g. brake air.
    """

    AIR = "AIR"


class ConsumableFillType(StrEnum):
    """
    A vehicle's own consumables, not counted as cargo.
    """

    DIESEL = "DIESEL"
    DEF = "DEF"
    ELECTRICCHARGE = "ELECTRICCHARGE"
    METHANE = "METHANE"


class FillTypeCategory(StrEnum):
    """
    Fill type category names that can't be derived from the key; there are no l10n texts.
    """

    AUGERWAGON = "Auger Wagon"
    FORAGEHARVESTER = "Forage Harvester"
    FORAGEWAGON = "Forage Wagon"
    LOADINGVEHICLE = "Loading Vehicle"
    MANURESPREADER = "Manure Spreader"
    MANURESPREADER_ORCHARDS = "Orchard Manure Spreader"
    MIXERWAGON = "Mixer Wagon"
    ROOTCROP_BELT = "Root Crop Belt"
    SILAGETRAILER = "Silage Trailer"
    SLURRYTANK = "Slurry Tank"
    TOPLIFTINGHARVESTER = "Top Lifting Harvester"

    @classmethod
    def from_key(cls, key: str) -> FillTypeCategory | None:
        """
        :param key: A fill type category, ignoring case, e.g. "augerWagon".
        :return: The matching category, or None if its name derives from the key.
        """
        return cls.__members__.get(key.upper())


class OfficialDlcMod(StrEnum):
    """
    Official DLCs installed as mods rather than pdlc packs, by mod folder name.
    """

    PRECISION_FARMING = "FS25_precisionFarming"

    @classmethod
    def from_folder(cls, folder: str) -> OfficialDlcMod | None:
        """
        :param folder: A mod folder name, ignoring case, e.g. "FS25_precisionFarming".
        :return: The matching official DLC, or None for any other mod.
        """
        folder = folder.lower()
        return next((mod for mod in cls if mod.value.lower() == folder), None)

    @property
    def pack(self) -> str:
        """
        :return: The pack name used in config path keys, e.g. "precisionFarming".
        """
        return self.value.removeprefix("FS25_")


class DlcPathPrefix(StrEnum):
    """
    Prefixes of DLC config paths, followed by the pack name.
    """

    PDLC_DIR = "$pdlcdir$"
    PDLC = "$pdlc/"


class ModPathPrefix(StrEnum):
    """
    Prefixes of mod and map config paths.
    """

    MOD_DIR = "$moddir$"
    MAP_DIR = "$mapdir$"


class BaseGamePathPrefix(StrEnum):
    """
    Prefixes of base game config paths.
    """

    DATA_DIR = "$data/"
    DATA = "data/"


class ExcludedVehicleFolder(StrEnum):
    """
    Folders under vehicles/ holding items that aren't shop vehicles, e.g. trains.
    """

    TRAIN = "train"


class ExcludedVehicleType(StrEnum):
    """
    Vehicle types that aren't shop vehicles, found in an item's function keys,
    e.g. "$l10n_function_sportBoat".
    """

    BOAT = "boat"
    VESSEL = "vessel"


class VehicleCategory(StrEnum):
    """
    Vehicle shop categories Enum.
    """

    ANIMALTRANSPORT = "Animal Transport"
    AUGERWAGONS = "Auger Wagons"
    BALELOADERS = "Bale Loaders"
    BALERSROUND = "Round Balers"
    BALERSSQUARE = "Square Balers"
    BALEWRAPPERS = "Bale Wrappers"
    BALINGMISC = "Baling Equipment"
    BANANACULTIVATION = "Banana Equipment"
    BARRELS = "Barrels"
    BEETHARVESTERCUTTERS = "Beet Harvester Headers"
    BEETHARVESTERS = "Beet Harvesters"
    BEETLOADING = "Beet Loaders"
    BELTS = "Conveyor Belts"
    CARS = "Cars"
    COFFEECULTIVATION = "Coffee Equipment"
    COMBINEWINDROWER = "Swathers"
    CORNHEADERS = "Corn Headers"
    COTTONHARVESTERS = "Cotton Harvesters"
    COTTONTRANSPORT = "Cotton Transport"
    CULTIVATORS = "Cultivators"
    CUTTERS = "Headers"
    CUTTERTRAILERS = "Header Trailers"
    DISCHARROWS = "Disc Harrows"
    FERTILIZERSPREADERS = "Fertilizer Spreaders"
    FORAGEHARVESTERCUTTERS = "Forage Harvester Headers"
    FORAGEHARVESTERCUTTERTRAILERS = "Forage Harvester Header Trailers"
    FORAGEHARVESTERS = "Forage Harvesters"
    FORAGEMIXERS = "Forage Mixers"
    FORESTRYEXCAVATORS = "Forestry Excavators"
    FORESTRYEXCAVATORTOOLS = "Forestry Excavator Tools"
    FORESTRYFORWARDERS = "Forwarders"
    FORESTRYHARVESTERS = "Forestry Harvesters"
    FORESTRYMISC = "Forestry Equipment"
    FORESTRYMULCHERS = "Forestry Mulchers"
    FORESTRYPLANTERS = "Tree Planters"
    FORESTRYSTUMPCUTTERS = "Stump Cutters"
    FORESTRYWINCHES = "Forestry Winches"
    FORKLIFTS = "Forklifts"
    FRONTLOADERS = "Front Loaders"
    FRONTLOADERTOOLS = "Front Loader Tools"
    FRONTLOADERVEHICLES = "Front Loader Vehicles"
    GRAPEHARVESTERS = "Grape Harvesters"
    GRAPETOOLS = "Grape Tools"
    GRAPETRAILERS = "Grape Trailers"
    GRASSLANDCARE = "Grassland Care"
    GREENBEANHARVESTERS = "Green Bean Harvesters"
    HANDTOOLSMISC = "Hand Tools"
    HARVESTERS = "Harvesters"
    LEVELER = "Levelers"
    LOADERWAGONS = "Loader Wagons"
    LOWLOADERS = "Low Loaders"
    MANURESPREADERS = "Manure Spreaders"
    MISC = "Miscellaneous"
    MISCDRIVABLES = "Miscellaneous Vehicles"
    MOWERS = "Mowers"
    MULCHERS = "Mulchers"
    NEXAT = "NEXAT"
    OLIVEHARVESTERS = "Olive Harvesters"
    ONIONHARVESTING = "Onion Harvesters"
    ONIONPLANTING = "Onion Planters"
    PEAHARVESTERS = "Pea Harvesters"
    PLANTERS = "Planters"
    PLOWS = "Plows"
    POTATOHARVESTING = "Potato Harvesters"
    POTATOPLANTING = "Potato Planters"
    POWERHARROWS = "Power Harrows"
    RICEHARVESTERS = "Rice Harvesters"
    RICEPLANTERS = "Rice Planters"
    ROLLERS = "Rollers"
    SEEDERS = "Seeders"
    SEEDTANKS = "Seed Tanks"
    SILOCOMPACTION = "Silo Compaction"
    SKIDSTEERTOOLS = "Skid Steer Tools"
    SKIDSTEERVEHICLES = "Skid Steers"
    SLURRYTANKS = "Slurry Tanks"
    SLURRYTOOLS = "Slurry Tools"
    SLURRYTRANSPORT = "Slurry Transport"
    SPADERS = "Spaders"
    SPECIALHEADERS = "Special Headers"
    SPINACHHARVESTERS = "Spinach Harvesters"
    SPRAYERS = "Sprayers"
    STONEPICKERS = "Stone Pickers"
    STRAWBLOWERS = "Straw Blowers"
    SUBSOILERS = "Subsoilers"
    SUGARCANEHARVESTERS = "Sugarcane Harvesters"
    SUGARCANEPLANTERS = "Sugarcane Planters"
    SUGARCANETRANSPORT = "Sugarcane Transport"
    TEDDERS = "Tedders"
    TELELOADERTOOLS = "Telehandler Tools"
    TELELOADERVEHICLES = "Telehandlers"
    TRACTORSL = "Large Tractors"
    TRACTORSM = "Medium Tractors"
    TRACTORSS = "Small Tractors"
    TRAILERS = "Trailers"
    TRAILERSCHANGINGSYSTEM = "Hooklift Trailers"
    TRAILERSSEMI = "Semi-Trailers"
    TRUCKS = "Trucks"
    VEGETABLEHARVESTERS = "Vegetable Harvesters"
    VEGETABLEPLANTERS = "Vegetable Planters"
    WEEDERS = "Weeders"
    WEIGHTS = "Weights"
    WHEELLOADERTOOLS = "Wheel Loader Tools"
    WHEELLOADERVEHICLES = "Wheel Loaders"
    WINDROWERS = "Windrowers"
    WINTEREQUIPMENT = "Winter Equipment"
    WOODCHIPPERS = "Wood Chippers"
    WOODTRANSPORT = "Wood Transport"

    @classmethod
    def from_key(cls, key: str) -> VehicleCategory | None:
        """
        :param key: A raw shop category, ignoring case, e.g. "TRACTORSM".
        :return: The matching category, or None if it is unknown (e.g. mod-added).
        """
        return cls.__members__.get(key.upper())

    @classmethod
    def from_slug(cls, slug: str) -> VehicleCategory | None:
        """
        :param slug: A category slug, ignoring case, e.g. "medium_tractors".
        :return: The matching category, or None if no category has that slug.
        """
        slug = slug.lower()
        return next((category for category in cls if category.slug == slug), None)

    @property
    def slug(self) -> str:
        """
        :return: The slug for this category, e.g. "medium_tractors".
        """
        words = "".join(c if c.isalnum() else " " for c in self.value.lower()).split()
        return "_".join(words)
