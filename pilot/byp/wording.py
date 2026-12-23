"""What a shop, a school, a gate or a campaign says on its sign beside its name.

The image model gives such a sign a made-up name and is told to leave plain words like FOR SALE as they are. Of the real
words that are still there afterwards, each one counts as a name unless it surely says what the place is. OPEN DOOR
BAPTIST CHURCH has a name, and so has THE PRESERVE APARTMENTS. A harmless word that isn't listed here costs a second
picture, and the sign may say no more than WELCOME then.
"""

from __future__ import annotations

import re
from itertools import product, takewhile

from .names import fold, without_times

# No family, no town and no shop worth speaking of is called by one of these alone.
_NOTICES = frozenset("""
  a an and or the of at in on by for from with to as is are be us your our any no not if here now only also must out
  off per after before until till through thru join yes it its til

  open opens opening closed closes hour hours hrs daily weekly week weekday weekdays weekend weekends am pm noon
  midnight monday tuesday wednesday thursday friday saturday sunday mondays tuesdays wednesdays thursdays fridays
  saturdays sundays mon tue tues wed thu thur thurs fri sat holidays since est established year years month months
  monthly

  sale sales sold rent rental rentals lease leasing leased available vacancy vacancies apartment apartments apt apts
  condo condos condominium condominiums townhome townhomes townhouse townhouses duplex bedroom bedrooms baths
  furnished acres lots appointment appointments call text contact visit ask information info details owner owners
  agent agents broker brokers realtor realtors realty property properties management manager listing listings listed
  reduced pending builder builders developer developers development financing

  auto automotive physical health animal animals dr drs dds dmd md dvm od esq cpa phd rn mr mrs ms llc llp inc ltd
  corp co company associate associates assistant enterprises industries products group licensed insured bonded
  estimates hiring accepted

  daycare childcare preschool kindergarten elementary nursery tutoring lessons classes student students teacher
  teachers principal coach pta pto football baseball softball soccer basketball volleyball swimming playground
  cemetery trailhead lifeguard department dept office offices services service council commission commissioner
  commissioners authority association hoa homeowners trustee trustees sheriff police mayor senator senate congress
  representative governor president treasurer clerk auditor assessor coroner supervisor supervisors superintendent
  candidate committee vote elect reelect election republican democrat democratic baptist lutheran methodist
  presbyterian episcopal catholic pentecostal evangelical worship pastor pastors rev reverend father brother sister
  minister ministry ministries congratulations congrats graduate graduates graduation seniors birthday anniversary
  thanks parent parents pray carnival fundraiser raffle picnic concert parade

  private parking trespassing trespassers soliciting solicitors smoking diving fishing loitering littering litter
  dumping skateboarding alcohol dogs dog leash please notice caution warning danger enter entrance exit driveway
  driveways children resident residents member members guests visitor visitors customer customers employee employees
  staff permit permits permitted required prohibited allowed authorized unauthorized violators violations towed
  prosecuted video surveillance camera cameras premises area restrooms emergency delivery deliveries loading
  handicapped accessible rules duty carefully safely slowly suspicious activity activities reported supervised
  unsupervised unattended motorized monitored recorded protected patrolled enforced expense response armed unless
  without designated adult adults minors personnel hands inside outside shirts responsible accidents injuries lost
  stolen items refunds use youre cleanup visa mastercard ebt wic serving proudly satisfaction guaranteed posted suite
  upstairs downstairs vaping pedestrian pedestrians tenant tenants taxi reception electric sewer sanitary utility
  utilities telephone fiber optic buried underground voltage meter meters waste disposal sanitation recycling recycle
  trash garbage refuse hauling dumpster dumpsters compost cans bottles paper

  se vende renta abierto cerrado panaderia carniceria farmacia restaurante www com net org
""".split())  # fmt: skip
# Nor by one of these. But where two places share a sign, they may be the whole name of one: PIZZA INN in KESTREL PLAZA.
_TRADES = frozenset("""
  shop shops store stores restaurant restaurants supermarket grocery groceries deli delicatessen bakery bagel bagels
  donut donuts doughnut doughnuts pizza pizzeria pasta grill grille bbq barbecue burgers taco tacos burritos taqueria
  sushi ramen noodle noodles pho wings steaks steakhouse seafood sandwich sandwiches subs gyros kabob kabobs salads
  soups breakfast brunch lunch dinner dinners catering eatery buffet diner cafe bistro pub tavern bar brewery brewing
  taproom lounge cocktails beer beers wines liquor liquors spirits cigars tobacco vape vapes yogurt gelato dessert
  desserts cakes cupcakes pastries sweets chocolates smoothies snacks drinks beverages cuisine thai chinese mexican
  italian japanese korean vietnamese mediterranean halal chicken ribs meats eggs produce fruit vegetables clothing
  apparel shoes boutique jewelry jewelers antiques gifts gift florist florists toys books bookstore furniture
  outfitters souvenirs consignment signs mens womens ladies kids boys girls mattress mattresses bedding appliance
  appliances electronics computers computer wireless phones hardware lumber tools paint flooring carpet carpets tile
  cabinets countertops windows fencing roofing siding gutters insulation masonry concrete paving plumbing plumber
  plumbers heating cooling hvac conditioning electrical electrician electricians painting painters landscaping
  irrigation construction contractor contractors contracting remodeling renovations restoration excavating welding
  locksmith pest exterminators handyman repair repairs installation maintenance inspection inspections supply supplies
  equipment motors tire tires brakes brake mufflers transmission transmissions collision towing alignment lube fuel
  gasoline diesel propane batteries parts motor motorcycles bicycles trailers cars truck trucks vehicle vehicles rv
  salon salons spa nails nail hair haircuts barbershop barbers beauty massage tanning tattoo tattoos skincare laundry
  laundromat cleaners cleaning alterations printing copies shipping photography storage moving movers insurance
  accounting bookkeeping tax taxes income mortgage mortgages financial finance investments loan loans banking legal
  injury accident lawyer lawyers attorney attorneys notary consulting agency advertising staffing tours tickets
  fitness gym yoga pilates karate shoe tailor tailors cinema cinemas bowling atm lotto lottery solar pharmacy drugs
  drugstore clinic clinics medical medicine dental dentist dentists dentistry dentures orthodontics orthodontist
  pediatrics pediatric chiropractic chiropractor optical optometry optometrist eyecare eyewear physician physicians
  doctor doctors surgeon surgeons surgery radiology dermatology cardiology orthopedics podiatry psychology counseling
  therapy rehabilitation healthcare acupuncture veterinary veterinarian vet grooming boarding kennels pet pets hotel
  motel inn campground
""".split())  # fmt: skip
_PLAIN = _NOTICES | _TRADES

