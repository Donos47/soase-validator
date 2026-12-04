"""Validation of files that have one Definition per file name.

A ``.window`` file describes one screen. Its Definition is a structure with a
``screen`` attribute, selected by the file extension and the file name (case
insensitive, extension removed). The structure lists every key together with
its header path, so a key is valid only at the path the Definition gives.

A structure without ``screen`` whose children include ``block`` nodes is the
single Definition of its extension (``.playerthemes``); ``validate_blocks``
walks it with the same rules.

``validate_screen`` and ``validate_blocks`` are pure functions. They do no I/O and never raise for
malformed input. Parser Diagnostics stay in ``ParsedFile.diagnostics``.

Codes produced
--------------
``SOASE-V090``
    No screen Definition for the file name (on the header line).
``SOASE-V020``
    Key that the screen does not list at that header path (on the key). A key
    that the screen lists at another path is reported the same way, with a
    hint naming that path. A block with an unknown name is not entered.
``SOASE-V040``
    Key or block that the screen lists and the file omits (on the enclosing
    block header, or on the header line for the file root). It is a warning:
    the game loads files that omit such keys.
``SOASE-V050``
    Invalid value, a block where a value is expected, or a value where a
    block is expected (on the value, or on the key when there is no value).

``SOASE-R010``
    Value of a field that declares a reference kind and that the lookup
    reports as not found (on the value). An empty value, a value the lookup
    cannot decide (incomplete Chain) and the other exemptions of
    ``references.is_unresolved_reference`` report nothing.

Walk rules
----------
* Only the top-level ``SinsArchiveVersion`` of a ``TXT2`` file is accepted
  without a Definition.
* Keys may repeat and appear in any order; neither is reported.
* Version gates are not read.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from soase_validator.engine.diagnostics import CODE_CATALOGUE, R010, V020, V040, V050, V090
from soase_validator.engine.model import Diagnostic, Severity, Span
from soase_validator.engine.parser import Node, ParsedFile, StringValue
from soase_validator.engine.primitives import PRIMITIVE_CHECKS, NumericPrefs, PrimitiveResult
from soase_validator.engine.references import (
    REFERENCE_KINDS,
    NullReferenceLookup,
    ReferenceLookup,
    is_unresolved_reference,
)
from soase_validator.engine.registry import BlockDef, FieldDef, Registry, StructureDef
from soase_validator.engine.registry import Node as DefNode

ARCHIVE_VERSION_KEY = "SinsArchiveVersion"
_MAX_HINT_PATHS = 3


def _index_paths(
    defs: Sequence[DefNode], path: tuple[str, ...], out: dict[str, list[tuple[str, ...]]]
) -> None:
    """Collect the header paths at which each key is defined.

    Args:
        defs: Definition nodes of one block.
        path: Header path of the block.
        out: Receives key name mapped to the paths that define it.

    Returns:
        None.

    Raises:
        None.
    """
    for node in defs:
        out.setdefault(node.name, []).append(path)
        if isinstance(node, BlockDef):
            _index_paths(node.children, (*path, node.name), out)


def _describe(path: tuple[str, ...]) -> str:
    """Name a header path for a message.

    Args:
        path: Header path; empty for the top level.

    Returns:
        ``the top level`` or the headers joined with ``>``.

    Raises:
        None.
    """
    return " > ".join(path) if path else "the top level"


class _ScreenWalker:
    """Single-use state for one ``validate_screen`` call."""

    def __init__(
        self,
        subject: str,
        file: Path,
        numeric: NumericPrefs,
        lookup: ReferenceLookup,
        roots: Sequence[Node] = (),
    ) -> None:
        """Create a walker.

        Args:
            subject: Words naming the Definition in messages.
            file: File being validated, stamped on every Diagnostic.
            numeric: Numeric strictness preferences.
            lookup: Reference lookup for declared reference fields.
            roots: Top-level nodes of the file.

        Returns:
            None.

        Raises:
            None.
        """
        self.subject = subject
        self.file = file
        self.numeric = numeric
        self.lookup = lookup
        self.roots = roots
        self.diags: list[Diagnostic] = []
        self.paths: dict[str, list[tuple[str, ...]]] = {}

    def emit(self, span: Span, code: str, message: str, severity: Severity | None = None) -> None:
        """Record a Diagnostic.

        Args:
            span: Where the problem is.
            code: Diagnostic code.
            message: Human-readable message.
            severity: Severity overriding the catalogue default.

        Returns:
            None.

        Raises:
            None.
        """
        level = severity or (CODE_CATALOGUE[code].severity if code in CODE_CATALOGUE else None)
        self.diags.append(
            Diagnostic(self.file, span.to_range(), level or Severity.ERROR, code, message)
        )

    def block(
        self,
        defs: Sequence[DefNode],
        nodes: Sequence[Node],
        path: tuple[str, ...],
        where: Span,
    ) -> None:
        """Validate the children of one block against its Definition nodes.

        Args:
            defs: Definition nodes of the block.
            nodes: File nodes of the block.
            path: Header path of the block.
            where: Span for the missing-key warnings of the block.

        Returns:
            None.

        Raises:
            None.
        """
        by_name: dict[str, DefNode] = {}
        for definition in defs:
            by_name.setdefault(definition.name, definition)
        seen: set[str] = set()
        for node in nodes:
            definition = by_name.get(node.key)
            if definition is None:
                self._unknown(node, path)
                continue
            seen.add(node.key)
            if isinstance(definition, BlockDef):
                if node.value is not None:
                    span = node.value_span or node.key_span
                    self.emit(span, V050, f"'{node.key}' must be a block, found a value")
                else:
                    self.block(definition.children, node.children, (*path, node.key), node.key_span)
            elif isinstance(definition, FieldDef):
                self._value(definition, node)
        for name, definition in by_name.items():
            if definition.required and name not in seen:
                self.emit(
                    where,
                    V040,
                    f"Required key '{name}' is missing at {_describe(path)} in {self.subject}",
                    Severity.WARNING,
                )

    def _unknown(self, node: Node, path: tuple[str, ...]) -> None:
        """Report a key that the screen does not list at this path.

        Args:
            node: The unmatched file node.
            path: Header path of the block that holds it.

        Returns:
            None.

        Raises:
            None.
        """
        if not node.key:
            self.emit(node.key_span, V020, f"Unexpected list row at {_describe(path)}")
            return
        message = f"Unknown key '{node.key}' at {_describe(path)} in {self.subject}"
        elsewhere = self.paths.get(node.key)
        if elsewhere:
            shown = "; ".join(_describe(p) for p in elsewhere[:_MAX_HINT_PATHS])
            more = ", ..." if len(elsewhere) > _MAX_HINT_PATHS else ""
            message += f" (the screen defines it at: {shown}{more})"
        self.emit(node.key_span, V020, message)

    def _value(self, definition: FieldDef, node: Node) -> None:
        """Validate the value of a key against its field.

        Args:
            definition: The field.
            node: The file node.

        Returns:
            None.

        Raises:
            None.
        """
        span = node.value_span or node.key_span
        if node.children:
            self.emit(span, V050, f"'{node.key}' must be a value, found a block")
            return
        if node.value is None:
            self.emit(node.key_span, V050, f"'{node.key}' needs a value")
            return
        kind = definition.validation or ""
        if kind in REFERENCE_KINDS:
            self._reference(node, kind, definition.unresolved != "ignore")
            return
        check = PRIMITIVE_CHECKS.get(kind)
        if check is None:
            return
        try:
            result = check(node.value, self.numeric, definition.constraint)
        except ValueError:
            return
        self._report(span, node.key, result)

    def _reference(self, node: Node, kind: str, report_unresolved: bool = True) -> None:
        """Check a reference field's value against the Chain.

        Args:
            node: The file node.
            kind: The reference kind, the field's validation type.
            report_unresolved: False for a field declared with
                ``unresolved: ignore``; the shape check still applies.

        Returns:
            None.

        Raises:
            None.
        """
        span = node.value_span or node.key_span
        if not isinstance(node.value, StringValue):
            self.emit(span, V050, f"{node.key}: expected a quoted {kind} name")
            return
        if report_unresolved and is_unresolved_reference(
            node, kind, self.file, self.lookup, self.roots
        ):
            self.emit(span, R010, f"Unresolved {kind} reference '{node.value.text}'")

    def _report(self, span: Span, key: str, result: PrimitiveResult) -> None:
        """Record a failed primitive result as ``SOASE-V050``.

        Args:
            span: Span of the value.
            key: The key.
            result: Checker outcome.

        Returns:
            None.

        Raises:
            None.
        """
        if not result.ok:
            self.emit(span, V050, f"{key}: {result.message}")


def validate_blocks(
    parsed: ParsedFile,
    root: StructureDef,
    file: Path,
    numeric: NumericPrefs,
    lookup: ReferenceLookup | None = None,
) -> list[Diagnostic]:
    """Validate a file against a structure that lists its keys by header path.

    Args:
        parsed: The parsed file.
        root: Structure whose children are keys and ``block`` nodes.
        file: Path of the file, stamped on every Diagnostic.
        numeric: Numeric strictness preferences.
        lookup: Reference lookup for fields that declare a reference kind; the
            default reports every reference as unknown, so none is reported.

    Returns:
        The Diagnostics found.

    Raises:
        None. Malformed input becomes Diagnostics.
    """
    header_end = len(parsed.header) if parsed.header else 0
    anchor = Span(0, 0, 0, header_end)
    subject = f"screen {file.stem}" if root.screen else f"Definition {root.name}"
    walker = _ScreenWalker(subject, file, numeric, lookup or NullReferenceLookup(), parsed.nodes)
    _index_paths(root.children, (), walker.paths)
    nodes = [
        node
        for node in parsed.nodes
        if not (parsed.header == "TXT2" and node.key == ARCHIVE_VERSION_KEY)
    ]
    walker.block(root.children, nodes, (), anchor)
    return walker.diags


def validate_screen(
    parsed: ParsedFile,
    registry: Registry,
    file: Path,
    numeric: NumericPrefs,
    lookup: ReferenceLookup | None = None,
) -> list[Diagnostic]:
    """Validate a file against the Definition of its screen.

    Args:
        parsed: The parsed file.
        registry: Loaded Definitions.
        file: Path of the file; its extension and stem select the Definition
            and it is stamped on every Diagnostic.
        numeric: Numeric strictness preferences.
        lookup: Reference lookup for fields that declare a reference kind; the
            default reports every reference as unknown, so none is reported.

    Returns:
        The Diagnostics found. A file name with no screen Definition gives one
        ``SOASE-V090``.

    Raises:
        None. Malformed input becomes Diagnostics.
    """
    root = registry.structure_for_screen(file.suffix, file.stem)
    if root is None:
        header_end = len(parsed.header) if parsed.header else 0
        walker = _ScreenWalker(f"screen {file.stem}", file, numeric, NullReferenceLookup())
        walker.emit(
            Span(0, 0, 0, header_end),
            V090,
            f"No screen Definition for '{file.name}'; the file name must be the name of a screen",
        )
        return walker.diags
    return validate_blocks(parsed, root, file, numeric, lookup)
