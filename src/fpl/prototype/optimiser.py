"""Exact next-gameweek squad, transfer and lineup optimisation with PuLP/CBC.

The prototype changes the owner's *proposed* squad only. It never mutates the
production :class:`~fpl.domain.team.FPLTeam` aggregate and never performs a
write against the official FPL API.

The model maximises predicted starting-XI points plus the captain bonus, minus
four points for every transfer beyond the available free transfers. Bench
points are not included; chips are recommended separately and are never
optimised here.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from math import isfinite
from typing import Any

POSITIONS: tuple[str, ...] = ("GK", "DEF", "MID", "FWD")


class OptimisationError(Exception):
    """Base class for prototype optimisation failures."""


class InvalidOptimisationInput(OptimisationError):
    """Raised when a player, request or rule value is malformed."""


class InfeasiblePlan(OptimisationError):
    """Raised when no legal plan satisfies the supplied constraints."""


class OptimiserUnavailable(OptimisationError):
    """Raised when PuLP or its bundled CBC solver is unavailable."""


@dataclass(frozen=True)
class PrototypeRules:
    """The rule values the prototype optimiser needs.

    Defaults reproduce the reviewed 2026/27 season rules. The CLI loads the
    authoritative values from the packaged season supplement.
    """

    squad_size: int = 15
    goalkeepers: int = 2
    defenders: int = 5
    midfielders: int = 5
    forwards: int = 3
    max_per_club: int = 3

    starters: int = 11
    defender_min: int = 3
    defender_max: int = 5
    midfielder_min: int = 2
    midfielder_max: int = 5
    forward_min: int = 1
    forward_max: int = 3
    bench_size: int = 4

    hit_cost: int = 4
    max_transfers: int = 20

    def __post_init__(self) -> None:
        for name in (
            "squad_size",
            "goalkeepers",
            "defenders",
            "midfielders",
            "forwards",
            "max_per_club",
            "starters",
            "defender_min",
            "defender_max",
            "midfielder_min",
            "midfielder_max",
            "forward_min",
            "forward_max",
            "bench_size",
            "hit_cost",
            "max_transfers",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise InvalidOptimisationInput(f"{name} must be a non-negative int")
        if (
            self.goalkeepers + self.defenders + self.midfielders + self.forwards
            != self.squad_size
        ):
            raise InvalidOptimisationInput(
                "squad position counts must equal the squad size"
            )
        if self.starters + self.bench_size != self.squad_size:
            raise InvalidOptimisationInput(
                "starting XI and bench must equal the squad size"
            )
        if self.starters != 11:
            raise InvalidOptimisationInput("the prototype expects an 11-player XI")
        if not (self.defender_min <= self.defender_max):
            raise InvalidOptimisationInput("defender bounds are not ordered")
        if not (self.midfielder_min <= self.midfielder_max):
            raise InvalidOptimisationInput("midfielder bounds are not ordered")
        if not (self.forward_min <= self.forward_max):
            raise InvalidOptimisationInput("forward bounds are not ordered")


DEFAULT_RULES = PrototypeRules()


@dataclass(frozen=True)
class PlayerOption:
    """One selectable player with the prototype's predicted points."""

    player_id: int
    name: str
    position: str
    club: str
    price: Decimal
    predicted_points: float
    in_squad: bool = False
    selling_price: Decimal | None = None

    def __post_init__(self) -> None:
        if isinstance(self.player_id, bool) or not isinstance(self.player_id, int):
            raise InvalidOptimisationInput("player_id must be an integer")
        if self.player_id < 1:
            raise InvalidOptimisationInput("player_id must be positive")
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidOptimisationInput("player name must not be blank")
        if not isinstance(self.club, str) or not self.club.strip():
            raise InvalidOptimisationInput("player club must not be blank")
        if self.position not in POSITIONS:
            raise InvalidOptimisationInput(
                f"player position must be one of {POSITIONS}"
            )
        if not isinstance(self.price, Decimal):
            raise InvalidOptimisationInput("player price must be a Decimal")
        if not self.price.is_finite() or self.price <= 0:
            raise InvalidOptimisationInput("player price must be positive")
        if not isfinite(float(self.predicted_points)):
            raise InvalidOptimisationInput("predicted points must be finite")
        if not isinstance(self.in_squad, bool):
            raise InvalidOptimisationInput("in_squad must be a boolean")
        if self.selling_price is not None:
            if not isinstance(self.selling_price, Decimal):
                raise InvalidOptimisationInput("selling_price must be a Decimal")
            if not self.selling_price.is_finite() or self.selling_price < 0:
                raise InvalidOptimisationInput(
                    "selling_price must be a finite non-negative Decimal"
                )
        elif self.in_squad:
            object.__setattr__(self, "selling_price", self.price)

    @property
    def resolved_selling_price(self) -> Decimal:
        return self.selling_price if self.selling_price is not None else self.price


