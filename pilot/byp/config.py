"""Settings, read from the environment once per process.

Every threshold the plan says is "set by testing" lives here so the pilot can
tune it without code changes. Model names are pinned on purpose: Google's
floating aliases (e.g. gemini-2.5-flash) silently re-route to newer models.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from dataclasses import dataclass, field

FEET_PER_METER = 3.280839895
METERS_PER_MILE = 1609.344

# California's "precise geolocation" radius, the plan's block band.
BLOCK_RADIUS_M = 1850 / FEET_PER_METER  # ~563.9 m
# The plan's town band and starting safety margin.
TOWN_RADIUS_M = 3 * METERS_PER_MILE  # ~4828 m

# Placeholders that others can read in this code. With one of them they could work out a photo's fingerprint.
PUBLIC_SALTS = {"", "change-me", "dev-only-salt-change-me"}


def _salt_from(key: str) -> str:
    return hmac.new(key.encode(), b"before-you-post fingerprint salt v1", hashlib.sha256).hexdigest()


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # "live" calls Gemini / OSM; "fake" runs the whole pipeline offline.
    providers: str = field(default_factory=lambda: _env("BYP_PROVIDERS", "fake"))
    # The commit that was deployed (modal_app.py fills it in). /healthz says it.
    version: str = field(default_factory=lambda: _env("BYP_VERSION", ""))

    gemini_api_key: str = field(default_factory=lambda: _env("GEMINI_API_KEY", ""), repr=False)
    # A key of its own for the image model, if somebody else pays for the pictures. Empty: the one above.
    edit_api_key: str = field(default_factory=lambda: _env("BYP_EDIT_API_KEY", ""), repr=False)
    # Enable additional paid providers only on an owner-configured paid deployment.
    paid_providers: bool = field(default_factory=lambda: _bool("BYP_PAID_PROVIDERS", False))
    places_key: str = field(default_factory=lambda: _env("GOOGLE_PLACES_API_KEY", ""), repr=False)
    overture_index: str = field(default_factory=lambda: _env("BYP_OVERTURE_INDEX", ""))
    maps_model: str = field(default_factory=lambda: _env("BYP_MAPS_MODEL", "gemini-3.8-flash"))
    business_cost_usd: float = field(default_factory=lambda: _float("BYP_BUSINESS_COST_USD", 0.10))
    nano_edit: bool = field(default_factory=lambda: _bool("BYP_NANO_EDIT", False))
    edit_cost_usd: float = field(default_factory=lambda: _float("BYP_EDIT_COST_USD", 0.20))
    geoclip_trap: bool = field(default_factory=lambda: _bool("BYP_GEOCLIP_TRAP", False))
    trap_cost_usd: float = field(default_factory=lambda: _float("BYP_TRAP_COST_USD", 0.04))
    gemini_base_url: str = field(
        default_factory=lambda: _env(
            "GEMINI_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"
        )
    )
    # Single-shot pre-screen attacker; any generateContent model works
    # (BYP_ATTACK_MODEL). Gemini 4 models keep evicted cache prefixes on disk for
    # up to 12 hours; the owner allowed that for the hackathon (Dec 20) and will
    # revisit it before real users. scripts/bench_attackers.py compares models.
    attack_model: str = field(
        default_factory=lambda: _env("BYP_ATTACK_MODEL", "gemini-3.8-flash")
    )
    # Who judges a photo in the app. "decisions" (default, owner's call Dec 21): no model guesses a
    # location. A fast model only boxes and reads the clues, and Gemini Decisions judges whether the
    # place is searchable from them (plus its town and street picks among nearby options). "flash" is
    # the old guess-the-location attacker, kept for the offline eval.
    attack_mode: str = field(default_factory=lambda: _env("BYP_ATTACK_MODE", "decisions"))
    # Fast clue finder (boxes and sign text, no guesses): the check's clue finder in "decisions"
    # mode and the fix's first look in both modes.
    spot_model: str = field(
        default_factory=lambda: _env("BYP_SPOT_MODEL", os.environ.get("BYP_ATTACK_MODEL", "gemini-3.8-flash"))
    )
    # Google's half-price tier, where a look can take a quarter of an hour. For eval/run_check.py, and not to be set
    # from the environment: on the server somebody is waiting.
    flex: bool = False
    # Decisions' yes-probability at or above which "searchable from the clues" fails the check:
    # to the town (band "town") and to the exact street or building (band "block").
    searchable_cutoff: float = field(default_factory=lambda: _float("BYP_SEARCHABLE_CUTOFF", 0.5))
    searchable_spot_cutoff: float = field(default_factory=lambda: _float("BYP_SEARCHABLE_SPOT_CUTOFF", 0.7))
    # Final check on photos the single-shot pre-screen passed: Gemini with
    # Google Search/Maps grounding and OSM lookup tools. This models the real
    # threat (a tool-using agent), bounded so it fits on the check path.
    search_attack: bool = field(default_factory=lambda: _bool("BYP_SEARCH_ATTACK", False))
    search_model: str = field(
        default_factory=lambda: _env("BYP_SEARCH_MODEL", os.environ.get("BYP_ATTACK_MODEL", "gemini-3.8-flash"))
    )
    search_google: bool = field(default_factory=lambda: _bool("BYP_SEARCH_GOOGLE", True))
    search_maps: bool = field(default_factory=lambda: _bool("BYP_SEARCH_MAPS", True))
    search_osm_tools: bool = field(default_factory=lambda: _bool("BYP_SEARCH_OSM_TOOLS", True))
    # Gemini thinking level for the searcher. On Dec 20, "low" answered in one
    # 30 s step without searching; the model default took ~60 s a step.
    # Empty sends no setting.
    search_thinking: str = field(default_factory=lambda: _env("BYP_SEARCH_THINKING", "medium"))
    # The searcher sees a larger copy: small signs matter, and some apps (X,
    # Discord, Bluesky) keep 2,000+ px.
    search_long_edge: int = field(default_factory=lambda: _int("BYP_SEARCH_LONG_EDGE", 2048))
    search_max_steps: int = field(default_factory=lambda: _int("BYP_SEARCH_MAX_STEPS", 4))
    search_timeout_s: float = field(default_factory=lambda: _float("BYP_SEARCH_TIMEOUT_S", 60.0))
    search_max_cost_usd: float = field(default_factory=lambda: _float("BYP_SEARCH_MAX_COST_USD", 0.10))
    nominatim_url: str = field(
        default_factory=lambda: _env("BYP_NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
    )
    decision_model: str = field(
        default_factory=lambda: _env("BYP_DECISION_MODEL", "gemini-decision-2")
    )
    # store=false keeps requests out of Google's logs. Documented for
    # generateContent (always sent); unconfirmed for Decisions, so the scorer
    # drops it automatically if the API rejects the field.
    decisions_send_store_false: bool = field(
        default_factory=lambda: _bool("BYP_DECISIONS_SEND_STORE_FALSE", True)
    )

    # Bands and pass rule.
    block_radius_m: float = BLOCK_RADIUS_M
    town_radius_m: float = TOWN_RADIUS_M
    pass_margin_m: float = field(
        default_factory=lambda: _float("BYP_PASS_MARGIN_M", TOWN_RADIUS_M)
    )
    # Stop when the true option's confidence is within this multiple of chance.
    # Starts at 2x; the pilot sets the real value from Decision 2's own outputs.
    near_chance_multiple: float = field(
        default_factory=lambda: _float("BYP_NEAR_CHANCE_MULTIPLE", 2.0)
    )
    # Yes/no checklist cutoff. Placeholder until the Dec 17 pilot sets it;
    # never carry over Decision 1's 0.01/0.99 clamps.
    checklist_yes_cutoff: float = field(
        default_factory=lambda: _float("BYP_CHECKLIST_YES_CUTOFF", 0.5)
    )
    # A checklist "yes" at or above this on a STRONG_CHECKLIST item fails the
    # check on its own. Placeholder until the pilot sets it.
    checklist_block_cutoff: float = field(
        default_factory=lambda: _float("BYP_CHECKLIST_BLOCK_CUTOFF", 0.8)
    )
    town_options: int = field(default_factory=lambda: _int("BYP_TOWN_OPTIONS", 50))
    street_options: int = field(default_factory=lambda: _int("BYP_STREET_OPTIONS", 50))
    town_search_radius_m: float = field(
        default_factory=lambda: _float("BYP_TOWN_SEARCH_RADIUS_M", 60_000)
    )
    street_search_radius_m: float = field(
        default_factory=lambda: _float("BYP_STREET_SEARCH_RADIUS_M", 2_500)
    )

    # Location handling. Rounding is an open owner decision; on by default
    # because it is the more private choice and still fits the 1,850 ft band.
    round_location_m: float = field(
        default_factory=lambda: _float("BYP_ROUND_LOCATION_M", 100.0)
    )

    # Hostile-file limits.
    max_upload_bytes: int = field(
        default_factory=lambda: _int("BYP_MAX_UPLOAD_BYTES", 15 * 1024 * 1024)
    )
    # A phone's "48 MP" is 8064 x 6048 and "50 MP" up to 8192 x 6144, both more than they say.
    max_pixels: int = field(default_factory=lambda: _int("BYP_MAX_PIXELS", 51_000_000))
    # Social-app style re-encode before any attack.
    social_long_edge: int = field(default_factory=lambda: _int("BYP_SOCIAL_LONG_EDGE", 1080))
    social_jpeg_quality: int = field(default_factory=lambda: _int("BYP_SOCIAL_JPEG_Q", 75))
    # The clue finder reads a sharper copy: a small sign lost at 1,080 px is still in the photo.
    finder_long_edge: int = field(default_factory=lambda: _int("BYP_FINDER_LONG_EDGE", 2048))
    finder_jpeg_quality: int = field(default_factory=lambda: _int("BYP_FINDER_JPEG_Q", 90))
    # Besides the whole photo, the clue finder looks at this many close-ups per side (2: four of them),
    # because a model gives any picture the same small budget of attention. 0 or 1: one look only.
    # Every look is a paid call of about a fifth of a cent, and twice that from Jan 1, 2027.
    zoom: int = field(default_factory=lambda: _int("BYP_ZOOM", 2))
    # A look for clues, or a question to Decisions, that hasn't been answered after this many seconds is
    # asked a second time beside the first (they normally take 1 to 5 s). 0: never ask twice.
    ask_again_s: float = field(default_factory=lambda: _float("BYP_ASK_AGAIN_S", 10.0))
    # The fixed photo is handed back no larger than this, the size the check looks at: a sign too small
    # for us to read must not come back in a sharper copy. 0: the size it was sent in.
    export_long_edge: int = field(default_factory=lambda: _int("BYP_EXPORT_LONG_EDGE", 2048))

    # Abuse and spend limits.
    scored_checks_per_photo_per_week: int = field(
        default_factory=lambda: _int("BYP_SCORED_CHECKS_PER_WEEK", 2)
    )
    checks_per_client_per_hour: int = field(
        default_factory=lambda: _int("BYP_CHECKS_PER_HOUR", 6)
    )
    daily_spend_limit_usd: float = field(
        default_factory=lambda: _float("BYP_DAILY_SPEND_LIMIT_USD", 5.0)
    )
    # Paid model calls a day, checked before each one. A check makes six (five looks for clues and one
    # question to Decisions), a fix about 25.
    gemini_daily_max: int = field(default_factory=lambda: _int("BYP_GEMINI_DAILY_MAX", 500))
    # "geoclip" tries a free local model before /v1/check calls Gemini.
    local_attacker: str = field(default_factory=lambda: _env("BYP_LOCAL_ATTACKER", ""))
    # Goes into the hashes of photos and devices. Left out, the live server makes one from the Supabase key,
    # which stays the same across restarts (see __post_init__).
    fingerprint_salt: str = field(default_factory=lambda: _env("BYP_FINGERPRINT_SALT", ""), repr=False)
    # Supabase keeps the weekly photo limit, daily band counts and the day's calls and dollars (see
    # byp/store.py). Both empty: all limits in memory, no counts. The key is the project's secret
    # (service_role) key.
    supabase_url: str = field(default_factory=lambda: _env("SUPABASE_URL", ""))
    supabase_secret_key: str = field(default_factory=lambda: _env("SUPABASE_SECRET_KEY", ""), repr=False)
    # Logging in with an emailed code (accounts.py). It also needs the two above, the login_limits migration,
    # and an email sender set up in Supabase Auth, or no code arrives.
    accounts: bool = field(default_factory=lambda: _bool("BYP_ACCOUNTS", False))
    login_codes_per_email_per_hour: int = field(default_factory=lambda: _int("BYP_LOGIN_CODES_PER_EMAIL_PER_HOUR", 5))
    login_codes_per_device_per_hour: int = field(default_factory=lambda: _int("BYP_LOGIN_CODES_PER_DEVICE_PER_HOUR", 10))
    login_codes_per_day: int = field(default_factory=lambda: _int("BYP_LOGIN_CODES_PER_DAY", 200))  # everyone's
    login_tries_per_email_per_hour: int = field(default_factory=lambda: _int("BYP_LOGIN_TRIES_PER_EMAIL_PER_HOUR", 10))
    login_tries_per_device_per_hour: int = field(default_factory=lambda: _int("BYP_LOGIN_TRIES_PER_DEVICE_PER_HOUR", 30))
    # Separate original-upload path. On-device edits can be checked through
    # /v1/check without ever enabling this route.
    # The fix step on the server (/v1/fix). The owner chose (Dec 20) to fix on
    # the server: the phone only strips the file's GPS and obvious text.
    server_fix: bool = field(default_factory=lambda: _bool("BYP_SERVER_FIX", True))
    # "edit": Decision 2 plans and the image model edits (the owner's design).
    # "fill": h1matthew's finders + fill flow (fix/flow.py), no image model.
    fix_engine: str = field(default_factory=lambda: _env("BYP_FIX_ENGINE", "edit"))
    edit_model: str = field(default_factory=lambda: _env("BYP_EDIT_MODEL", "gemini-nano-banana-3"))
    plan_model: str = field(
        default_factory=lambda: _env("BYP_PLAN_MODEL", os.environ.get("BYP_DECISION_MODEL", "gemini-decision-2"))
    )
    # A region is edited when Decision 2's "this gives the place away" is at
    # least this. Grid tiles (scene, not a named clue) need more.
    edit_leak_cutoff: float = field(default_factory=lambda: _float("BYP_EDIT_LEAK_CUTOFF", 0.5))
    edit_grid_cutoff: float = field(default_factory=lambda: _float("BYP_EDIT_GRID_CUTOFF", 0.7))
    # Grid tiles per side shown to the planner besides the named clues (0 = none).
    edit_grid: int = field(default_factory=lambda: _int("BYP_EDIT_GRID", 3))
    # Normal leaves a part of the view in that takes up more of the photo than this: a hill, trees, a house, a
    # landmark (owner, Dec 22). Signs, plates, codes and other writing change at any size up to the next setting.
    edit_max_scene: float = field(default_factory=lambda: _float("BYP_EDIT_MAX_SCENE", 0.03))
    # One edit bigger than this share of the photo is reported, not made.
    edit_max_area: float = field(default_factory=lambda: _float("BYP_EDIT_MAX_AREA", 0.35))
    # Long edge of the copy the image model edits.
    edit_long_edge: int = field(default_factory=lambda: _int("BYP_EDIT_LONG_EDGE", 2048))
    # Signs that would take two pictures or more share one, up to four of them (providers/sheet.py).
    edit_sheet: bool = field(default_factory=lambda: _bool("BYP_EDIT_SHEET", True))
    # How long the image model thinks before it paints. Empty: as long as it likes, which made a picture of 4
    # cents cost up to 12 and look no better (live, Dec 22). Nano Banana 3 refuses "low".
    edit_thinking: str = field(default_factory=lambda: _env("BYP_EDIT_THINKING", "minimal"))
    # Mean per-pixel change (0-255) outside the boxes above which an edit is
    # thrown away as moved or recoloured.
    edit_max_outside_diff: float = field(default_factory=lambda: _float("BYP_EDIT_MAX_OUTSIDE_DIFF", 18.0))
    # How far across its box the longest changed piece of a scene edit (trees, ornaments, towers) has to go,
    # in percent; for a hill, how much of its box has to be different. One below that counts as left alone and
    # gets one firmer try. 0 turns the retry off.
    edit_min_scene_change: float = field(default_factory=lambda: _float("BYP_EDIT_MIN_SCENE_CHANGE", 25.0))
    # Once the blanked photo passes, letter blank house numbers and street signs with made-up
    # stand-ins (the owner wants decoys, not blanks, Dec 20). Street names must be absent within
    # 25 miles on the map, or the sign stays blank.
    edit_standins: bool = field(default_factory=lambda: _bool("BYP_EDIT_STANDINS", True))
    # Our own code takes off what an edit leaves of the old words (fix/traces.py). Needs our own reader (finders). Off:
    # on 15 real photos it helped one a little and made two worse (Dec 23).
    edit_traces: bool = field(default_factory=lambda: _bool("BYP_EDIT_TRACES", False))
    # Decoy styles must be at least this far from the user.
    edit_decoy_min_km: float = field(default_factory=lambda: _float("BYP_EDIT_DECOY_MIN_KM", 1500.0))
    # Comma-separated: text, barcodes, plates, or fake. Each needs the "fix" extra.
    finders: str = field(default_factory=lambda: _env("BYP_FINDERS", ""))
    # opencv, migan, lama, or plain (NumPy only). Left empty, it follows fill_model:
    # LaMa or MI-GAN if that file is set, else OpenCV. See scripts/bench_fill.py.
    filler: str = field(default_factory=lambda: _env("BYP_FILLER", ""))
    fill_model: str = field(default_factory=lambda: _env("BYP_FILL_MODEL", ""))
    # Write fake numbers and street names instead of leaving clues blank.
    standins: bool = field(default_factory=lambda: _bool("BYP_STANDINS", False))
    # A bigger fill than this share of the photo would show.
    fix_max_area: float = field(default_factory=lambda: _float("BYP_FIX_MAX_AREA", 0.15))
    fix_extra_rounds: int = field(default_factory=lambda: _int("BYP_FIX_EXTRA_ROUNDS", 2))
    # What one photo may cost. Past this no further round starts, and the photo goes back with its last
    # verdict. Strong gets one and a half times this, Max twice. 0: no limit but the day's.
    fix_max_usd: float = field(default_factory=lambda: _float("BYP_FIX_MAX_USD", 0.40))
    # The same after this many seconds. The server is cut off after ten minutes (modal_app.py), and then nothing
    # comes back for what was paid. 0: no limit.
    fix_max_s: float = field(default_factory=lambda: _float("BYP_FIX_MAX_S", 300.0))
    # Trees, hills and houses that are small enough for Normal to change (``edit_max_scene``) are left alone in a
    # photo that passes the check with them, and change in the second round if it doesn't (owner, Dec 21). The same
    # goes for a photo without a score: does it still lead anywhere? Off: they change at once, along with the signs.
    scenery_last: bool = field(default_factory=lambda: _bool("BYP_SCENERY_LAST", True))
    # Normal keeps the view, so a photo whose view gives the town away can't pass there. Before parts of the scene are
    # painted another time, Decisions is shown a copy with all of them covered. If it is at least this sure that the
    # town can still be found, only what can be read is worth another picture. This is more than ``searchable_cutoff``,
    # so that a close call gets its try. 0: never asked.
    view_tells_cutoff: float = field(default_factory=lambda: _float("BYP_VIEW_TELLS_CUTOFF", 0.6))
    fix_max_name_lookups: int = field(default_factory=lambda: _int("BYP_FIX_MAX_NAME_LOOKUPS", 8))
    fix_jpeg_quality: int = field(default_factory=lambda: _int("BYP_FIX_JPEG_Q", 92))

    turnstile_secret: str = field(default_factory=lambda: _env("TURNSTILE_SECRET", ""), repr=False)
    # Proxies of our own between the internet and this server. 0 (Modal): the address that connected
    # is the visitor. The X-Forwarded-For header is only believed that many hops back, because
    # anyone can send one, and a made-up address would be a new device for the hourly limit.
    trusted_proxies: int = field(default_factory=lambda: _int("BYP_TRUSTED_PROXIES", 0))
    # /v1/score: Decision 2's answer alone. Off: the app doesn't use it, and it has no weekly limit
    # per photo, so it would let someone try a stranger's photo against one place after another.
    score_endpoint: bool = field(default_factory=lambda: _bool("BYP_SCORE_ENDPOINT", False))

    # Which map the check asks. "first": Overture's open map files (byp/open_map.py), and Overpass for what they can't
    # say. "spare": the other way round. "off": Overpass alone.
    open_map: str = field(default_factory=lambda: _env("BYP_OPEN_MAP", "first"))
    # Overpass. private.coffee welcomes any project; overpass-api.de asks apps to stay away, so it's
    # only the spare (https://wiki.openstreetmap.org/wiki/Overpass_API#Public_Overpass_API_instances).
    overpass_url: str = field(
        default_factory=lambda: _env(
            "BYP_OVERPASS_URL",
            "https://overpass.private.coffee/api/interpreter,https://overpass-api.de/api/interpreter",
        )
    )
    osm_user_agent: str = field(
        default_factory=lambda: _env("BYP_OSM_USER_AGENT", "before-you-post-pilot/0.1")
    )
    osm_min_interval_s: float = field(
        default_factory=lambda: _float("BYP_OSM_MIN_INTERVAL_S", 1.0)
    )
    osm_cache_ttl_s: float = field(
        default_factory=lambda: _float("BYP_OSM_CACHE_TTL_S", 3600.0)
    )

    def __post_init__(self) -> None:
        if self.providers == "live" and self.fingerprint_salt.strip() in PUBLIC_SALTS:
            # Without Supabase the limits are in memory, and a salt for this process alone will do.
            object.__setattr__(self, "fingerprint_salt", _salt_from(self.supabase_secret_key or secrets.token_hex(32)))

    @property
    def salt_follows_key(self) -> bool:
        """Whether the salt is made from the Supabase key, and so changes when that does."""
        return self.fingerprint_salt == _salt_from(self.supabase_secret_key)

    @property
    def looks(self) -> int:
        """Paid calls in one look for clues: the whole photo, and its close-ups."""
        return 1 + self.zoom**2 if self.zoom > 1 else 1


def get_settings() -> Settings:
    return Settings()