# The words in these phrases are names as well: LAKE CITY, JANE FLOWERS, SWEET WATER, THE POST. They say what a place is
# only in phrases like these. # is a name of its own, a / stands between words of which one is enough, and a word with
# a ? may be missing. First what a place with that name is:
_KINDS = """
  # plaza/mall/square/market/marketplace/village/estates/commons/terrace/gardens/station/crossing/center/centre/club/
    bank/campus/hospital/college/university/library/school/schools/academy/museum/theater/theatre/gallery/airport/
    marina/resort/county/township/city/town/community/family/team/senior/coffee/burger/candy/gas/kitchen/travel/pawn/
    security/alarm/garage/pools/studio/studios/suites/brothers/bros, # and sons/son/daughters/brothers/bros/partners/
    family, # street/st/avenue/ave/av/road/rd/boulevard/blvd/highway/hwy/parkway/pkwy/ln/ct/pl/cir/ter/trl,
  # town/village/city center/centre/plaza, # town square, # square/plaza mall, # county fair/fairgrounds/line,
  # coffee/guest/wash/steak/pancake/ale/tea house, # rock/corner/country/general store/shop/market, # bell tower,
  # state/county/community/memorial/regional/sports/nature/softball/baseball/rv/mobile/water home? park,
  # state university, # county/state/regional/community/memorial/general/childrens/public hospital/library/airport/
    theater/theatre/museum, # county? community/technical/junior college, # historic district, # memorial/municipal/
    public/regional/parish/community/county/city/town/village playground/pool/hall/library/gardens/bridge/stadium/
    field/court/light/golf/beach, # memorial, veterans memorial, branch library, # recreation,
  # nature trail/center/area, campus police/security/map/bookstore, # county/city/town/village? community/public/
    senior/junior/middle? high/middle/elementary/primary/public school/schools, # county/city/town/village? christian/
    bible/community/senior/recreation/civic/youth/cultural/justice center/centre, # country/golf/yacht/tennis/swim/
    racquet/garden/beach/lake/athletic/health/fitness/sports club, # golf and country club,
  # swim and tennis/racquet club, # golf course/links, # savings/state/national bank, # bank and trust, club #,
  # university/college/hospital/church/school/campus north/south/east/west campus/entrance/lot/parking,
  # community? christian/bible/community/memorial/united/parish/family church/chapel/fellowship/school/academy,
  # high/middle, # vision/wellness/solutions/systems/wholesale, # tabernacle/cathedral/fellowship,
  # church/chapel and school, saint/st/sts/saints #, our lady of the? #, city/town/village/county/state/bank/church/
    university/college/port/borough/township of the/st/saint/mount/mt/new/lake/fort/ft/north/south/east/west? #,
  elect/reelect/vote/# judge, # tea room/shop/company, # water/cable
"""  # fmt: skip
# So are these, but not on a shop or in a yard, where JANE PARK may be somebody, and not after PASTOR JANE.
_SURNAMES = "park parks lake beach church chapel temple parish house homes pool creek bridge farm power".split()
_AT_A_GATE = f"""
  # {"/".join(_SURNAMES)}/trail/preserve, # park and pool/recreation/playground, # park community garden,
  # lake/beach/park/creek community/state/county/elementary/middle/high/junior? church/chapel/school/estates/park/club,
  # city/town/village park, # medical? center/campus north/south/east/west,
  north/south/east/west/lake/upper/lower/new/old/mount/mt/fort/ft/camp #
"""
# What signs announce:
_TALK = """
  county/city/town/village/state/township/school/district/municipal council/board/commission/commissioner/
    commissioners/sheriff/clerk/treasurer/attorney/auditor/assessor/coroner/supervisor/supervisors/department/dept/
    authority/office/offices/schools/police/library/government/manager/mayor/services/district/superintendent/judge/
    hall, public/fire/police/highway/water/health/parks/housing board/commission/department/dept/authority/office/
    district/works/safety/schools/library/notice/restrooms/utilities/services, state senate/senator/representative/
    assembly, for/# state house, # city/town/village/county limits, state/county/city/town/school law/ordinance/
    inspection/inspections/property/employees/vehicles, us house/mail, county/district/circuit/probate/family/
    superior/municipal court? judge/clerk, for judge, attorney general, court house, university board,
  board of education/directors/trustees/health/supervisors, animal shelter/control/hospital/rescue,
  fire hydrant/lane/station/chief, paid for by, friends of #, early voting, re elect, adopt a highway,

  first baptist/methodist/presbyterian/lutheran/christian? church, united methodist church, reformed church,
  first united methodist church, baptist/lutheran/methodist/presbyterian/episcopal/catholic/pentecostal church/chapel/
    school/academy, free will baptist, church of christ/god, church of god in christ, assembly of god,
  community/christian church of #, seventh day adventist church?, church? of? jesus christ of latter day saints,
  united church of christ, for? church only, church office/parking/services/nursery/school, church and school,
  sunday school, bible study, vacation bible school, home and school association, our/your church/school/schools/
    community/park/pool/library/neighborhood/home/family/veterans/troops/patients/kids, your/our new/local/
    neighborhood/hometown home?, shop/buy local, neighborhood watch, # welcomes you/all?, all/everyone/visitors/
    guests/ins/pets/dogs/patients/children/seniors/families/you are/is? welcome, welcome #,
  welcome all/home/center/back/to/new, come home/worship/join/in/on/see/visit, walk ins, walk in clinic?, thank you,
  we are? open/hiring/closed/accept/buy/sell/deliver/repair/install/service/speak/have/now/call/do/ship/fix/cater/
    offer/support/finance/rent, all visitors/guests/vehicles/deliveries/items/sales/persons/trespassers/residents/
    employees, all day/year, at all times, every day/sunday/monday/tuesday/wednesday/thursday/friday/saturday/week/
    weekend, ask about, open/call/visit/apply/register/enroll/join/here/lease today, today only, this property/area/
    building/store/space/weekend/sunday/saturday, one/two/three/four/studio and? one/two/three/four? bedroom/bedrooms/
    bed/bath/baths, do not, happy birthday/holidays/anniversary/graduation, merry christmas, support/save our/your/#,
  home of, proud #, proud parent/parents/of/to/supporter/sponsor/member, back to school, honor student/roll/students,
  sponsored by,

  new patients/homes/apartments/townhomes/condos/construction/listing/location/price/management/students/members/
    hours/owners/menu/arrivals/ownership/residents, now accepting, accepting new, coming soon, grand opening,
  under contract/construction, under new management, help wanted, going out of business,
  same day service/appointments/delivery, while you wait, price/prices reduced, low/best/great prices/rates,
  private/gated community, move in ready/today/specials/special, pet friendly, model home/homes, open house,
  real estate, luxury apartments/homes/condos/townhomes/condominiums/living/rentals, single family homes,
  home sweet home, corner lot, yard/garage/estate/moving/bake/tag/rummage sale/sales, homes from/by/starting,
  bed/bedroom/bedrooms/beds and? bath, bank owned, house/home/homes/room/rooms/space/land/unit/units/lot/
    building for? sale/rent/lease/sold, club house, mobile home/homes park?, sun closed/open/only, to go,
  free wifi/parking/estimates/estimate/consultation/consultations/delivery/quotes/quote/inspection/inspections/
    admission/coffee/air/refills/shipping/pickup/checking/classes/trial/exams, no appointment necessary/needed,
  open to the public, open late/year round?, pick up, order online/here, no hunting,
  residential/commercial and? commercial/residential, commercial/retail/residential property/space/vehicles/lease/
    realty/services, television/buried/underground/optic cable, water sewer/meter/heaters/treatment/softeners/shutoff/
    damage/main, high voltage, storm drain, senior/assisted/independent/student living/housing/community community?,
  senior discounts/citizens/pastor/apartments, student union, cash only, family/general/childrens dentistry,
  family medicine/practice, dental office/offices, eye care, attorney/attorneys at law, law office/offices,
  tax service/services,

  high/middle/elementary/primary/charter/grade/driving/nursery/junior/senior high? school/schools, school zone/bus/
    hours/days/entrance/crossing/grounds/senior/student/students/band/choir/orchestra/play/fair/carnival,
  swim/dance/golf/tennis/debate team, soccer/baseball/softball/football/athletic/sports/ball/playing field/fields/
    complex, bank/credit card/cards, book/craft/job/health/art/science fair, little league, visitor/visitors/
    recreation/recycling/service/shopping/business/office/community/student/senior/welcome/conference/convention/
    health/learning center/centre, community pool/garden/room/association/events, picnic shelter, transfer station,
  early learning center?, register of deeds, community/rest/meeting room, guest parking, parking garage/lot,
  post office, next door/exit/right/left, turn left/right, main office/entrance/lobby/branch/campus, front/side/rear/
    back/north/south/east/west/service entrance/door/parking/lot, parking in rear/back/front, first/second/third/
    ground/upper/lower floor/level, dog park, park hours/rules/closes/closed/open/opens/office/here/entrance/
    maintenance/ranger/only, parks and? recreation/department, in the? park, pool hours/rules/closed/open/service/
    area/members/table/tables, swimming pool/pools/beach, beach access/parking/rules,
  trail map/closed/rules/hours/parking, hiking/nature/bike/walking trail/trails, nature preserve/center,
  boat ramp/launch/dock/docks, gate/gates close/closes/closed/open/opens/code/locked,
  close/lock/shut/keep the? gate/gates, dawn/sunrise/dusk/sunset to/until/till dusk/sunset/dawn/sunrise,
  at/after/until/before/till dusk/dark/sunset/dawn/sunrise, no stopping/standing, parking/stopping/standing/call/open/
    any anytime, any time, wet floor/paint, beware of? the? dog/dogs, ring the? bell/doorbell, please knock/ring,
  happy new year, happy halloween/easter, just married, good luck, best wishes, get well soon, come back soon,
  handicap/reserved parking, reserved for, clearance sale, leave packages/deliveries, dogs and cats,
  wheelchair accessible, crime watch, push/press button, bus/rest stop, thru/local/truck traffic, dead end,
  part/full time, at your own risk, will be, drug free school? zone?, polling place/location,
  drive carefully/safely/slowly, off/on the? grass, smile youre/you are? on camera, pick/clean up after your,
  do not feed the? ducks/geese/birds/wildlife, do not swim/dive/touch/climb/block/disturb,
  no glass containers/bottles?, tow away zone?, speed limit, slow down, slow children, children at? play/playing,
  no outlet/entry/overnight, call before you dig, do not dig, coming to, keep out/off/right/left/clean/closed/quiet/
    clear/our/the/dogs/pets/door/doors/area/driveway/children, at/in/by/to/from/around/on the door/office/back/rear/
    left/right/corner/front/hour/day/week/month/year/side/gate/desk/window/counter, of the year/month/week/day
"""  # fmt: skip
# What shops sell and do. Like the trades, these can be the name of a second place.
_WARES = """
  new and? used, used cars/trucks/books/tires/furniture, buy sell trade/pawn, full/self service/serve/storage,
  service station, funeral/nursing home/homes, funeral home? and? chapel, house cleaning/washing/painting/calls,
  home and garden/auto/life, home care/center/improvement/improvements/loans/loan/health/healthcare/security/repair/
    repairs/cooking/furniture/furnishings/decor/services/delivery/office/builders/design/remodeling/heating/
    inspections/inspection/warranty/theater, lawn and garden, lawn care/service/mowing/maintenance/sprinklers,
  garden center/supply, flower shop, fresh? flowers and gifts, tree service/services/care/removal/trimming/farm/
    nursery, auto and? home, home auto life?, life insurance, auto home life? business?, health/home/life/auto/
    business/renters and? life/auto/home/business? insurance, fresh cut? flowers, barber shop/shops, hair/nail/dance/
    yoga/fitness/photography/tattoo/art/music/pilates/recording/karate/tanning/dental studio/studios, dance/music/art/
    karate/gymnastics/swim/driving/cooking/piano/guitar/golf/tennis/riding academy/school/lessons/classes/center/
    company/camp, art/arts gallery/supplies/center/festival, arts and crafts, live music, coffee and? tea/donuts/
    bagels/pastries/more/shop/bar/roasters/company/co, bubble tea, ice cream, frozen yogurt/custard/food,
  juice/sports/wine/oyster/salad/snack bar, wine and? spirits/liquors/liquor/cheese/beer/shop/cellar, beer and? wine,
  fine wine/wines/dining/jewelry/foods/art, fish and chips, fried chicken, organic produce/food/foods, hot dogs/pizza/
    food/coffee/wings/tubs/yoga/sandwiches/ashes, ice? cold beer/drinks/cuts, cold? beer/bait/drinks/snacks and? ice,
  ice and? beer/bait/drinks, all you can eat, dine/eat in, carry/take out, fresh bread/baked/seafood/produce/fish/
    meat/meats/coffee/food/fruit/eggs/daily/pasta, happy hour, lunch/dinner/daily/breakfast/weekly/drink special/
    specials, drive thru/through/up/in, cash advance/loans, check/checks cashing/cashed, title/payday loans,
  money orders/transfer, credit union/cards/card/repair, hotel/inn/motel and? suites, thai/chinese/mexican/italian/
    indian/korean kitchen, burger/candy bar/shop/store/house, pest control, windows and doors, doors and windows,
  childrens dentistry/clothing/books, hunting and? fishing/supplies, wholesale and? retail,
  certified public accountant, certified pre owned, health and wellness, body shop, auto body/glass/detailing/care/
    center/sales, glass repair, car wash, oil change/changes, notary public, car/health/child/day/urgent/eye/skin/
    foot/dental/patient/senior/home/memory/hospice/wound/primary/vision care center/centre/clinic?, family dentistry/
    dental/medicine/practice/restaurant/owned/law/doctor care/center?, general dentistry/contractor/contractors/
    contracting/surgery/practice, gas station/meter/line/company/pumps, gas and, natural gas,
  air conditioning/compressor, power equipment/washing/tools/company, light and power, law office/offices/firm/group/
    enforcement/school/center, at law, travel agency/center, security system/systems/cameras/deposit/services/guard,
  thrift/pawn/smoke/surf/bike/ski/pro/bait/sub/gift shop/shops/store, dollar/feed/pet store/stores, bait and tackle,
  party/office/pool/beauty/art/farm supplies/supply/store, feed and seed, farm stand/market/equipment/eggs,
  farm fresh eggs/produce/milk, farmers/meat/fish/flea/food/super market, food bank/pantry/mart/court/truck/trucks,
  deli/gas/liquor/bakery/meat/produce/grocery/cafe/grill and market, inn/restaurant/resort/lodge/motel/hotel/
    grill and marina, clinic and hospital, pet hospital/center, day spa/camp/school, summer camp,
  dry clean/cleaning/cleaners, wash dry fold, wash and fold, coin laundry, hearing aids/center, indian restaurant/
    cuisine/food/grocery/groceries, movie theater/theatre, golf carts/cart/course, medical/dental/office/professional/
    business building/plaza/park/arts, garage door/doors, one stop shop/shopping, medical/dental/fitness/wellness/
    surgery/rehabilitation/rental/laundry/tire/garden/vision/distribution/call/eye/collision/auto/carpet/appliance/
    furniture/mattress/skin/beauty/imaging/pain/birth/therapy center/centre, laundry/party/locker room,
  rv/office/industrial park, boat rentals/rental/storage/sales/slips, truck stop
"""  # fmt: skip