@dataclass(frozen=True)
class OptimisationRequest:
    """A complete next-gameweek optimisation request."""

    players: tuple[PlayerOption, ...]
    bank: Decimal
    free_transfers: int
    rules: PrototypeRules = DEFAULT_RULES
    max_transfers: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.rules, PrototypeRules):
            raise InvalidOptimisationInput("rules must be a PrototypeRules value")
        try:
            players = tuple(self.players)
        except TypeError as exc:
            raise InvalidOptimisationInput(
                "players must be an iterable of PlayerOption values"
            ) from exc
        if not players:
            raise InvalidOptimisationInput("optimisation requires players")
        seen: set[int] = set()
        for player in players:
            if not isinstance(player, PlayerOption):
                raise InvalidOptimisationInput(
                    "players must contain PlayerOption values"
                )
            if player.player_id in seen:
                raise InvalidOptimisationInput(
                    "the player universe contains a duplicate player id"
                )
            seen.add(player.player_id)
        if not isinstance(self.bank, Decimal):
            raise InvalidOptimisationInput("bank must be a Decimal")
        if not self.bank.is_finite() or self.bank < 0:
            raise InvalidOptimisationInput("bank must be a finite non-negative value")
        if (
            isinstance(self.free_transfers, bool)
            or not isinstance(self.free_transfers, int)
            or self.free_transfers < 0
        ):
            raise InvalidOptimisationInput(
                "free_transfers must be a non-negative integer"
            )
        if self.max_transfers is not None:
            if (
                isinstance(self.max_transfers, bool)
                or not isinstance(self.max_transfers, int)
                or self.max_transfers < 0
            ):
                raise InvalidOptimisationInput(
                    "max_transfers must be a non-negative integer"
                )
        object.__setattr__(self, "players", players)


@dataclass(frozen=True)
class Transfer:
    """One proposed sale and purchase."""

    out_player_id: int
    in_player_id: int
    out_name: str
    in_name: str


@dataclass(frozen=True)
class Plan:
    """A legal proposed squad, starting XI, captain and transfer list."""

    transfers: tuple[Transfer, ...]
    squad: tuple[PlayerOption, ...]
    starting_xi_ids: tuple[int, ...]
    bench_ids: tuple[int, ...]
    captain_id: int
    vice_captain_id: int
    formation: tuple[int, int, int]
    expected_points: float
    hits: int
    net_expected_points: float
    bank_after: Decimal

    @property
    def squad_ids(self) -> tuple[int, ...]:
        return tuple(player.player_id for player in self.squad)

    @property
    def transfer_count(self) -> int:
        return len(self.transfers)


def _import_pulp() -> Any:
    try:
        import pulp
    except ImportError as exc:
        raise OptimiserUnavailable(
            "PuLP is required for prototype optimisation"
        ) from exc
    return pulp


def _by_position(players: list[PlayerOption], position: str) -> list[PlayerOption]:
    return [player for player in players if player.position == position]


def _pair_transfers(
    sold: list[PlayerOption],
    bought: list[PlayerOption],
) -> tuple[Transfer, ...]:
    remaining_sold = sorted(sold, key=lambda player: player.predicted_points)
    remaining_bought = sorted(
        bought, key=lambda player: player.predicted_points, reverse=True
    )
    transfers: list[Transfer] = []
    for incoming in remaining_bought:
        match = next(
            (
                outgoing
                for outgoing in remaining_sold
                if outgoing.position == incoming.position
            ),
            None,
        )
        if match is None and remaining_sold:
            match = remaining_sold[0]
        if match is None:
            raise InfeasiblePlan("cannot pair every purchase with a sale")
        remaining_sold.remove(match)
        transfers.append(
            Transfer(
                out_player_id=match.player_id,
                in_player_id=incoming.player_id,
                out_name=match.name,
                in_name=incoming.name,
            )
        )
    return tuple(transfers)


