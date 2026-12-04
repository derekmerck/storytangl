"""World-local domain for the *Salon Season* first slice (#669).

Everything here is deliberately world-local and rides existing rails (design
doc §6, Appendix A). Three ideas, one per section:

1. **Favor is history; readings are weights.** Faction favor is raw mass in the
   player's ``AssetWallet``. Each episode's :class:`Reading` reads the same
   mass with its own weights. Crossing the boundary swaps the reading and
   writes nothing.
2. **Evidence has holders.** A Season fact that can reach a case is a
   credential component token held in someone's discrete wallet. The player's
   pool *is* the player's holdings; presenting a piece co-assigns it to the
   case packet without taking it out of the holder's hands.
3. **The committee judges the presented record.** A case's packet is an
   ordinary ``CredentialPacketManager``; ``derive_disposition`` rules on it.
   The truth is a separately derived ``ScenarioOffer`` for the world's use.

Known residue and gaps are listed in ``TRANSLATION_NOTE.md``.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random
from typing import Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import Field, model_validator
from tangl.core import Selector, TokenCatalog, contribute_ns
from tangl.core.singleton import Singleton
from tangl.mechanics.credentials import (
    CREDENTIAL_ID_SLOT,
    CREDENTIAL_PACKET_SLOT,
    ContrabandItem,
    CredentialComponent,
    CredentialDefinition,
    CredentialPacketManager,
    CredentialStatus,
    FailureMode,
    RestrictionLevel,
    Restrictions,
)
from tangl.mechanics.games import build_valid, degrade, materialize
from tangl.mechanics.games.credentials_game import (
    CredentialDisposition,
    Finding,
    FindingKey,
    derive_disposition,
)
from tangl.mechanics.games.credentials_roster import ScenarioOffer
from tangl.mechanics.progression.measures import Quality
from tangl.story import Actor, Block, Player
from tangl.story.concepts.asset import AssetWallet, CountableAsset, HasAssets

WORLD = "salon_season"


def _faction(catalog_id: str) -> Faction:
    return Faction.get_instance(f"{WORLD}:factions:{catalog_id}")


def _reading(catalog_id: str) -> Reading:
    return Reading.get_instance(f"{WORLD}:readings:{catalog_id}")


def _ledger(catalog_id: str) -> Ledger:
    return Ledger.get_instance(f"{WORLD}:ledger:{catalog_id}")


def _definition(catalog_id: str) -> CredentialDefinition:
    return CredentialDefinition.get_instance(f"{WORLD}:suspects:{catalog_id}")


# --- 1. Favor and readings ---------------------------------------------------


class Faction(CountableAsset):
    """A faction whose favor is counted mass in the player's wallet."""

    catalog_id: str | None = None
    standing_row: dict[str, float] = Field(default_factory=dict)


class Reading(Singleton):
    """One episode's institutional weights over the same favor record."""

    catalog_id: str | None = None
    title: str = ""
    influence: dict[str, float] = Field(default_factory=dict)
    taint: dict[str, float] = Field(default_factory=dict)
    rules: dict[str, dict[str, RestrictionLevel]] = Field(default_factory=dict)

    def restrictions(self) -> Restrictions:
        return Restrictions.from_map(self.rules)


class Ledger(CountableAsset):
    """Non-faction counters: livres, committed influence, suspicion."""

    catalog_id: str | None = None


def favor_mass(wallet: AssetWallet) -> dict[str, int]:
    """The faction-only view of a wallet; money never reaches a readout (A.1)."""

    return {asset.catalog_id: n for asset, n in wallet.items() if isinstance(asset, Faction)}


def weighted(mass: Mapping[str, int], weights: Mapping[str, float]) -> float:
    """Promotion candidate: the one-pathway weighted sum A.1 asks the wallet for."""

    return sum(weights.get(key, 0.0) * amount for key, amount in mass.items())


def renown(wallet: AssetWallet) -> int:
    return sum(favor_mass(wallet).values())


def alignment(wallet: AssetWallet) -> dict[str, float]:
    mass, total = favor_mass(wallet), renown(wallet)
    return {key: amount / total for key, amount in mass.items()} if total else {}