def _phrases(text: str) -> frozenset[tuple[str, ...]]:
    """Every wording of these phrases, word by word."""
    out: set[tuple[str, ...]] = set()
    for phrase in re.sub(r"/\s+", "/", text).split(","):
        choices = [[*w.rstrip("?").split("/"), *([""] if w.endswith("?") else [])] for w in phrase.split()]
        out.update(tuple(filter(None, p)) for p in product(*choices))
    return frozenset(out)


_SAID_ANYWHERE = _phrases(_TALK)
_SHOPS = _SAID_ANYWHERE | _phrases(_KINDS) | _phrases(_WARES)
_GATES = _SHOPS | _phrases(_AT_A_GATE)
_SOMETIMES = {w for phrase in _GATES for w in phrase} - _PLAIN - {"#"}
_LONGEST = max(map(len, _GATES))
# On a shop and in a yard these are somebody behind a name, whatever is announced after them: JANE PARK OPEN HOUSE.
_BEHIND_JANE = {*_SURNAMES, *"best cash close early gate gates good land low post price storm".split()}
_BEHIND_JANE |= {"north", "south", "east", "west"}
_DOCTORS = frozenset("dr doctor doctors clinic medical medicine physician physicians surgeon surgery".split())

# Behind a name and one more word, these make that word a part of it: KESTREL PARK CITY.
_TOWNS = frozenset("city park village station college beach lake town university".split())
_BETWEEN = frozenset("a an and at by for from in of on or the to with".split())
_UTILITIES = frozenset("electric water power light gas waste sewer telephone service public disposal industries".split())
_WHOSE = frozenset(
    "childrens mens womens kids ladies girls boys teachers students farmers veterans owners doctors patients members "
    "visitors employees years its".split()
)