def _solve(
    request: OptimisationRequest,
    *,
    initial: bool,
) -> Plan:
    pulp = _import_pulp()
    rules = request.rules
    players = list(request.players)
    squad_players = [player for player in players if player.in_squad]
    external_players = [player for player in players if not player.in_squad]
    if initial:
        if squad_players:
            raise InvalidOptimisationInput(
                "initial squad selection cannot start from an existing squad"
            )
    elif len(squad_players) != rules.squad_size:
        raise InvalidOptimisationInput(
            f"the current squad must contain exactly {rules.squad_size} players"
        )

    problem = pulp.LpProblem("fpl_prototype_plan", pulp.LpMaximize)
    choose = {
        player.player_id: pulp.LpVariable(f"x_{player.player_id}", cat=pulp.LpBinary)
        for player in players
    }
    start = {
        player.player_id: pulp.LpVariable(f"y_{player.player_id}", cat=pulp.LpBinary)
        for player in players
    }
    captain = {
        player.player_id: pulp.LpVariable(f"c_{player.player_id}", cat=pulp.LpBinary)
        for player in players
    }

    # Squad size and composition.
    problem += pulp.lpSum(choose.values()) == rules.squad_size
    for position, count in (
        ("GK", rules.goalkeepers),
        ("DEF", rules.defenders),
        ("MID", rules.midfielders),
        ("FWD", rules.forwards),
    ):
        problem += (
            pulp.lpSum(
                choose[player.player_id] for player in _by_position(players, position)
            )
            == count
        )

    clubs = {player.club for player in players}
    for club in clubs:
        problem += (
            pulp.lpSum(
                choose[player.player_id] for player in players if player.club == club
            )
            <= rules.max_per_club
        )

    # Budget. For an existing squad, selling prices fund purchases; for an
    # initial squad the whole budget is available.
    if initial:
        problem += pulp.lpSum(
            float(player.price) * choose[player.player_id] for player in players
        ) <= float(request.bank)
        transfer_count = None
        hits = None
    else:
        problem += pulp.lpSum(
            float(player.price) * choose[player.player_id]
            for player in external_players
        ) + pulp.lpSum(
            float(player.resolved_selling_price) * choose[player.player_id]
            for player in squad_players
        ) <= float(request.bank) + float(
            sum(
                (player.resolved_selling_price for player in squad_players),
                Decimal("0"),
            )
        )
        transfer_count = pulp.LpVariable(
            "transfers", lowBound=0, upBound=rules.max_transfers, cat=pulp.LpInteger
        )
        bought = pulp.lpSum(choose[player.player_id] for player in external_players)
        sold = pulp.lpSum(1 - choose[player.player_id] for player in squad_players)
        problem += transfer_count == bought
        problem += transfer_count == sold
        if request.max_transfers is not None:
            problem += transfer_count <= request.max_transfers
        hits = pulp.LpVariable(
            "hits", lowBound=0, upBound=rules.max_transfers, cat=pulp.LpInteger
        )
        problem += hits >= transfer_count - request.free_transfers

    # Starting XI and formation.
    for player in players:
        problem += start[player.player_id] <= choose[player.player_id]
    problem += pulp.lpSum(start.values()) == rules.starters
    problem += (
        pulp.lpSum(start[player.player_id] for player in _by_position(players, "GK"))
        == 1
    )
    problem += (
        pulp.lpSum(start[player.player_id] for player in _by_position(players, "DEF"))
        >= rules.defender_min
    )
    problem += (
        pulp.lpSum(start[player.player_id] for player in _by_position(players, "DEF"))
        <= rules.defender_max
    )
    problem += (
        pulp.lpSum(start[player.player_id] for player in _by_position(players, "MID"))
        >= rules.midfielder_min
    )
    problem += (
        pulp.lpSum(start[player.player_id] for player in _by_position(players, "MID"))
        <= rules.midfielder_max
    )
    problem += (
        pulp.lpSum(start[player.player_id] for player in _by_position(players, "FWD"))
        >= rules.forward_min
    )
    problem += (
        pulp.lpSum(start[player.player_id] for player in _by_position(players, "FWD"))
        <= rules.forward_max
    )

    # Captain.
    for player in players:
        problem += captain[player.player_id] <= start[player.player_id]
    problem += pulp.lpSum(captain.values()) == 1

    objective = pulp.lpSum(
        float(player.predicted_points)
        * (start[player.player_id] + captain[player.player_id])
        for player in players
    )
    if hits is not None:
        objective -= rules.hit_cost * hits
    if transfer_count is not None:
        # A tiny tie-break penalty prefers stability when two plans score the
        # same predicted points; it never changes a points-bearing decision.
        objective -= 0.0001 * transfer_count
    problem += objective

    solver = pulp.PULP_CBC_CMD(msg=False, timeLimit=120, threads=1)
    status = problem.solve(solver)
    status_text = pulp.LpStatus.get(status, "unknown")
    if status_text != "Optimal":
        raise InfeasiblePlan(f"no legal plan found (solver status: {status_text})")

    chosen = [player for player in players if choose[player.player_id].value() > 0.5]
    starting = [player for player in chosen if start[player.player_id].value() > 0.5]
    captain_player = next(
        player for player in chosen if captain[player.player_id].value() > 0.5
    )
    bench = [player for player in chosen if player not in starting]
    bench.sort(
        key=lambda player: (
            0 if player.position == "GK" else 1,
            -player.predicted_points,
            player.player_id,
        )
    )
    starting.sort(
        key=lambda player: (
            POSITIONS.index(player.position),
            -player.predicted_points,
            player.player_id,
        )
    )

    expected_points = (
        sum(player.predicted_points for player in starting)
        + captain_player.predicted_points
    )
    hit_points = 0
    if hits is not None:
        hit_points = rules.hit_cost * int(round(hits.value() or 0.0))
    net_expected_points = expected_points - hit_points

    sold = [player for player in squad_players if player not in chosen]
    bought = [player for player in external_players if player in chosen]
    transfers = _pair_transfers(sold, bought) if not initial else ()

    if initial:
        bank_after = request.bank - sum(
            (player.price for player in chosen), Decimal("0")
        )
    else:
        bank_after = (
            request.bank
            + sum((player.resolved_selling_price for player in sold), Decimal("0"))
            - sum((player.price for player in bought), Decimal("0"))
        )

    formation = (
        sum(1 for player in starting if player.position == "DEF"),
        sum(1 for player in starting if player.position == "MID"),
        sum(1 for player in starting if player.position == "FWD"),
    )
    vice = max(
        (player for player in starting if player.player_id != captain_player.player_id),
        key=lambda player: (player.predicted_points, -player.player_id),
    )

    return Plan(
        transfers=transfers,
        squad=tuple(sorted(chosen, key=lambda player: player.player_id)),
        starting_xi_ids=tuple(player.player_id for player in starting),
        bench_ids=tuple(player.player_id for player in bench),
        captain_id=captain_player.player_id,
        vice_captain_id=vice.player_id,
        formation=formation,
        expected_points=expected_points,
        hits=hit_points,
        net_expected_points=net_expected_points,
        bank_after=bank_after,
    )


