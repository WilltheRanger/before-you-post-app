"""Never pay Google twice for the same question while we try the server out on made-up photos.

Working on the fix means running the same photo again and again, and most of what is asked stays the same: the looks,
the plan, every edit that the change at hand doesn't touch. A ``Tape`` keeps each paid reply and gives it again, for
nothing, when the very same request comes back. What is new is asked and paid for, up to a budget.

    tape = Tape(budget_usd=1.00)
    check, fixer = tape.build(Settings(providers="live"))
    out = await fixer.run(porch(), **PLACE, compare=True)
    print(tape)  # 18 requests: 14 from the tape ($0.17 saved), 4 asked for $0.05

The replies are in ``out/replay``. Point ``BYP_REPLAY_DIR`` at a folder that others can reach as well, and nobody pays
for what somebody else has asked. To ask everything afresh, use an empty folder.

For made-up photos only. What it keeps is what the models said and painted, and we promise never to store that about
somebody's photo. So it lives with the scripts, which are not deployed, and no setting of the server's turns it on.
Not for the eval either: there the same question is asked three times to see whether the answers differ.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import random
import sys
from collections import Counter
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from byp.app import build_fixer, build_pipeline  # noqa: E402
from byp.config import Settings  # noqa: E402
from byp.limits import CallBudget  # noqa: E402
from byp.providers.base import Option  # noqa: E402
from byp.providers.editor import EST_COST_PER_SHEET_USD  # noqa: E402
from byp.providers.fake import FakeOsm  # noqa: E402
from byp.providers.gemini_flash import EST_COST_PER_CALL_USD  # noqa: E402
from byp.providers.planner import EST_COST_PER_PLAN_USD  # noqa: E402
from byp.providers.prices import decision_cost, lost_cost, price_of, reply_cost  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
PAID = (":generateContent", "/decisions")
PLACE = {"lat": 10.0, "lon": -140.3}  # in the open sea
# Names that dozens of states have. Every script asks about the same ones, so that they share each other's replies.
TOWNS = (
    "Franklin,Clinton,Greenville,Fairview,Madison,Georgetown,Salem,Ashland,Oxford,Milton,Newport,Clayton,Dayton,"
    "Lexington,Milford,Riverside,Cleveland,Dover,Hudson,Kingston,Marion,Winchester,Jackson,Burlington,Manchester,"
    "Centerville,Lebanon,Auburn,Bristol,Springfield"
).split(",")
STREETS = "Main,Park,Oak,Pine,Maple,Cedar,Elm,Walnut,Lake,Hill,Church,Spring,River,Mill,School,Center,North,South".split(",")


class QuietMap(FakeOsm):
    """Ordinary names for the towns and streets around a photo, and none of its signs among them. (Asked to choose
    between Town 0 and Town 49, a model may well like one for its name, and the photo then fails for nothing.)"""

    def __init__(self) -> None:
        super().__init__(set())

    async def nearby_towns(self, lat, lon, n, radius_m):
        return [Option(f"t{i:02d}", name, 0.0, 0.0) for i, name in enumerate(TOWNS[:n])], "t07"

    async def nearby_streets(self, lat, lon, n, radius_m):
        return [Option(f"s{i:02d}", f"{name} St", 0.0, 0.0) for i, name in enumerate(STREETS[:n])], "s07"


def porch() -> bytes:
    """The app's made-up porch, as large as a fixed photo goes back: one file for every script, so that they ask the
    same questions about it."""
    img = Image.open(HERE.parent / "web/src/assets/photos/porch.webp").convert("RGB")
    out = io.BytesIO()
    img.resize((round(img.width * 2048 / img.height), 2048), Image.LANCZOS).save(out, "JPEG", quality=95)
    return out.getvalue()


class Tape:
    def __init__(self, budget_usd: float, folder: Path | None = None) -> None:
        self.budget_usd = budget_usd
        self.folder = Path(folder or os.environ.get("BYP_REPLAY_DIR") or HERE / "out" / "replay")
        self.paid_usd = self.saved_usd = 0.0
        self.asked = self.replayed = 0
        self.used_up = False  # a request wasn't sent, because it could have cost more than was left
        self.turned_down: Counter[int] = Counter()  # HTTP errors from Google, which cost nothing
        self.pictures = 0  # asked of the image model since the last ``start_over``, paid for now or before
        self._times: Counter[str] = Counter()  # replies given to each question since the last ``start_over``
        self._names, self._order = random.Random(0), random.Random(0)

    def build(self, settings: Settings, calls: CallBudget | None = None, osm=None):
        """The server's own check and fix, on a map of made-up places (``QuietMap``) or on ``osm``. Every fix starts
        the tape over. Before a check on its own, call ``start_over``."""
        calls = calls or CallBudget(sys.maxsize)  # the budget is the limit here, not the server's calls a day
        with self.listening():
            check = build_pipeline(settings, calls, rng=self._order)
            fixer = build_fixer(settings, check, calls, rng=self._names)
        check.osm = osm or QuietMap()
        run = fixer.run

        async def from_the_start(*args, **kwargs):
            self.start_over()
            return await run(*args, **kwargs)

        fixer.run = from_the_start
        return check, fixer

    def start_over(self) -> None:
        """Another photo, or the same one again. A question that comes up twice in one fix has two replies on the
        tape, and now the first one is next. Chance falls the way it did before, so the made-up names are the same."""
        self._times.clear()
        self.pictures = 0
        self._names.seed(0)
        self._order.seed(0)

    @contextmanager
    def listening(self) -> Iterator[None]:
        """Every client made inside asks the tape first."""
        tape, real = self, httpx.AsyncClient

        class Taped(real):
            async def send(self, request: httpx.Request, **kwargs) -> httpx.Response:
                return await tape._reply(request, lambda: super(Taped, self).send(request, **kwargs))

        httpx.AsyncClient = Taped
        try:
            yield
        finally:
            httpx.AsyncClient = real

    async def _reply(self, request: httpx.Request, online: Callable[[], Awaitable[httpx.Response]]) -> httpx.Response:
        if not request.url.path.endswith(PAID):
            return await online()  # the map
        model = _model(request)
        self.pictures += _paints(model)
        question = hashlib.sha256(request.url.path.encode() + b"\n" + request.content).hexdigest()[:40]
        kept = self._next(question)
        if kept.exists():
            data = kept.read_bytes()
            self._times[question] += 1
            self.replayed += 1
            self.saved_usd += _price(model, json.loads(data))
            return httpx.Response(200, content=data, headers={"content-type": "application/json"}, request=request)
        most = _at_most(model)
        if self.paid_usd + most > self.budget_usd:
            self.used_up = True
            return httpx.Response(402, json={"error": {"message": "this test's budget is used up"}}, request=request)
        self.asked += 1
        self.paid_usd += most
        cost = most  # also if nobody waits for the answer any more: Google may still finish it
        try:
            resp = await online()
            await resp.aread()
            if resp.status_code == 200:
                cost = _price(model, resp.json())
                _keep(self._next(question), resp.content)  # the same question may have been answered meanwhile
                self._times[question] += 1
            else:
                cost = 0.0
                self.turned_down[resp.status_code] += 1
            return resp
        except httpx.TransportError as exc:
            cost = lost_cost(exc, most)
            raise
        finally:
            self.paid_usd += cost - most

    def _next(self, question: str) -> Path:
        return self.folder / f"{question}-{self._times[question]}.json"

    def __str__(self) -> str:
        said = f"{self.asked + self.replayed} requests: {self.replayed} from the tape (${self.saved_usd:.2f} saved), "
        said += f"{self.asked} asked for ${self.paid_usd:.2f}"
        for status, n in self.turned_down.items():
            said += f". Google turned {n} down with HTTP {status}"
        return said + (f". Stopped at the ${self.budget_usd:.2f} budget" if self.used_up else "")


def _model(request: httpx.Request) -> str:
    name = request.url.path.rsplit("/", 1)[-1]
    return json.loads(request.content)["model"] if name == "decisions" else name.partition(":")[0]


def _paints(model: str) -> bool:
    price = price_of(model)
    return bool(price and price.image_out)


def _at_most(model: str) -> float:
    price = price_of(model)
    if _paints(model):
        return EST_COST_PER_SHEET_USD
    return EST_COST_PER_CALL_USD if price is None or price.text_out else EST_COST_PER_PLAN_USD


def _price(model: str, reply: dict) -> float:
    if "usageMetadata" in reply:
        return reply_cost(model, reply["usageMetadata"], unknown=_at_most(model))
    return decision_cost(model, reply, unknown=_at_most(model))


def _keep(file: Path, data: bytes) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    half = file.with_suffix(f".{os.getpid()}")
    half.write_bytes(data)
    os.replace(half, file)  # a script that is stopped halfway leaves no half a reply behind