def _one_of(words: str) -> str:
    return "(?:" + "|".join(words.split()) + ")"


_DEGREE = _one_of("dds dmd md dvm od esq cpa phd")
_JOB = _one_of("insurance agency attorneys? lawyers? law realtors? realty funeral team")
_TITLE = _one_of(
    "drs (?<!#.)dr dr(?=.#) pastors? rev reverend father brother sister coach principal mr mrs ms minister"
)
_HONOR = _one_of(
    "mayor sheriff judge commissioner senator governor supervisor superintendent treasurer clerk auditor president "
    "chief member manager vote elect reelect congratulations congrats birthday thank.you"
)
_FOLLOWS = _one_of(
    "and or for of at in on with the is will are am pm from by family dental dentistry dentist medical medicine "
    "clinic optometry optometrist orthodontics orthodontist chiropractic chiropractor pediatrics veterinary "
    "veterinarian surgery surgeon physician dermatology podiatry psychology counseling therapy dds dmd md dvm od "
    "esq cpa phd law attorneys? welcomes? senior associate youth pastors? sundays? schools? county city state "
    "district town village re elect reelect republican democrat judge sheriff mayor commissioner congress senate "
    "governor paid vote now open accepting new your our you we baptist lutheran methodist presbyterian episcopal "
    "catholic pentecostal christian worship"
)
_NOBODY = _one_of(  # KESTREL COUNTY SHERIFF
    "county city town village state township district municipal circuit probate family superior court school "
    "public tax republican democrat candidate for of your our"
)
_OFFICE = (
    r"(?:(?:for )?(?:sheriff|mayor|congress|senate|senator|governor|judge|treasurer|clerk|commissioner|trustee|auditor|"
    r"assessor|coroner|supervisor|superintendent|register|\w+ council|school board|(?:county|district) attorney|"
    r"(?:county|city|town|village|state) (?:commission|board|house|senate|representative)|republican|democrat)|for "
    r"(?:council|state|county|city|town|school|president|us|district|board|house|tax|property|family|circuit|public))\b"
)
_NO_JOB = _one_of(
    "family tax auto home life health rental travel staffing advertising group company property properties and "
    "sons son associates partners daughters brothers co legal injury accident business commercial residential "
    "general estate state county city insurance title realty dental"
)
_HOUSE = _one_of("plaza mall square center centre commons crossing marketplace village properties management")
_ROAD = "(?:st|ave|av|rd|ln|dr|ct|pl|cir|ter|blvd|hwy|pkwy|street|avenue|road|boulevard|highway|parkway)"
_COUNTED = _one_of(
    "pho motel hotel inn cafe bar tavern pub grill salon pizza diner bistro brewery fitness gym club studio exit "
    "station district school post lodge local hwy highway"
)
_SOMEBODY = [
    re.compile(rf"(?<!\S)(?:{p})(?!\S)")
    for p in (
        rf"(?:{_TITLE}|{_HONOR}(?=(?: (?:and|[a-z]))* #))(?: (?:{_TITLE}|and|#|[a-z])){{0,6}} "
        rf"(?!(?:{_FOLLOWS}|drs?|mrs?|ms|[a-z])(?!\S)|(?:{_TITLE} )+#)([a-z]+)",  # PASTOR JANE M PARK, DR DAILY
        rf"# (?:[a-z] )?(?!{_NOBODY}\b)([a-z]+)(?= {_OFFICE})",  # JANE BANK FOR SHERIFF
        rf"# (?:and |[a-z] )?(?!(?:{_NO_JOB}|{_DEGREE})\b)([a-z]+)(?= {_JOB}(?!\S))",  # JANE FRIDAY REALTY
        rf"(?!{_DEGREE}\b)([a-z]+)(?= {_DEGREE}(?!\S))",  # JANE M SWEET CPA
        r"(?!(?:a|the) |(?:to|at|of|for|and|in|by|from|catholic|church|parish|school) st #)"
        rf"([a-z]+) (?!dr (?:[a-z] )?#){_ROAD}(?! (?:department|dept))",  # NURSERY RD, K ST, but not AT ST MARY
        rf"{_COUNTED} (?:no )?(\d\d?)",  # PHO 88, EXIT 12
        r"(?:^|(?<=of )|(?<=by ))([a-z]+) and #",  # GRILL AND HOLLOWAY PLUMBING
        r"(?!(?:first|second|united|the|our|a|of|to|will|community|memorial|and|at|worship)\b)([a-z]+) "
        r"(?:baptist|lutheran|methodist|presbyterian|christian|catholic|pentecostal) "
        r"(?:church|chapel)",  # MIDNIGHT BAPTIST CHURCH
    )
]
_DAY = "(?:mon|tues?|wed|thu|thurs?|fri|sat|sun)"
_DAYS = re.compile(
    rf"\b(?:m (?:(?:to|thru|through) )?(?:f|th|fri|sat|sun)|{_DAY}(?: (?:(?:to|thru|through|and) )?{_DAY})+)\b"
)
_NUMBER = re.compile(r"\d+[a-z]?|\d{1,2}(?:am|pm|mins?|hrs?|mph|kph|kmh|km|ft)")
_DOTTED = re.compile(r"\b[a-z](?:\.[a-z])+\b\.?", re.IGNORECASE)  # 9 A.M., D.D.S.


