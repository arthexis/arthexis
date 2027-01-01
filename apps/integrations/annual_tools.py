"""Closed schemas for the authenticated, owner-bound Drive provider."""
from apps.annual import editor
from apps.demand.drive_operations import Operation, choice, text
from apps.demand.product_results import ID, NULL_ID, array, obj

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
