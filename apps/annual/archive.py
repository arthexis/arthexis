"""Immutable integration dates for imported articles, independent of the database clock.

Audit each timestamp with git show -s --format=%cI SHA. Add new imports with
their integration evidence. Never substitute the time a seed command ran.
"""
import json
from datetime import datetime
from importlib.resources import files

from . import chronicles
from .selection import selection

ORIGINAL = datetime.fromisoformat("2026-12-27T08:42:50-06:00")  # 788de4de47578126099a0108be582292f3b9049e
SELECTION = datetime.fromisoformat("2026-12-27T20:07:20-06:00")  # 51e360d4a5176076d55949dc79719dc2e798751e

BATCHES = (
    (chronicles.FIRST_BATCH, "2026-12-29T06:50:44-06:00"),  # 26a76b39fb41e3af49e3dd497b43c629dd36363a
    (chronicles.SECOND_BATCH, "2026-12-29T07:24:39-06:00"),  # 1ff8e9247fc748cd1b914766f3b6db3afeef561b
    (chronicles.THIRD_BATCH, "2026-12-29T08:06:13-06:00"),  # 930eeffe0fc311543a3793cf0569227ded31f05b
    (chronicles.FOURTH_BATCH, "2026-12-29T08:22:42-06:00"),  # c71ea1500f791ed98860a1ce600ef636eaefaf66
    (chronicles.FIFTH_BATCH, "2026-12-29T08:35:56-06:00"),  # 230a3016129fc95e2eedf687eaa5d80ad3ce1a5b
    (chronicles.SIXTH_BATCH, "2026-12-29T09:09:25-06:00"),  # bc10fb2a0a4e0a712e1999537ced169403663c9e
    (chronicles.SEVENTH_BATCH, "2026-12-29T09:25:23-06:00"),  # 5d7a1fb519bbf2ff8111ee4d3380f4239518a7b7
    (chronicles.EIGHTH_BATCH, "2026-12-29T09:53:01-06:00"),  # 252dcf4c8fa539618301dcb4a76b1396dc734b79
    (chronicles.NINTH_BATCH, "2026-12-29T10:33:02-06:00"),  # f3aa3f331f083ef4828af625b9d19ecf8c16f6a3
    (chronicles.TENTH_BATCH, "2026-12-29T11:21:51-06:00"),  # 51288d80b3fb0b7fbd6625bcfac626d437eae5f7
    (chronicles.ELEVENTH_BATCH, "2026-12-29T11:48:08-06:00"),  # c833a59d928fce50170ddb21cb2d10fa9b30407b
    (chronicles.TWELFTH_BATCH, "2026-12-29T12:29:51-06:00"),  # db5a435f03450236227efdb3bc09c5a267212b17
    (chronicles.THIRTEENTH_BATCH, "2026-12-29T12:56:30-06:00"),  # b3293f0d02df4c14ae421f0b7b3d136487e93144
    (chronicles.FOURTEENTH_BATCH, "2026-12-29T13:39:33-06:00"),  # 64fa19b37a59c27b154b46e0f3599fb64726d519
    (chronicles.FIFTEENTH_BATCH, "2026-12-29T13:54:56-06:00"),  # e927e273d41887592ebc9f665cb62db4e032af85
    (chronicles.SIXTEENTH_BATCH, "2026-12-29T14:32:05-06:00"),  # 5fed45c91bb8df3730eafabb9fade78fa194d69e
    (chronicles.SEVENTEENTH_BATCH, "2026-12-29T14:48:42-06:00"),  # 35c79cbe525676714669a33f1de44d57eec9541c
    (chronicles.EIGHTEENTH_BATCH, "2026-12-29T15:50:09-06:00"),  # 2ac59f20d61c3943d79c7d516bfc22dce13fedc4
    (chronicles.NINETEENTH_BATCH, "2026-12-29T16:05:54-06:00"),  # ac24b7b00c0ba39491fe0a7cd2a74e35c5230869
    (chronicles.TWENTIETH_BATCH, "2026-12-29T16:50:01-06:00"),  # a44e35bb95149b1a8d3ea7a8a3365e5366be48e7
    (chronicles.TWENTY_FIRST_BATCH, "2026-12-29T17:37:13-06:00"),  # ecffbd52e594e41c08850b3af3b68e4fc2aef1a0
    (chronicles.TWENTY_SECOND_BATCH, "2026-12-29T19:22:58-06:00"),  # 2acf3835e87a8a5c4a8bc3e98e9017291bb17ef9
    (chronicles.TWENTY_THIRD_BATCH, "2026-12-29T22:42:57-06:00"),  # 328e2f62d94887e20bdd18f62ac7b0f49ddce626
    (chronicles.TWENTY_FOURTH_BATCH, "2026-12-30T00:14:04-06:00"),  # 0bf5c1b7a99a417c271f4a6430f4a31affc4be1c
    (chronicles.TWENTY_FIFTH_BATCH, "2026-12-30T12:16:11-06:00"),  # 5e40b3cbcec35f1bb3f25e4a7f1b59b75acd576f
)


def archive():
    """Yield the same public copy, stable identities and dates on a fresh installation."""
    data = json.loads(files("arthexis").joinpath("annual.json").read_text(encoding="utf8"))
    entries = {}
    for key, stories in data["days"].items():
        for position, item in enumerate(stories):
            entries[f"862/1967-{key}/{position}"] = (key, item, ORIGINAL)
    expansions = chronicles.expanded()
    for key, item in selection().items():
        stamp = datetime.fromisoformat(BATCHES[0][1]) if key in expansions else SELECTION
        copy = expansions.get(key, item)
        entries[f"review34/1967-{key}"] = (key, copy, stamp)
        data["days"][key].append(copy)
    for batch, integrated in BATCHES:
        for identifier, item in batch.items():
            if isinstance(identifier, tuple):
                key, slug = identifier
                seed = f"chronicle/1967-{key}/{slug}"
            else:
                key = identifier
                seed = f"chronicle/1967-{key}"
            entries[seed] = (key, item, datetime.fromisoformat(integrated))
            data["days"][key].append(item)
    return data, entries