def _said(text: str) -> list[str]:
    def whole(m: re.Match) -> str:
        word = m[0].replace(".", "")
        return f"{word} " if word.lower() in _PLAIN else m[0]  # not the T.J. of T.J.HOLLOWAY

    text = _DOTTED.sub(whole, text.replace("&", " and "))
    return _DAYS.sub(" ", without_times(text)).split()


def own_names(text: str) -> list[str]:
    """The words that can only be a name: HOLLOWAY of HOLLOWAY BAKERY OPEN SUNDAYS, and HARVEST of HARVEST CAFE."""
    said = _said(text)
    known = lambda w: w in _PLAIN or w in _SOMETIMES or len(w) == 1 or _NUMBER.fullmatch(w)  # noqa: E731
    own = {w for w in said if not known(w)}
    whose = re.findall(r"\b[^\W\d_]+['’‘`]s\b", text, re.IGNORECASE)
    own.update({fold(w) for w in whose} - _WHOSE)  # BARBER'S HARDWARE
    a_too = re.search(r"(?<!\S)a (?:and )?[a-z1](?!\S)", " ".join(said))  # A & J, A-1
    letters = [w for w in said if len(w) == 1 and w.isalpha() and (w != "a" or a_too)]
    if len(letters) == 1 and not a_too:  # SALON M, but not UNIT B
        beside = {w for a, w, b in zip(["", *said], said, [*said[1:], ""]) if {a, b} & _TRADES}
        letters = [w for w in letters if w in beside and w != "s"]
    own.update(letters)  # H-E-B
    states = "co|ct|in|ms|or" if _DOCTORS & set(said) else "co|ct|in|md|ms|or"
    state = re.search(rf"(?<!\S)(\S+) ({states})(?: \d+)*$", " ".join(said))
    if state and state[1] in own:
        own.add(state[2])  # HOLLOWAY OR 97201
    return [w for w in said if w in own]


