"""Reference lookup types and the unresolved-name check shared by the validators.

``validator`` checks entity-style Definitions and ``screens`` checks
block-structured Definitions. Both decide whether a declared reference value
is unresolved with :func:`is_unresolved_reference`, so the two routes report
the same names.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from soase_validator.engine.nameindex import FILE_LOCAL_NAME_SOURCES, scoped_token
from soase_validator.engine.parser import Node, StringValue
from soase_validator.engine.refindex import RefKind, file_name_of, is_absolute_reference

#: Validation types whose values are names resolved through a ReferenceLookup.
#: The kind passed to ``resolve`` is the validation type itself. These map
#: one to one onto the Reference Index kinds in design.md (entities, brushes,
#: string IDs, sounds, sound files, meshes, particles, textures, explosions, galaxy
#: designs, galaxy templates, orbit body types, fonts, pipeline effects, texture
#: animations).
REFERENCE_KINDS = frozenset(
    {
        "Entity",
        "Brush",
        "StringInfo",
        "Sound",
        "SoundFile",
        "Mesh",
        "Particle",
        "Texture",
        "Explosion",
        "GalaxyDesign",
        "GalaxyTemplate",
        "GalaxyOrbitBodyType",
        "Font",
        "PipelineEffect",
        "TextureAnimation",
    }
)

#: Validation types holding a quoted name that has no Reference Index kind in
#: design.md. They are checked for shape only and never resolved.
UNRESOLVED_NAME_TYPES = frozenset({"MeshPoint"})


@dataclass(frozen=True, slots=True)
class Found:
    """A reference that resolved.

    Attributes:
        detail: Optional payload (for example the providing Layer).
    """

    detail: object | None = None


@dataclass(frozen=True, slots=True)
class NotFound:
    """A reference that is absent from a complete Chain."""


@dataclass(frozen=True, slots=True)
class Unknown:
    """A reference that cannot be decided (incomplete Chain)."""


ResolveResult = Found | NotFound | Unknown


class ReferenceLookup(Protocol):
    """Resolves reference values to names in the Chain."""

    def resolve(self, kind: str, name: str, file_extension: str = "") -> ResolveResult:
        """Resolve a reference.

        Args:
            kind: Reference kind, the validation type (for example ``Brush``).
            name: The referenced name; comparison is case-insensitive.
            file_extension: Extension of the referencing file, for example
                ``.particle``; decides whether a file name may carry its
                extension.

        Returns:
            ``Found``, ``NotFound`` or ``Unknown``.

        Raises:
            None.
        """
        ...


class NullReferenceLookup:
    """Lookup used when no Chain is available: every reference is unknown."""

    def resolve(self, kind: str, name: str, file_extension: str = "") -> ResolveResult:
        """Return ``Unknown`` for every reference.

        Args:
            kind: Reference kind (unused).
            name: Referenced name (unused).
            file_extension: Referencing file extension (unused).

        Returns:
            Always ``Unknown``.

        Raises:
            None.
        """
        return Unknown()


def declared_values(roots: Sequence[Node], path: str) -> tuple[str, ...]:
    """Collect the string values a key path names anywhere in a file.

    The path is read from the file root, one key per segment.

    Args:
        roots: Top-level nodes of the file.
        path: Dotted key path such as ``player.designName``.

    Returns:
        The quoted values in file order (empty when the file has none).

    Raises:
        None.
    """
    level: Sequence[Node] = roots
    *blocks, leaf = path.split(".")
    for key in blocks:
        level = [child for node in level if node.key == key for child in node.children]
    return tuple(
        node.value.text
        for node in level
        if node.key == leaf and isinstance(node.value, StringValue)
    )


def _declared_in_file(roots: Sequence[Node], suffix: str, kind: str, name: str) -> bool:
    """Tell whether the validated file itself declares a name.

    Args:
        roots: Top-level nodes of the file.
        suffix: Casefolded extension of the file.
        kind: The validation type.
        name: The referenced name.

    Returns:
        True when a ``FILE_LOCAL_NAME_SOURCES`` key path of the kind and
        extension holds the name (case-insensitive).

    Raises:
        None.
    """
    by_extension = FILE_LOCAL_NAME_SOURCES.get(RefKind(kind), {})
    wanted = name.casefold()
    return any(
        declared.casefold() == wanted
        for path in by_extension.get(suffix, ())
        for declared in declared_values(roots, path)
    )


def _is_scoped_token(roots: Sequence[Node], suffix: str, node: Node, kind: str) -> bool:
    """Tell whether a name is a scoped token in the node's context.

    Args:
        roots: Top-level nodes of the file.
        suffix: Casefolded extension of the file.
        node: The reference node; its value is a quoted string.
        kind: The validation type.

    Returns:
        True when ``SCOPED_TOKENS`` lists the name for the extension, the
        node's key path and a sibling value.

    Raises:
        None.
    """
    path: list[str] = []
    scan: Node | None = node
    while scan is not None:
        path.append(scan.key)
        scan = scan.parent
    siblings = {
        n.key: n.value.text
        for n in (node.parent.children if node.parent is not None else roots)
        if isinstance(n.value, StringValue)
    }
    return (
        scoped_token(
            RefKind(kind),
            node.value.text if isinstance(node.value, StringValue) else "",
            suffix,
            tuple(reversed(path)),
            siblings,
        )
        is not None
    )


def is_unresolved_reference(
    node: Node, kind: str, file: Path, lookup: ReferenceLookup, roots: Sequence[Node]
) -> bool:
    """Tell whether a quoted reference value is reported as unresolved.

    An empty name, a name of a type that is not in ``REFERENCE_KINDS``, a
    drive-letter texture path, a name the file declares itself, a scoped
    token and a result other than ``NotFound`` (including ``Unknown`` for an
    incomplete Chain) are not reported.

    Args:
        node: The file node; its value must be a ``StringValue``.
        kind: The validation type.
        file: The validated file; its extension is passed to the lookup.
        lookup: Reference lookup.
        roots: Top-level nodes of the file.

    Returns:
        True when the caller reports ``SOASE-R010`` for the value.

    Raises:
        None.
    """
    value = node.value
    if not isinstance(value, StringValue) or kind not in REFERENCE_KINDS or not value.text:
        return False
    if (
        kind in {"Texture", "TextureAnimation"}
        and is_absolute_reference(value.text)
        and file_name_of(value.text) == value.text
    ):
        # Relative paths are not resolved; drive-letter paths resolve by
        # file name.
        return False
    suffix = file.suffix.casefold()
    if _declared_in_file(roots, suffix, kind, value.text):
        return False
    if not isinstance(lookup.resolve(kind, value.text, suffix), NotFound):
        return False
    return not _is_scoped_token(roots, suffix, node, kind)
