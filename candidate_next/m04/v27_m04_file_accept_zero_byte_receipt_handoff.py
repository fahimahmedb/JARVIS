"""M04 zero-byte file acceptance refusal before receipt digest handoff."""
from dataclasses import dataclass
from typing import Callable, List, Optional

ZERO_BYTE_REFUSAL = "Upload refused: file is empty (0 bytes)."
MISSING_DIGEST_REFUSAL = "Receipt handoff refused: receipt digest is missing or empty."
ACCEPTED_MESSAGE = "Upload accepted and receipt digest handed off."


@dataclass(frozen=True)
class Upload:
    filename: str
    size: int


@dataclass(frozen=True)
class AcceptanceOutcome:
    accepted: bool
    handoff_emitted: bool
    digest: Optional[str]
    message: str


def accept_file(
    upload: Upload,
    receipt_digest_provider: Optional[Callable[[Upload], Optional[str]]] = None,
) -> AcceptanceOutcome:
    """Accept a file only when non-empty and a receipt digest is available.

    The zero-byte guard runs before the digest provider is called so no
    receipt handoff can be emitted for an empty upload.
    """
    if not isinstance(upload, Upload):
        raise TypeError("upload must be an Upload")
    if isinstance(upload.size, bool) or not isinstance(upload.size, int):
        raise TypeError("upload.size must be an integer")
    if upload.size < 0:
        raise ValueError("upload.size must be non-negative")
    if upload.size == 0:
        return AcceptanceOutcome(False, False, None, ZERO_BYTE_REFUSAL)
    digest = None
    if callable(receipt_digest_provider):
        digest = receipt_digest_provider(upload)
    if not isinstance(digest, str) or not digest.strip():
        return AcceptanceOutcome(False, False, None, MISSING_DIGEST_REFUSAL)
    return AcceptanceOutcome(True, True, digest.strip(), ACCEPTED_MESSAGE)


class FileAcceptanceJourney:
    """Stateful caller retaining refusals and emitted receipt handoffs."""

    def __init__(
        self,
        receipt_digest_provider: Optional[Callable[[Upload], Optional[str]]] = None,
    ):
        self._provider = receipt_digest_provider
        self.refusals: List[AcceptanceOutcome] = []
        self.handoffs: List[AcceptanceOutcome] = []

    def accept(self, upload: Upload) -> AcceptanceOutcome:
        outcome = accept_file(upload, self._provider)
        if outcome.handoff_emitted:
            self.handoffs.append(outcome)
        if not outcome.accepted:
            self.refusals.append(outcome)
        return outcome