def loose_words(text: str, kind: str) -> set[str]:
    """The everyday words that may be a name where they stand: LAKE of KESTREL PHARMACY LAKE CITY, but not PARK of
    KESTREL PARK. ``kind``: on a shop's sign and in a yard it is one, too, because there PARK is more often a surname."""
    own = set(own_names(text))
    said = ["#" if w in own else w for w in _said(text)]
    line = " ".join(said)
    phrases = _SHOPS if kind in ("business_name", "yard_sign") else _GATES
    loose = {m[1] for p in _SOMEBODY for m in p.finditer(line)}

    # A sign with two names on it can say what a second place is called. So it can behind a PLAZA, and in front of a
    # name that it doesn't lead to, as CAFE OF does.
    names = re.findall(r"#(?: (?:(?:and|the|of|[a-z]) )*#)*", line)
    first = said.index("#") if names else len(said)
    named = set(range(first, first + len(names[0].split()))) if names else set()
    front = said[:first]
    while front and re.fullmatch(f"the|new|saint|st|mount|mt|lake|fort|ft|and|{_TITLE}|{_HONOR}", front[-1]):
        front.pop()
    leads = len(front) < 2 or front[-1] in _BETWEEN - {"at"}  # THE TILE SHOP AT KESTREL PLAZA
    house = re.search(rf"# (?:(?:shopping|town|travel|retail) )?{_HOUSE}(?!\S)", line)
    house = line[: house.end()].count(" ") if house else len(said)
    strict = lambda i: len(names) > 1 or i > house or (i < first and not leads)  # noqa: E731
    trades = _TRADES | (_UTILITIES if kind in ("utility_tag", "bin_hauler") else set())
    explained: set[int] = set()

    def explain(i: int) -> None:
        may_say = _SAID_ANYWHERE if strict(i) and i not in named else phrases
        jane = phrases is _SHOPS and i > 0 and said[i - 1] == "#" and said[i] in _BEHIND_JANE
        for j in range(i + 1, min(i + _LONGEST, len(said)) + 1):
            phrase = tuple(said[i:j])
            if phrase in may_say and not (jane and phrase in _SAID_ANYWHERE):
                then, last = [*said[j : j + 2], "", ""][:2]
                part = re.fullmatch(_JOB, then) or then == "family" or (then in _TOWNS and last not in ("of", "for"))
                if not (part and said[i] == "#" and j == i + 2):
                    explained.update(range(i, j))

    for i in range(len(said)):
        explain(i)
    loose |= {w for i, w in enumerate(said) if w in trades and strict(i) and i not in explained}
    for i, w in enumerate(said):
        if w == "the" and i not in explained:  # THE TILE SHOP, THE DINER KESTREL PLAZA
            run = list(takewhile(lambda x: x != "#" and x not in _BETWEEN, said[i + 1 : i + 5]))
            then = i + 1 + len(run)
            if not re.match(r"(?:of|on|in|by) (?:#|the)(?!\S)", " ".join(said[then : then + 2])):
                loose.update(run)
        if w in _SOMETIMES and i not in explained:
            loose.add(w)
            said[i] = "#"  # with a name in front of it, the next word may well say what the place is: LAKE CITY
            named.add(i)
            for start in range(max(0, i - _LONGEST + 1), i + 1):
                explain(start)
    return loose