def standing(wallet: AssetWallet, faction: str) -> Quality:
    """Five tiers, two favor per tier: a first guess to tune once played."""

    score = weighted(favor_mass(wallet), _faction(faction).standing_row)
    return Quality(min(5, max(1, 1 + int(score // 2))))


# --- 2. People who hold things -------------------------------------------------


def subject_id(accused: str) -> UUID:
    """Stable credential subject for a cast member (see TRANSLATION_NOTE gaps)."""

    return uuid5(NAMESPACE_URL, f"{WORLD}:{accused}")


class Debutante(Player, HasAssets):
    """The protagonist: favor, livres, held evidence, and a bound proxy."""

    proxy: str | None = None

    def favor(self, faction: str, amount: int = 1) -> None:
        self.wallet.gain({_faction(faction): amount})

    def ledger(self, name: str) -> int:
        return self.wallet[_ledger(name)]

    def tally(self, name: str, amount: int) -> None:
        self.wallet.gain({_ledger(name): amount})

    def keep(
        self,
        piece: str,
        *,
        about: str,
        provenance: str,
        also: str | None = None,
        label: str | None = None,
    ) -> CredentialComponent:
        """Mint a Season fact as a held piece of evidence.

        ``also`` names a second holder of the same document (the landlord's
        copy of the invoice). Membership is not exclusive, so both hold it.
        """

        definition = _definition(piece)
        # Identity-derived uid (the core/template.py convention): the player's
        # copy of this paper is the same entity whenever and however it is
        # minted, so replay from before it existed rebuilds the same token.
        token = CredentialComponent(
            uid=uuid5(self.uid, label or piece),
            label=label or piece,
            token_from=definition.label,
            subject_id=subject_id(about),
            tags={f"provenance:{provenance}"},
        )
        self.graph.add(token)
        self.add_asset(token, label=token.label)
        if also is not None:
            holder = self.graph.find_one(Selector(label=also, has_kind=Holder))
            holder.add_asset(token, label=token.label)
        return token

    def pay(self, name: str, amount: int) -> None:
        self.wallet.spend({_ledger(name): amount})

    def ruling(self, accused: str) -> str | None:
        return self.graph.find_one(Selector(has_kind=CaseBlock, accused=accused)).ruling

    def influence(self, reading: str) -> float:
        return weighted(favor_mass(self.wallet), _reading(reading).influence)

    def taint(self, reading: str) -> float:
        return weighted(favor_mass(self.wallet), _reading(reading).taint)

    def available_influence(self, reading: str) -> float:
        return self.influence(reading) - self.ledger("committed_influence")

    @contribute_ns
    def provide_salon_symbols(self) -> dict:
        return {"renown": renown(self.wallet), "standing": lambda f: standing(self.wallet, f)}


class Holder(HasAssets, Actor):
    """A non-protagonist who can hold evidence (the landlord, Victoire)."""


# --- 3. The committee ------------------------------------------------------------

Goal = Literal["release", "surveillance", "referral"]
RULING = {
    CredentialDisposition.PASS: "release",
    CredentialDisposition.DENY: "surveillance",
    CredentialDisposition.ARREST: "referral",
}
# Examiner discretion: the proxy is the committee member who reads the record.
# Concealing a charge is itself a crime, but "I declared it; here is the paper"
# is an excuse the examiner may accept (Derek, Dec 4). Lucien's due process takes
# a documented excuse; the prince has no pull in a Section committee. (guess)
ACCEPTS_DOCUMENTED_EXCUSE = {"lucien": True, "prince": False}
PIECE_COST = 2  # influence per piece the player puts in front of the committee
FORGERY_FEE = 20  # livres to Victoire


class CaseBlock(Block):
    """One accused before the Section committee (hand-wired, receiver-first).

    Authored fields are the accusation as the prosecution charges it. The
    packet is opened on arrival under the session's reading.
    """

    accused: str
    estate: str
    reading: str = "late_1793"
    charges: list[ContrabandItem] = Field(default_factory=list)
    catch_chance: float = 0.35

    packet: CredentialPacketManager = Field(
        default_factory=CredentialPacketManager,
        json_schema_extra={"include": True, "unstructurable": True},
    )
    truth: CredentialDisposition | None = None
    goal: Goal | None = None
    verdict: CredentialDisposition | None = None
    struck: list[UUID] = Field(default_factory=list, json_schema_extra={"include": True})
    force_catch: bool | None = None  # test seam: pin the catch roll

    @model_validator(mode="after")
    def _bind_packet(self) -> CaseBlock:
        self.packet.bind_owner(self)
        return self

    @property
    def player(self) -> Debutante:
        return self.graph.find_one(Selector(has_kind=Debutante))

    @property
    def catalog(self) -> TokenCatalog[CredentialDefinition]:
        """The world's Law of Suspects catalog (same lookup as CredentialsGame)."""

        return next(
            catalog
            for catalog in self.graph.factory.get_token_catalogs(caller=self, graph=self.graph)
            if catalog.label == "suspects"
        )

    @property
    def rules(self) -> Restrictions:
        return _reading(self.reading).restrictions()

    # -- opening ----------------------------------------------------------

    def truth_modes(self) -> list[FailureMode]:
        """What really happened, read from world state (not the presented record)."""

        modes = []
        for charge in self.charges:
            documented = any(
                piece.indication == charge.indication
                for piece in self.graph.find_all(Selector(has_kind=CredentialComponent))
                if piece.subject_id == subject_id(self.accused)
            )
            if not documented:
                modes.append(
                    FailureMode.CONCEALED_CONTRABAND if charge.concealed
                    else FailureMode.UNPERMITTED_CONTRABAND
                )
        return modes

    def offer(self) -> ScenarioOffer:
        """Derive the truth's disposition first, then set the target from it (A.2)."""

        indications = [charge.indication for charge in self.charges]
        probe = build_valid(
            self.estate, "liberty", self.rules, contraband=indications, catalog=self.catalog
        )
        target = derive_disposition(degrade(probe, self.truth_modes()).packet_manager, self.rules)
        return ScenarioOffer(
            target_disposition=target,
            region=self.estate,
            purpose="liberty",
            candidate_name=self.accused,
            contraband=indications,
            failure_modes=self.truth_modes(),
        )

    def open(self) -> None:
        if self.truth is not None:
            return
        offer = self.offer()
        materialize(offer, self.rules, catalog=self.catalog)  # the builder's consistency check
        self.truth = offer.target_disposition
        self.packet.region = self.estate
        self.packet.purpose = "liberty"
        self.packet.bearer_id = subject_id(self.accused)
        self.packet.possessions = list(self.charges)
        self.packet.bind_owner(self)
        certificat = CredentialComponent(
            uid=uuid5(self.uid, "certificat"),
            label=f"{self.accused}:certificat",
            token_from=_definition("certificat_liberty").label,
            subject_id=subject_id(self.accused),
        )
        self.graph.add(certificat)
        self.packet.assign(CREDENTIAL_ID_SLOT, certificat)

    # -- assembly moves ---------------------------------------------------

    def presented(self) -> list[CredentialComponent]:
        return self.packet.get_slot(CREDENTIAL_PACKET_SLOT)

    def pool(self) -> list[CredentialComponent]:
        """Pieces the player holds about this accused and has not presented."""

        return [
            piece for piece in self.player.assets.values()
            if isinstance(piece, CredentialComponent)
            and piece.subject_id == subject_id(self.accused)
            and piece not in self.presented()
            and piece.uid not in self.struck
        ]

    def preview_cost(self) -> int:
        return PIECE_COST * len(self.presented())

    def can_present(self, label: str) -> bool:
        return (
            self.verdict is None
            and any(piece.label == label for piece in self.pool())
            and self.preview_cost() + PIECE_COST <= self.player.available_influence(self.reading)
        )

    def present(self, label: str) -> None:
        if self.verdict is not None:
            raise ValueError("The committee has ruled; the record is closed")
        piece = next(piece for piece in self.pool() if piece.label == label)
        self.packet.assign(CREDENTIAL_PACKET_SLOT, piece)

    def withdraw(self, label: str) -> None:
        if self.verdict is not None:
            raise ValueError("The committee has ruled; the record is closed")
        piece = next(piece for piece in self.presented() if piece.label == label)
        self.packet.unassign(CREDENTIAL_PACKET_SLOT, piece)

    def forge(self, piece: str) -> None:
        """Commission a forgery from Victoire. It looks valid; its maker is the fact."""

        if self.verdict is not None:
            raise ValueError("The committee has ruled; the record is closed")
        self.player.pay("livres", FORGERY_FEE)
        forged = self.player.keep(
            piece, about=self.accused, provenance="victoire", label=f"{piece}:forged"
        )
        forged.tags.add("forged")

    # -- commit -----------------------------------------------------------

    def catch_roll(self, piece: CredentialComponent) -> bool:
        if self.force_catch is not None:
            return self.force_catch
        return Random(f"{self.uid}:{piece.uid}").random() < self.catch_chance

    def commit(self) -> CredentialDisposition:
        player = self.player
        player.tally("committed_influence", self.preview_cost())
        for piece in [p for p in self.presented() if "forged" in p.tags]:
            if self.catch_roll(piece):
                piece.status = CredentialStatus.FORGED  # now a known forgery
                self.packet.unassign(CREDENTIAL_PACKET_SLOT, piece)
                self.struck.append(piece.uid)
                player.tally("suspicion", 1)
                player.flags.add(f"forgery_caught:{self.accused}")
        self.verdict = derive_disposition(self.packet, self.rules, self.findings())
        return self.verdict

    def findings(self) -> dict[str, str]:
        """The examiner's discretion, as the kernel's mediation findings.

        A concealed charge answered by a presented piece may be read as declared
        after all. Whether it is depends on who examines the record.
        """

        answered = {piece.indication for piece in self.presented()}
        excused = ACCEPTS_DOCUMENTED_EXCUSE.get(self.player.proxy, False) and any(
            charge.concealed and charge.indication in answered for charge in self.charges
        )
        return {FindingKey.DISCLOSURE: Finding.DECLARED} if excused else {}

    @property
    def ruling(self) -> str | None:
        return RULING[self.verdict] if self.verdict is not None else None

    @contribute_ns
    def provide_case_symbols(self) -> dict:
        return {"case": self}


for _cls in (Debutante, Holder, CaseBlock):
    _cls.model_rebuild(_types_namespace={"UUID": UUID})
