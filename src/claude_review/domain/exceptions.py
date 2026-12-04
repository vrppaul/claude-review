"""Domain exceptions for claude-review.

Everything the review refuses is a `ReviewError` of one of five kinds, and
the kind is what whoever asked is told: what they named is not here, what
they asked for no review could serve, what they sent is not acceptable,
or too large, or at odds with where the review stands. The specific error
says why, in words the asker can act on.

A refusal says one thing wrong. What is sent whole and read whole — a
document — may be wrong in many places at once, and whoever sent it should
not learn of them one refusal at a time: such a refusal carries every fault
found, each at the field it is about.
"""

from pydantic import BaseModel, ConfigDict


class ReviewError(Exception):
    """Raised when the review will not do what it was asked; the message says why."""


class NotFoundError(ReviewError):
    """Raised when what a request names is not in this review."""


class InvalidRequestError(ReviewError):
    """Raised when a request asks for something no review could serve."""


class RefusedError(ReviewError):
    """Raised when a request is understood, and what it carries is not acceptable."""


class TooLargeError(RefusedError):
    """Raised when what a request carries is more than the review takes."""


class ConflictError(ReviewError):
    """Raised when a request is at odds with where the review already stands."""


# Where a field stands in what was sent: the names and positions that lead to
# it, as the JSON it came in nests them
type FieldPath = tuple[str | int, ...]


class FieldFault(BaseModel):
    """One thing wrong with what was sent: the field it is about, and what is wrong there."""

    model_config = ConfigDict(frozen=True)

    path: FieldPath
    reason: str


class FieldsRefusedError(RefusedError):
    """Raised when what a request carries is wrong field by field; it carries every fault found, not the first."""

    def __init__(self, message: str, faults: list[FieldFault]) -> None:
        super().__init__(message)
        self.faults = faults


class NoRepositoryError(NotFoundError):
    """Raised when a review whose content came from no repository is asked for what only a repository gives.

    A base to compare against, the diff taken again, more of a file than was
    read, the change under review: files read once and a conversation have
    none of them.
    """


class QuestionNotInThreadError(RefusedError):
    """Raised when a question names neither its thread's opening nor a turn the reader wrote in it."""


class UnknownThreadError(NotFoundError):
    """Raised when a thread is named that the review does not hold."""


class HandedWordsChangedError(ConflictError):
    """Raised when a thread comes back changed in what the agent has of it: what it raised, or was handed, stays."""


class ReviewEndedError(ConflictError):
    """Raised when a review that has ended is sent more."""


class LineRangeError(InvalidRequestError):
    """Raised when lines are asked for that no file could have: a range that runs backwards."""


class FileNotInReviewError(NotFoundError):
    """Raised when a file is asked for that what the review reads does not hold: its diff, or the take's tree."""


class FileNotInBaseError(NotFoundError):
    """Raised when who changed a file's lines is asked where the review's base holds no file: the change made it."""


class FileUnreadableError(RefusedError):
    """Raised when a file the review holds cannot be read as text, or is too large to read."""


class UnknownBlobError(NotFoundError):
    """Raised when a content is asked for by an id the repository's object store keeps no file's content under."""


class UnknownRuleError(NotFoundError):
    """Raised when the reader chooses for a rule none of the review's detectors runs."""


class UnknownFindingError(NotFoundError):
    """Raised when the reader chooses for a finding the take on screen does not hold."""


class FindingSentError(ConflictError):
    """Raised when the reader chooses whether a finding goes with their round after a round sent it."""


class BlobTooLargeError(TooLargeError):
    """Raised when a content is asked for whole that is longer than the page highlights in one go."""


class NoWordHereError(NotFoundError):
    """Raised when a place in the code is asked about that holds no word: a blank, punctuation, or past a line's end."""


class TakeNotWrittenError(ConflictError):
    """Raised when the take on screen is asked about where git wrote down no tree of it: nothing to read it from."""


class UnknownVersionError(InvalidRequestError):
    """Raised when a base is asked for that this review never offered."""


class UnknownAnchorFileError(NotFoundError):
    """Raised when an anchor names a file the review reads no lines of."""


class UnknownFileError(NotFoundError):
    """Raised when the reader is to be taken to a file this review does not hold."""


class UnknownStoryBlockError(NotFoundError):
    """Raised when an anchor names a block of words the story the review holds does not say, or no story is held."""


class AnchorTooLongError(RefusedError):
    """Raised when an anchor names more lines than a thread may quote."""


class AnchorLinesNotShownError(RefusedError):
    """Raised when an anchor names lines of a file that the diff does not show."""


class ImageRefusedError(RefusedError):
    """Raised when an upload is not an image this review can keep."""


class ImageTooLargeError(TooLargeError):
    """Raised when an upload would take an image, or the review, past its limit."""


class ImagesNotKeptError(RefusedError):
    """Raised when something sent names images this review does not keep."""


class UnknownImageError(NotFoundError):
    """Raised when an image is asked for that this review does not keep."""


class ImageAlreadySentError(ConflictError):
    """Raised when an image that went out with a message is asked to be removed."""


class NotReadersMessageError(RefusedError):
    """Raised when what is asked to be taken back is not a message of the reader's: a round, or the agent's words."""


class MessageAnsweredError(ConflictError):
    """Raised when a message the agent has answered is asked to be taken back: the answer is there to read."""


class StoryRefusedError(FieldsRefusedError):
    """Raised when a story may not be told as it was written."""
