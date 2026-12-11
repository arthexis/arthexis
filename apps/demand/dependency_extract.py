"""Static fixture extraction; unresolved dependencies are coverage gaps."""

import configparser
import hashlib
import re

from apps.configuration.codec import ConfigurationError, loads
from apps.governance.services import local_operation

from . import dependency_graph as graph
from .models import Repository
from .products import _int

MAX_FILES = 12
MAX_FILE_BYTES = 16384
MAX_TOTAL_BYTES = 65536
MAX_DECLARATIONS = 40
GITHUB = re.compile(r"(?:git\+)?https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?(?:[@#]([^\s]+))?$", re.I)


def _parse(path, content):
    """Return scope, raw reference, kind; ordinary package names remain unresolved."""
    if path == "package.json":
        doc = loads(content)
        if type(doc) is not dict:
            raise ConfigurationError("Invalid package manifest.")
        result = []
        for group in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            values = doc.get(group, {})
            if type(values) is not dict or any(type(v) is not str for v in values.values()):
                raise ConfigurationError("Invalid package dependencies.")
            result.extend((group, value, "manifest") for value in values.values())
        return result
    if path == "requirements.txt":
        result = []
        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            # Options/includes/editable paths are never followed.
            result.append(("python", line.split(" @ ", 1)[-1], "manifest"))
        return result
    if path == ".gitmodules":
        parser = configparser.ConfigParser(interpolation=None, strict=True)
        try:
            parser.read_string(content)
            return [("submodule", parser.get(section, "url"), "submodule")
                    for section in parser.sections()]
        except configparser.Error as exc:
            raise ConfigurationError("Invalid submodule declaration.") from exc
    return None


def extract(*, actor, repository_id, source_revision, observed_at, files):
    """Return candidate edges and coverage for owner review; no snapshot mutation."""
    _int(repository_id)
    graph._sha(source_revision)
    graph._stamp(observed_at)
    if type(files) is not list or not 1 <= len(files) <= MAX_FILES:
        raise ConfigurationError("Bounded fixture manifest set required.")
    with local_operation(actor=actor, operation="dependency.extract", resource=f"repository:{repository_id}"):
        consumer = Repository.objects.filter(pk=repository_id, enabled=True).first()
        if consumer is None:
            raise ConfigurationError("Enabled local repository required.")
        names = {}
        for row in graph._bounded(Repository.objects.filter(provider=consumer.provider).order_by("pk"), graph.MAX_NODES):
            names.setdefault(row.name.casefold(), []).append(row.pk)
        seen, unsupported, unresolved, edges = set(), 0, 0, []
        size, count, supported = 0, 0, 0
        for file in files:
            if type(file) is not dict or file.keys() != {"path", "content"}:
                raise ConfigurationError("Invalid fixture file.")
            path = graph._text(file["path"], 100)
            if path in seen or type(file["content"]) is not str:
                raise ConfigurationError("Duplicate or invalid fixture file.")
            seen.add(path)
            content = file["content"]
            try:
                raw = content.encode("utf-8")
            except UnicodeError as exc:
                raise ConfigurationError("Invalid fixture encoding.") from exc
            size += len(raw)
            if len(raw) > MAX_FILE_BYTES or size > MAX_TOTAL_BYTES:
                raise ConfigurationError("Fixture extraction byte budget exceeded.")
            declarations = _parse(path, content)
            if declarations is None:
                unsupported += 1
                continue
            supported += 1
            fingerprint = hashlib.sha256(raw).hexdigest()
            for index, (scope, value, kind) in enumerate(declarations):
                count += 1
                if count > MAX_DECLARATIONS:
                    raise ConfigurationError("Extraction declaration budget exceeded; nothing omitted.")
                match = GITHUB.fullmatch(value)
                suppliers = names.get(match.group(1).casefold(), []) if match else []
                if len(suppliers) != 1:
                    unresolved += 1
                    continue
                constraint = match.group(2) or "unpinned"
                # Never echo arbitrary URL credentials or unbounded data.
                graph._text(constraint, 240)
                edges.append({"consumer": f"repository:{repository_id}", "supplier": f"repository:{suppliers[0]}",
                              "kind": kind, "evidence": {
                                  "source": "fixture_declaration", "source_revision": source_revision,
                                  "version_constraint": constraint, "scope": scope, "observed_at": observed_at,
                                  "locator": f"{path}:{index+1}:sha256:{fingerprint}", "confidence": "declared",
                              }})
        status = "partial" if supported else "unsupported"
        # Even recognized files are only an explicitly supplied subset of the tree.
        return {"coverage": {"repository_id": repository_id, "status": status, "source_revision": source_revision,
                             "observed_at": observed_at, "reason": "Explicit fixture files only; no complete tree census"},
                "supported_files": supported, "unsupported_files": unsupported,
                "unresolved_declarations": unresolved, "edges": sorted(edges, key=graph.digest)}
