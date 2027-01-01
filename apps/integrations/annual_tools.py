"""Closed schemas for the authenticated, owner-bound Drive provider."""
from django.conf import settings

from apps.annual import bitacora_editor, editor, historical
from apps.demand.drive_operations import Operation, UUID_TEXT, choice, text
from apps.demand.product_results import BOOLEAN, HASH, ID, NULL_ID, array, nullable, obj

COUNT = {**ID, "minimum": 0, "maximum": 2147483646}
KIND = choice(("historical", "fiction", "alternative"))
INFO = obj(kind=KIND, article=ID, version=ID, published=COUNT, campaign=NULL_ID, original_revision=NULL_ID)
COPY = obj(title=text(180), body=text(6000), place=text(160), category=text(100),
           provenance=text(400), sources=array(text(1000), 16),
           polarity=choice(editor.POLARITY_CODES))
COPY["required"].remove("polarity")


def tool(fn, inputs, outputs, write=False):
    return Operation("arthexis_drive_annual_" + fn.__name__, fn, inputs, outputs,
                     "annual." + fn.__name__, write)


TOOLS = (
    tool(editor.campaign, obj(name=text(100)), obj(campaign=ID), True),
    tool(editor.index, obj(day=text(10)), obj(articles=array(INFO, 1000))),
    tool(editor.read, obj(article=ID, version=ID),
         obj(kind=KIND, revision=ID, review=text(400), **COPY["properties"])),
    tool(editor.draft, obj(article=NULL_ID, expected=COUNT, day=text(10),
                           campaign=NULL_ID, original_revision=NULL_ID, copy=COPY), INFO, True),
    tool(editor.publish, obj(article=ID, expected=ID, review=text(400),
                             destination=choice(("private", "historical"))), INFO, True),
)
BY_NAME = {op.name: op for op in TOOLS}

RECEIPT = obj(command_id=UUID_TEXT, request_digest=HASH, receipt=ID,
              operation=choice(("draft", "publish")), day=text(10),
              article=ID, version=ID, revision=ID, published=COUNT)
HISTORICAL_COPY = obj(**{**COPY["properties"], "sources": {**COPY["properties"]["sources"], "minItems": 1}})
HISTORICAL_COPY["required"].remove("polarity")
BITACORA_COPY = obj(title=text(180), summary=text(6000), published=BOOLEAN,
    start=text(10), end=text(10), precision=choice(("day", "month", "year", "range")),
    place=text(160), source=text(1000), evidence=text(400), context=BOOLEAN,
    revisions=array(ID, 16))
BITACORA_COPY["required"] = ["title", "summary", "published"]
BITACORA_TARGET = dict(bitacora=text(80), entry=text(100))
BITACORA_READ = obj(**BITACORA_TARGET, copy=nullable(BITACORA_COPY), expected=HASH)
BITACORA_RECEIPT = obj(**BITACORA_TARGET, command_id=UUID_TEXT, receipt=ID, expected=HASH, published=BOOLEAN)
HISTORICAL = (
    tool(historical.index, obj(day=text(10)), obj(articles=array(INFO, 1000))),
    tool(historical.read, obj(day=text(10), article=ID, version=ID),
         obj(day=text(10), article=ID, version=ID, kind=choice(("historical",)),
             revision=ID, review=text(400), review_digest=HASH, **COPY["properties"])),
    tool(historical.draft, obj(command_id=UUID_TEXT, day=text(10), article=NULL_ID,
                               expected=COUNT, copy=HISTORICAL_COPY), RECEIPT, True),
    tool(historical.publish, obj(command_id=UUID_TEXT, day=text(10), article=ID, expected=ID,
                                 review_digest=HASH, review=text(400),
                                 destination=choice(("historical",))), RECEIPT, True),
)
BITACORA_OPERATIONS = (
    tool(bitacora_editor.bitacora_read, obj(**BITACORA_TARGET), BITACORA_READ),
    tool(bitacora_editor.bitacora_edit, obj(**BITACORA_TARGET, command_id=UUID_TEXT,
         expected=HASH, copy=BITACORA_COPY, review=text(400)), BITACORA_RECEIPT, True),
)
HISTORICAL_BY_NAME = {op.name: op for op in (*HISTORICAL, *BITACORA_OPERATIONS)}


def active():
    """Keep discovery and dispatch on exactly the same closed profile."""
    if settings.ANNUAL_MCP_ENABLED is not True:
        return {}
    return {"historical": HISTORICAL_BY_NAME, "campaigns": BY_NAME}.get(
        settings.ANNUAL_MCP_PROFILE, {})