def optimise_plan(request: OptimisationRequest) -> Plan:
    """Return the best legal next-gameweek plan for an existing squad."""
    if not isinstance(request, OptimisationRequest):
        raise InvalidOptimisationInput("request must be an OptimisationRequest value")
    return _solve(request, initial=False)


def select_initial_squad(
    players: tuple[PlayerOption, ...],
    budget: Decimal,
    rules: PrototypeRules = DEFAULT_RULES,
) -> Plan:
    """Return the best legal 15-player squad from scratch within a budget."""
    request = OptimisationRequest(
        players=tuple(
            PlayerOption(
                player_id=player.player_id,
                name=player.name,
                position=player.position,
                club=player.club,
                price=player.price,
                predicted_points=player.predicted_points,
                in_squad=False,
            )
            for player in players
        ),
        bank=budget,
        free_transfers=0,
        rules=rules,
    )
    return _solve(request, initial=True)


def rules_from_season_rule_set(rule_set: object) -> PrototypeRules:
    """Translate an official :class:`SeasonRuleSet` into prototype rules."""
    squad = rule_set.squad  # type: ignore[attr-defined]
    lineup = rule_set.lineup  # type: ignore[attr-defined]
    transfers = rule_set.transfers  # type: ignore[attr-defined]
    return PrototypeRules(
        squad_size=squad.size,
        goalkeepers=squad.goalkeepers,
        defenders=squad.defenders,
        midfielders=squad.midfielders,
        forwards=squad.forwards,
        max_per_club=squad.max_players_per_club,
        starters=lineup.starting_size,
        defender_min=lineup.defender_min,
        defender_max=lineup.defender_max,
        midfielder_min=lineup.midfielder_min,
        midfielder_max=lineup.midfielder_max,
        forward_min=lineup.forward_min,
        forward_max=lineup.forward_max,
        bench_size=lineup.bench_size,
        hit_cost=transfers.extra_transfer_cost,
        max_transfers=transfers.max_per_gameweek,
    )
